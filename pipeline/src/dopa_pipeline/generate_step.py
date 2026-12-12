"""生成ステップ: チャンクから知識項目を抜き出し、知識項目から投稿を書く（本番では GPU タスクで動く）。

新しい世代（generation_id）として書き込み、すべて終わってから資料の表示世代を切り替えて古い世代を消す。
途中で失敗しても、それまで表示していた投稿は残る。
"""

import os
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from dopa_pipeline import prompts
from dopa_pipeline.backend import DataApi, Row
from dopa_pipeline.jobs import Job, now, run_job
from dopa_pipeline.llm import Llm, LlmOutputError
from dopa_pipeline.models.knowledge_extraction_schema import KnowledgeExtraction
from dopa_pipeline.models.post_generation_schema import PostGeneration
from dopa_pipeline.parse_step import load_material

CONCURRENCY = int(os.environ.get("DOPA_LLM_CONCURRENCY", "4"))


def _parallel[A, B](items: list[A], fn: Callable[[A], B], job: Job, phase: str) -> list[tuple[A, B | None]]:
    """items を並列に処理する。LLM の出力が何度試しても不正だったものは None にして先に進む。"""
    results: list[tuple[A, B | None]] = []
    job.progress(0, len(items), phase)

    def safe(item: A) -> B | None:
        try:
            return fn(item)
        except LlmOutputError as e:
            print(f"skip ({phase}): {e}")
            return None

    with ThreadPoolExecutor(CONCURRENCY) as pool:
        for i, (item, result) in enumerate(zip(items, pool.map(safe, items), strict=True), 1):
            results.append((item, result))
            if i % 5 == 0 or i == len(items):
                job.progress(i)
    return results


def _check_pages(page_start: int, page_end: int) -> Callable[[KnowledgeExtraction], None]:
    def validate(extraction: KnowledgeExtraction) -> None:
        for item in extraction.items:
            for page in item.page_refs:
                if not page_start <= page.root <= page_end:
                    raise ValueError(f"page_refs {page.root} がチャンクの範囲 {page_start}〜{page_end} の外")

    return validate


def _check_quiz(generation: PostGeneration) -> None:
    for post in generation.posts:
        if (post.style == "quiz") != (post.quiz is not None):
            raise ValueError("quiz は style が quiz の投稿にだけ付ける")
        if post.quiz is not None and post.quiz.answer_index >= len(post.quiz.choices):
            raise ValueError("answer_index が choices の範囲外")


def run_generate(api: DataApi, llm: Llm, material_id: str, limit_chunks: int | None = None) -> str:
    material = load_material(api, material_id)
    by_id = {"id": f"eq.{material_id}"}
    generation_id = str(uuid.uuid4())
    owner = {"owner_id": material["owner_id"], "material_id": material_id, "generation_id": generation_id}
    title = material["title"]
    api.update("materials", by_id, {"status": "generating", "updated_at": now()})

    with run_job(api, material, "generate") as job:
        chunks = api.select("chunks", {"material_id": f"eq.{material_id}"}, order="seq.asc")
        if limit_chunks is not None:
            chunks = chunks[:limit_chunks]

        # 1. 知識項目の抽出
        def extract(chunk: Row) -> KnowledgeExtraction:
            return llm.structured(
                prompts.KNOWLEDGE_SYSTEM,
                prompts.knowledge_user(title, chunk["toc_path"], chunk["page_start"], chunk["page_end"], chunk["text"]),
                KnowledgeExtraction,
                validate=_check_pages(chunk["page_start"], chunk["page_end"]),
            )

        items: list[tuple[Row, Row]] = []  # (知識項目の行, 元のチャンク)
        for chunk, extraction in _parallel(chunks, extract, job, "extracting"):
            for item in extraction.items if extraction else []:
                row = {
                    **owner,
                    "id": str(uuid.uuid4()),
                    "chunk_id": chunk["id"],
                    "summary": item.summary,
                    "importance": item.importance,
                    "source_type": item.source_type,
                    "page_refs": sorted({p.root for p in item.page_refs}),
                    "topics": [t.root for t in item.topics],
                }
                items.append((row, chunk))
        api.insert("knowledge_items", [row for row, _ in items])

        # 2. 投稿の生成
        def write_posts(pair: tuple[Row, Row]) -> PostGeneration:
            row, chunk = pair
            return llm.structured(
                prompts.POST_SYSTEM,
                prompts.post_user(title, row["summary"], row["topics"], chunk["text"]),
                PostGeneration,
                validate=_check_quiz,
            )

        post_rows: list[Row] = []
        for (item_row, _), generation in _parallel(items, write_posts, job, "writing_posts"):
            for post in generation.posts if generation else []:
                post_rows.append(
                    {
                        **owner,
                        "knowledge_item_id": item_row["id"],
                        "style": post.style,
                        "body": post.body,
                        "detail": post.detail,
                        "quiz": post.quiz.model_dump(mode="json") if post.quiz else None,
                        "page_refs": item_row["page_refs"],
                    }
                )
        api.insert("posts", post_rows)

        # 3. 表示する世代を切り替えて、古い世代を消す（知識項目を消すと投稿も消える）
        api.update("materials", by_id, {"current_generation_id": generation_id, "status": "ready", "updated_at": now()})
        api.delete("knowledge_items", {"material_id": f"eq.{material_id}", "generation_id": f"neq.{generation_id}"})
        job.progress(len(items), phase="done")
        print(f"知識項目 {len(items)} 件、投稿 {len(post_rows)} 件")
    return generation_id
