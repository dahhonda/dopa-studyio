"""パイプラインのコマンドライン。

    uv run dopa register --pdf ../samples/web-api-performance/book.pdf --owner-id <id>   # ローカル開発用
    uv run dopa parse --material-id <id>
    uv run dopa generate --material-id <id> [--limit-chunks 3] [--chunk-seqs 9,10]
    uv run dopa generate --material-id <id> --posts-only [--chunk-seqs 9,10]   # 投稿だけ書き直す
    uv run dopa generate --material-id <id> --shorts-only   # ショートの台本だけ書き直す（音声は dopa tts で作り直す）
    uv run dopa tts --material-id <id>   # ショートの台本を読み上げて音声にする（終わったら資料を「完了」にする）

接続先は環境変数で決める。
    AMPLIFY_BACKEND_URL  Data API（ローカルなら http://localhost:3001）
    AWS_REGION           本番のみ。ap-northeast-1
    DOPA_STORAGE         local:<dir> または s3://<bucket>（既定は local:../data/storage）
    DOPA_LLM_*           LLM の接続先（dopa_pipeline/llm.py を参照）
    DOPA_VOICEVOX_*      VOICEVOX Engine の接続先（dopa_pipeline/tts_step.py を参照）
"""

import argparse
import uuid
from pathlib import Path

import pymupdf

from dopa_pipeline import storage as storage_module
from dopa_pipeline.backend import DataApi
from dopa_pipeline.generate_step import run_generate, run_regenerate_posts
from dopa_pipeline.llm import Llm
from dopa_pipeline.parse_step import run_parse
from dopa_pipeline.shorts_step import run_regenerate_shorts
from dopa_pipeline.storage import content_type, material_key
from dopa_pipeline.tts_step import Voicevox, run_tts


def register(api: DataApi, storage: storage_module.Storage, pdf: Path, owner_id: str, title: str | None) -> str:
    """本番では Web の資料管理画面が行う登録を、ローカル開発用に CLI から行う。"""
    data = pdf.read_bytes()
    metadata = pymupdf.open("pdf", data).metadata or {}
    material_id = str(uuid.uuid4())
    key = material_key(material_id, "source.pdf")
    storage.put(key, data, content_type("pdf"))
    resolved_title = title or metadata.get("title") or pdf.stem
    api.insert(
        "materials",
        [
            {
                "id": material_id,
                "owner_id": owner_id,
                "title": resolved_title,
                "author": metadata.get("author") or None,
                "s3_key": key,
                "status": "uploading",
                "account_name": f"📘 {resolved_title}bot",
                "account_avatar_seed": material_id,
            }
        ],
    )
    return material_id


def main() -> None:
    parser = argparse.ArgumentParser(prog="dopa")
    sub = parser.add_subparsers(dest="command", required=True)

    p_register = sub.add_parser("register", help="資料を登録する（ローカル開発用）")
    p_register.add_argument("--pdf", type=Path, required=True)
    p_register.add_argument("--owner-id", required=True)
    p_register.add_argument("--title")

    p_parse = sub.add_parser("parse", help="PDF を解析してチャンクと図を保存する")
    p_parse.add_argument("--material-id", required=True)

    p_generate = sub.add_parser("generate", help="知識項目と投稿を生成する")
    p_generate.add_argument("--material-id", required=True)
    p_generate.add_argument("--limit-chunks", type=int, help="先頭のチャンクだけで試す")
    p_generate.add_argument(
        "--chunk-seqs", type=lambda v: [int(x) for x in v.split(",")], help="対象のチャンクの番号（例: 9,10,13）"
    )
    only = p_generate.add_mutually_exclusive_group()
    only.add_argument(
        "--posts-only",
        action="store_true",
        help="表示中の知識項目はそのままに、投稿だけを書き直す（プロンプトの調整用）",
    )
    only.add_argument(
        "--shorts-only",
        action="store_true",
        help="表示中の知識項目はそのままに、ショートの台本だけを書き直す",
    )

    p_tts = sub.add_parser("tts", help="ショートの台本を読み上げて音声にする")
    p_tts.add_argument("--material-id", required=True)

    args = parser.parse_args()
    chunks_given = args.command == "generate" and (args.limit_chunks is not None or args.chunk_seqs is not None)
    if chunks_given and args.shorts_only:
        p_generate.error("--shorts-only は --limit-chunks / --chunk-seqs と併用できない（チャンクを選ばずに書き直す）")
    api = DataApi.from_env()
    storage = storage_module.from_env()

    if args.command == "register":
        print(register(api, storage, args.pdf, args.owner_id, args.title))
    elif args.command == "parse":
        run_parse(api, storage, args.material_id)
    elif args.command == "generate" and args.shorts_only:
        run_regenerate_shorts(api, Llm.from_env(), args.material_id)
    elif args.command == "generate":
        run = run_regenerate_posts if args.posts_only else run_generate
        run(api, Llm.from_env(), args.material_id, args.limit_chunks, args.chunk_seqs)
    elif args.command == "tts":
        run_tts(api, storage, args.material_id, Voicevox.from_env())
