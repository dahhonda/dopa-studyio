"""Step Functions から呼ばれ、資料の状態を Data API（service_role / SigV4）で書き込む。

パイプラインのタスクは自分で進捗と失敗を書くが、タスクが起動できなかった（GPU の容量不足など）・
途中で落ちた（メモリ不足など）・時間切れで止められたときは書けないので、ここで書く。

処理中に資料が削除されていたら、パイプラインがそのあとに書いた S3 のファイル（図・音声など）を消す。
削除のときに画面が消したあとで書かれたファイルは、ほかに消すところがないため。
状態を渡されずに呼ばれたときは、この片付けだけをする。

Step Functions は失敗した呼び出しをやり直すので、何度呼ばれても結果が同じになるように書く。

Lambda のランタイムに入っている botocore だけで署名する（パイプラインのコードには依存しない）。
"""

import json
import os
import re
import urllib.request
from datetime import UTC, datetime
from urllib.error import HTTPError

import botocore.session
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

BACKEND_URL = os.environ["AMPLIFY_BACKEND_URL"].rstrip("/")
REGION = os.environ["AWS_REGION"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
# 認証情報とクライアントを作るのは、Lambda の実行環境ごとに 1 回だけにする
SESSION = botocore.session.get_session()
CREDENTIALS = SESSION.get_credentials()
S3 = SESSION.create_client("s3")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _call(method: str, path: str, body: object | None = None) -> object:
    # クエリにはカンマなどエンコードが要る文字を使わない（botocore はクエリをエンコードせずに署名するが、
    # サーバーはエンコードして検証するので、署名が一致しない。docs/design.md の 14.1）
    url = f"{BACKEND_URL}/rest/{path}"
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Prefer": "return=minimal"}
    request = AWSRequest(method=method, url=url, data=data, headers=headers)
    SigV4Auth(CREDENTIALS.get_frozen_credentials(), "amplifygen3", REGION).add_auth(request)
    prepared = urllib.request.Request(url, data=data, headers=dict(request.headers), method=method)
    try:
        with urllib.request.urlopen(prepared, timeout=20) as response:
            text = response.read().decode()
    except HTTPError as e:
        raise RuntimeError(f"{method} {url} -> {e.code}: {e.read().decode()}") from e
    return json.loads(text) if text else None


def _parse_error(error: dict) -> str:
    """Catch から渡った {"Error", "Cause"} を、人が読む理由にする。

    ECS のタスクの失敗では、Cause は runTask の結果の JSON で、停止の理由（StoppedReason）がある。
    """
    try:
        cause = json.loads(error.get("Cause") or "{}")
    except ValueError:
        cause = {}
    if not isinstance(cause, dict):
        cause = {}
    return cause.get("StoppedReason") or f"{error.get('Error')}: {error.get('Cause')}"


def _job_written(material_id: str, kind: str, execution_started_at: str) -> bool:
    """この実行が始まったあとに、その段階のジョブが書かれたか（パイプラインが自分で失敗を書いたか）。

    時刻はクエリで絞らず、最新のジョブを取ってから比べる（時刻の「:」はエンコードが要り、署名がずれるため）。
    """
    query = f"material_id=eq.{material_id}&kind=eq.{kind}&order=started_at.desc.nullslast&limit=1&select=started_at"
    jobs = _call("GET", f"jobs?{query}")
    started_at = jobs[0]["started_at"] if jobs else None
    return bool(started_at) and datetime.fromisoformat(started_at) >= datetime.fromisoformat(execution_started_at)


def _delete_files(material_id: str) -> int:
    """資料の S3 のファイル（materials/{material_id}/ の下）をすべて消し、消した数を返す。"""
    if not UUID.match(material_id):
        raise ValueError(f"資料の id が不正です: {material_id}")
    deleted = 0
    for page in S3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET_NAME, Prefix=f"materials/{material_id}/"):
        objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if not objects:
            continue
        # 1 ページは 1000 件までで、DeleteObjects の上限と同じ
        errors = S3.delete_objects(Bucket=BUCKET_NAME, Delete={"Objects": objects, "Quiet": True}).get("Errors")
        if errors:
            raise RuntimeError(f"{len(errors)} 件のオブジェクトを消せませんでした: {errors[0]}")
        deleted += len(objects)
    return deleted


def handler(event: dict, _context: object) -> dict:
    material_id = event["materialId"]
    status = event.get("status")
    now = datetime.now(UTC).isoformat()

    rows = _call("GET", f"materials?id=eq.{material_id}")
    if not rows:
        # 処理中に資料が消された。状態は書き込む先がないので書かず、パイプラインが書いたファイルを消す
        return {"materialId": material_id, "status": "deleted", "deletedFiles": _delete_files(material_id)}
    if status is None:
        return {"materialId": material_id}

    if status == "failed":
        # 前の生成の投稿が表示されているなら、資料は使えるので ready に戻す（パイプラインと同じ扱い）
        if rows[0].get("current_generation_id"):
            status = "ready"
        error = _parse_error(event.get("error") or {})[:2000]
        stage = event.get("stage")
        running = _call("GET", f"jobs?material_id=eq.{material_id}&status=eq.running&select=id")
        if running:
            # 途中で落ちたタスクのジョブは running のまま残るので、失敗にしておく
            _call(
                "PATCH",
                f"jobs?material_id=eq.{material_id}&status=eq.running",
                {"status": "failed", "error": error, "finished_at": now, "updated_at": now},
            )
        elif stage in ("parse", "generate", "tts") and not _job_written(
            material_id, stage, event["executionStartedAt"]
        ):
            # タスクがジョブを作る前に失敗した（起動できなかった・ジョブを作る前に落ちたなど）ので、
            # 画面に理由を出すために作る。パイプラインが自分で失敗を書いたジョブがあれば、重ねて作らない
            _call(
                "POST",
                "jobs",
                [
                    {
                        "owner_id": rows[0]["owner_id"],
                        "material_id": material_id,
                        "kind": stage,
                        "status": "failed",
                        "error": error,
                        "started_at": now,
                        "finished_at": now,
                    }
                ],
            )

    _call("PATCH", f"materials?id=eq.{material_id}", {"status": status, "updated_at": now})
    return {"materialId": material_id, "status": status}
