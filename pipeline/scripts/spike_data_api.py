# /// script
# requires-python = ">=3.12"
# dependencies = ["botocore[crt]", "httpx"]  # crt: aws login の認証情報を読むのに必要
# ///
"""Amplify Gen 3 の Data API を Python から service_role（SigV4 署名）で呼べるか確かめる。

materials に 1 行入れ、読み戻し、消す。

    AMPLIFY_BACKEND_URL=... AWS_REGION=ap-northeast-1 \\
      uv run pipeline/scripts/spike_data_api.py --owner-id <サインインユーザーの id>

ローカルスタックでは署名を検証しないので、本当の確認はデプロイ済みのバックエンドに対して行う。
"""

import argparse
import json
import os
import sys
from urllib.parse import parse_qsl, quote, urlsplit, urlunsplit

import botocore.session
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials, ReadOnlyCredentials

SIGNING_SERVICE = "amplifygen3"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def signing_credentials(base_url: str) -> ReadOnlyCredentials:
    if urlsplit(base_url).hostname in LOCAL_HOSTS:
        # ローカルスタックは署名の有無しか見ない
        return Credentials("LOCALDEVPLACEHOLDER", "local-dev-placeholder").get_frozen_credentials()
    creds = botocore.session.get_session().get_credentials()
    if creds is None:
        sys.exit("AWS の認証情報が見つからない")
    return creds.get_frozen_credentials()


def sigv4_encoded_url(url: str) -> str:
    """クエリを SigV4 の正規化と同じ規則でエンコードした URL にする。

    httpx は `select=id,title` のカンマをそのまま送るが、botocore は署名の計算で `%2C` にする。
    サーバーは受け取った文字列で署名を検証するので、送る URL と署名した URL を一致させておく。
    """
    parts = urlsplit(url)
    query = "&".join(
        f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}"
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    )
    return urlunsplit(parts._replace(query=query))


def signed_request(
    client: httpx.Client,
    creds: ReadOnlyCredentials,
    region: str,
    method: str,
    url: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    url = sigv4_encoded_url(url)
    headers = {"Content-Type": "application/json", **(headers or {})}
    aws_req = AWSRequest(method=method, url=url, data=body or b"", headers=headers)
    SigV4Auth(creds, SIGNING_SERVICE, region).add_auth(aws_req)
    return client.request(method, url, content=body, headers=dict(aws_req.headers.items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner-id", required=True, help="auth.user の id（text）")
    args = parser.parse_args()

    base_url = os.environ["AMPLIFY_BACKEND_URL"].rstrip("/")
    region = os.environ.get("AWS_REGION", "us-east-1")
    creds = signing_credentials(base_url)
    rest = f"{base_url}/rest/materials"

    with httpx.Client(timeout=30) as client:
        res = signed_request(
            client,
            creds,
            region,
            "POST",
            rest,
            body=json.dumps({"owner_id": args.owner_id, "title": "spike", "status": "ready"}).encode(),
            headers={"Prefer": "return=representation"},
        )
        print("insert:", res.status_code, res.text)
        res.raise_for_status()
        material_id = res.json()[0]["id"]

        res = signed_request(client, creds, region, "GET", f"{rest}?id=eq.{material_id}&select=id,title,owner_id")
        print("select:", res.status_code, res.text)
        res.raise_for_status()

        res = signed_request(client, creds, region, "DELETE", f"{rest}?id=eq.{material_id}")
        print("delete:", res.status_code, res.text)
        res.raise_for_status()

    print("OK: service_role で insert / select / delete できた")


if __name__ == "__main__":
    main()
