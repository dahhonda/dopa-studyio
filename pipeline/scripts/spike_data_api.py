"""Amplify Gen 3 の Data API を Python から service_role（SigV4 署名）で呼べるか確かめる。

materials に 1 行入れ、読み戻し、消す。パイプラインと同じクライアント（dopa_pipeline.backend）を使う。
pipeline/ で実行する:

    AMPLIFY_BACKEND_URL=... AWS_REGION=ap-northeast-1 \\
      uv run scripts/spike_data_api.py --owner-id <サインインユーザーの id>

ローカルスタックでは署名を検証しないので、本当の確認はデプロイ済みのバックエンドに対して行う。
"""

import argparse

from dopa_pipeline.backend import DataApi


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner-id", required=True, help="auth.user の id（text）")
    args = parser.parse_args()

    api = DataApi.from_env()
    row = api.insert("materials", [{"owner_id": args.owner_id, "title": "spike", "status": "ready"}], returning=True)
    print("insert:", row)
    by_id = {"id": f"eq.{row[0]['id']}"}

    # select のカンマ入りのクエリで、送る URL と署名した URL が一致することも確かめる
    print("select:", api.select("materials", by_id, columns="id,title,owner_id"))

    api.delete("materials", by_id)
    print("delete: OK")
    print("OK: service_role で insert / select / delete できた")


if __name__ == "__main__":
    main()
