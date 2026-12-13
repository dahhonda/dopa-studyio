"""Step Functions から呼ばれ、資料の状態を Data API（service_role / SigV4）で書き込む。

パイプラインのタスクは自分で進捗と失敗を書くが、タスクが起動できなかった（GPU の容量不足など）・
途中で落ちた（メモリ不足など）・時間切れで止められたときは書けないので、ここで書く。

Lambda のランタイムに入っている botocore だけで署名する（パイプラインのコードには依存しない）。
"""

import json
import os
import urllib.request
from datetime import UTC, datetime
from urllib.error import HTTPError

import botocore.session
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

BACKEND_URL = os.environ["AMPLIFY_BACKEND_URL"].rstrip("/")
REGION = os.environ["AWS_REGION"]


def _call(method: str, path: str, body: object | None = None) -> object:
    # クエリにはカンマなどエンコードが要る文字を使わない（署名と送る URL がずれるため。docs/design.md の 14.1）
    url = f"{BACKEND_URL}/rest/{path}"
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Prefer": "return=minimal"}
    request = AWSRequest(method=method, url=url, data=data, headers=headers)
    credentials = botocore.session.get_session().get_credentials().get_frozen_credentials()
    SigV4Auth(credentials, "amplifygen3", REGION).add_auth(request)
    prepared = urllib.request.Request(url, data=data, headers=dict(request.headers), method=method)
    try:
        with urllib.request.urlopen(prepared, timeout=20) as response:
            text = response.read().decode()
    except HTTPError as e:
        raise RuntimeError(f"{method} {url} -> {e.code}: {e.read().decode()}") from e
    return json.loads(text) if text else None


def _parse_error(error: object) -> tuple[str, bool]:
    """Step Functions から渡ったものを、(人が読む理由, タスクが起動する前に失敗したか) にする。

    - Catch から来たとき: {"Error", "Cause"}。Cause は runTask の結果の JSON で、停止の理由（StoppedReason）がある
    - 終了コードの Choice から来たとき: runTask の結果そのもの（コンテナは動いた。パイプラインがジョブに失敗を書いている）
    """
    text = str(error or "")
    try:
        parsed = json.loads(text)
    except ValueError:
        return text or "パイプラインのタスクが異常終了した", False
    if isinstance(parsed, dict) and "Error" in parsed:
        try:
            task = json.loads(parsed.get("Cause") or "{}")
        except ValueError:
            task = {}
        reason = task.get("StoppedReason") if isinstance(task, dict) else None
        return reason or f"{parsed['Error']}: {parsed.get('Cause')}", True
    if isinstance(parsed, dict) and "Containers" in parsed:
        codes = ", ".join(f"{c.get('Name')}={c.get('ExitCode')}" for c in parsed["Containers"])
        return f"コンテナが異常終了した（終了コード {codes}、{parsed.get('StoppedReason', '')}）", False
    return text, False


def handler(event: dict, _context: object) -> dict:
    material_id = event["materialId"]
    status = event["status"]
    now = datetime.now(UTC).isoformat()

    rows = _call("GET", f"materials?id=eq.{material_id}&select=owner_id,current_generation_id")
    if not rows:
        # 処理中に資料が消された。書き込む先がないので何もしない
        return {"materialId": material_id, "status": "deleted"}

    if status == "failed":
        # 前の生成の投稿が表示されているなら、資料は使えるので ready に戻す（パイプラインと同じ扱い）
        if rows[0].get("current_generation_id"):
            status = "ready"
        error, before_start = _parse_error(event.get("error"))
        error = error[:2000]
        running = _call("GET", f"jobs?material_id=eq.{material_id}&status=eq.running&select=id")
        if running:
            # 途中で落ちたタスクのジョブは running のまま残るので、失敗にしておく
            _call(
                "PATCH",
                f"jobs?material_id=eq.{material_id}&status=eq.running",
                {"status": "failed", "error": error, "finished_at": now, "updated_at": now},
            )
        elif before_start and event.get("stage") in ("parse", "generate", "tts"):
            # タスクが起動する前に失敗した（GPU の在庫切れなど）ときはジョブがないので、画面に理由を出すために作る
            _call(
                "POST",
                "jobs",
                [
                    {
                        "owner_id": rows[0]["owner_id"],
                        "material_id": material_id,
                        "kind": event["stage"],
                        "status": "failed",
                        "error": error,
                        "started_at": now,
                        "finished_at": now,
                    }
                ],
            )

    _call("PATCH", f"materials?id=eq.{material_id}", {"status": status, "updated_at": now})
    return {"materialId": material_id, "status": status}
