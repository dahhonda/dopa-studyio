"""Amplify Gen 3 の Data API を service_role（SigV4 署名）で呼ぶクライアント。

service_role は RLS を迂回するので、書き込む行の owner_id は呼び出し側で必ず指定する。
注意点は docs/design.md の「スパイクで分かったこと」を参照。
"""

import json
import os
import time
from collections.abc import Iterable, Iterator
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import botocore.session
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

SIGNING_SERVICE = "amplifygen3"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# 署名付きリクエストのボディは 1 MiB まで。64 KiB を超えると混雑時に 503 が返ることがあるので小さく分ける
MAX_BODY_BYTES = 60 * 1024
MAX_RETRIES = 5
# 一時的な失敗として、待ってから作り直す状態コード
RETRY_STATUSES = {429, 502, 503, 504}
# 送り直しても結果が変わらないメソッド。POST は、届いたのに応答だけ失われたときに行が重複しうるので、
# 確実に受け付けられていない 503 でだけ作り直す
IDEMPOTENT_METHODS = {"GET", "PATCH", "DELETE"}
# Data API が 1 回の読み取りで返す最大の行数（limit をこれより大きくしても増えない）
MAX_ROWS_PER_READ = 1000

Row = dict[str, Any]


class DataApiError(Exception):
    def __init__(self, response: httpx.Response):
        super().__init__(f"{response.request.method} {response.request.url} -> {response.status_code}: {response.text}")
        self.response = response


def sigv4_encoded_url(url: str) -> str:
    """クエリを SigV4 の正規化と同じ規則でエンコードした URL にする。

    botocore は URL に書かれたクエリをエンコードせずに署名に使うが、サーバーは SigV4 の規則どおり
    エンコードして（`select=id,title` のカンマは `%2C`）署名を検証する。
    署名する前にエンコードしておけば、両者が一致する。
    """
    parts = urlsplit(url)
    query = "&".join(
        f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in parse_qsl(parts.query, keep_blank_values=True)
    )
    return urlunsplit(parts._replace(query=query))


def _chunk_rows(rows: list[Row]) -> Iterator[list[Row]]:
    batch: list[Row] = []
    size = 2
    for row in rows:
        row_size = len(json.dumps(row, ensure_ascii=False).encode()) + 1
        if row_size > MAX_BODY_BYTES:
            raise ValueError(f"1 行が大きすぎる（{row_size} バイト）")
        if batch and size + row_size > MAX_BODY_BYTES:
            yield batch
            batch, size = [], 2
        batch.append(row)
        size += row_size
    if batch:
        yield batch


class DataApi:
    def __init__(self, base_url: str, region: str, credentials: Credentials, client: httpx.Client | None = None):
        self.base_url = base_url.rstrip("/")
        self.region = region
        self.credentials = credentials
        self.client = client or httpx.Client(timeout=60)

    @classmethod
    def from_env(cls) -> "DataApi":
        base_url = os.environ["AMPLIFY_BACKEND_URL"]
        if urlsplit(base_url).hostname in LOCAL_HOSTS:
            # ローカルスタックは署名の有無しか見ない
            credentials = Credentials("LOCALDEVPLACEHOLDER", "local-dev-placeholder")
            region = "us-east-1"
        else:
            # 一時的な認証情報は期限が来ると更新されるので、固定せずに署名のたびに取り出す
            found = botocore.session.get_session().get_credentials()
            if found is None:
                raise RuntimeError("AWS の認証情報が見つからない")
            credentials = found
            region = os.environ["AWS_REGION"]
        return cls(base_url, region, credentials)

    def request(
        self, method: str, path: str, params: dict[str, str] | None = None, body: Any = None, prefer: str | None = None
    ) -> httpx.Response:
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"
        url = sigv4_encoded_url(url)
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else b""
        headers = {"Content-Type": "application/json"}
        if prefer:
            headers["Prefer"] = prefer
        retry_statuses = RETRY_STATUSES if method in IDEMPOTENT_METHODS else {503}
        for attempt in range(MAX_RETRIES):
            last = attempt == MAX_RETRIES - 1
            aws_request = AWSRequest(method=method, url=url, data=data, headers=headers)
            SigV4Auth(self.credentials.get_frozen_credentials(), SIGNING_SERVICE, self.region).add_auth(aws_request)
            try:
                response = self.client.request(
                    method, url, content=data or None, headers=dict(aws_request.headers.items())
                )
            except httpx.TransportError:
                if last or method not in IDEMPOTENT_METHODS:
                    raise
            else:
                if response.status_code not in retry_statuses or last:
                    break
            time.sleep(2**attempt)
        if response.is_error:
            raise DataApiError(response)
        return response

    # --- PostgREST の薄いラッパー。filters は {"id": "eq.xxx"} の形 ---

    def select(self, table: str, filters: dict[str, str] | None = None, columns: str = "*", **params: str) -> list[Row]:
        """条件に合う行をすべて返す。1 回の読み取りの上限を超える分は、続きを読みに行く。"""
        query = {"select": columns, **(filters or {}), "order": "id.asc", **params, "limit": str(MAX_ROWS_PER_READ)}
        rows: list[Row] = []
        while True:
            page = self.request("GET", f"/rest/{table}", {**query, "offset": str(len(rows))}).json()
            rows.extend(page)
            if len(page) < MAX_ROWS_PER_READ:
                return rows

    def insert(self, table: str, rows: Iterable[Row], returning: bool = False) -> list[Row]:
        inserted: list[Row] = []
        for batch in _chunk_rows(list(rows)):
            response = self.request(
                "POST", f"/rest/{table}", body=batch, prefer="return=representation" if returning else "return=minimal"
            )
            if returning:
                inserted.extend(response.json())
        return inserted

    def update(self, table: str, filters: dict[str, str], values: Row) -> None:
        self.request("PATCH", f"/rest/{table}", filters, body=values, prefer="return=minimal")

    def delete(self, table: str, filters: dict[str, str]) -> None:
        self.request("DELETE", f"/rest/{table}", filters)
