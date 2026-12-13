"""生成ステップ: チャンクから知識項目を抜き出し、知識項目から投稿を書く（本番では GPU タスクで動く）。

新しい世代（generation_id）として書き込み、すべて終わってから資料の表示世代を切り替えて古い世代を消す。
途中で失敗しても、それまで表示していた投稿は残る。
"""

import os
import re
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
    # クイズ以外の投稿に quiz が付いてくることがあるが、それは保存時に捨てるので検証では咎めない
    for post in generation.posts:
        if post.style != "quiz":
            continue
        if post.quiz is None:
            raise ValueError("style が quiz の投稿には quiz が要る")
        if post.quiz.answer_index >= len(post.quiz.choices):
            raise ValueError("answer_index が choices の範囲外")


# 同じ 1〜4 文字が 6 回以上続く（構造化出力で起きる、繰り返しが止まらなくなる暴走）。
# 空白や改行の連続は害がないので対象にしない（保存時に clean_text でまとめる）
REPETITION = re.compile(r"(\S.{0,3}?)\1{5,}", re.S)
EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿]")
MAX_EMOJI = 3
# 原典とこの文字数以上一致したら丸写しとみなす（空白・改行は除いて比べる）
COPY_WINDOW = 25


def clean_text(text: str) -> str:
    """行頭・行末の空白と連続した空白を取り除き、3 行以上の空行を 1 行にまとめる。"""
    lines = [re.sub(r"[ \t　]{2,}", " ", line).strip() for line in text.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)


def check_post_text(text: str, source: str) -> None:
    """投稿の本文・解説の機械的な検証。問題があれば ValueError（LLM に作り直させる）。"""
    if m := REPETITION.search(text):
        raise ValueError(f"同じ文字列の繰り返し: {m.group(0)[:20]}")
    if len(EMOJI.findall(text)) > MAX_EMOJI:
        raise ValueError("絵文字が多すぎる")
    normalized, source_normalized = _normalize(text), _normalize(source)
    for i in range(len(normalized) - COPY_WINDOW + 1):
        if normalized[i : i + COPY_WINDOW] in source_normalized:
            raise ValueError(f"原典の丸写し: {normalized[i : i + COPY_WINDOW]}")


def _check_posts(source: str) -> Callable[[PostGeneration], None]:
    def validate(generation: PostGeneration) -> None:
        _check_quiz(generation)
        for post in generation.posts:
            check_post_text(post.body, source)
            check_post_text(post.detail, source)
            if post.style == "quiz" and post.quiz is not None:
                check_post_text(post.quiz.question + "".join(c.root for c in post.quiz.choices), source)

    return validate


def _select_chunks(chunks: list[Row], limit_chunks: int | None, chunk_seqs: list[int] | None) -> list[Row]:
    if chunk_seqs is not None:
        chunks = [c for c in chunks if c["seq"] in chunk_seqs]
    if limit_chunks is not None:
        chunks = chunks[:limit_chunks]
    return chunks


def _write_posts(llm: Llm, title: str, items: list[tuple[Row, Row]], job: Job, generation_id: str) -> list[Row]:
    """知識項目ごとに投稿を書き、posts の行にする。items は (知識項目の行, 元のチャンク)。"""

    def write(pair: tuple[Row, Row]) -> PostGeneration:
        item, chunk = pair
        return llm.structured(
            prompts.POST_SYSTEM,
            prompts.post_user(title, item["summary"], item["topics"], chunk["text"]),
            PostGeneration,
            validate=_check_posts(chunk["text"]),
        )

    post_rows: list[Row] = []
    for (item, _), generation in _parallel(items, write, job, "writing_posts"):
        for post in generation.posts if generation else []:
            post_rows.append(
                {
                    "owner_id": item["owner_id"],
                    "material_id": item["material_id"],
                    "generation_id": generation_id,
                    "knowledge_item_id": item["id"],
                    "style": post.style,
                    "body": clean_text(post.body),
                    "detail": clean_text(post.detail),
                    "quiz": post.quiz.model_dump(mode="json") if post.style == "quiz" else None,
                    "page_refs": item["page_refs"],
                }
            )
    return post_rows


def run_generate(
    api: DataApi, llm: Llm, material_id: str, limit_chunks: int | None = None, chunk_seqs: list[int] | None = None
) -> str:
    material = load_material(api, material_id)
    by_id = {"id": f"eq.{material_id}"}
    generation_id = str(uuid.uuid4())
    owner = {"owner_id": material["owner_id"], "material_id": material_id, "generation_id": generation_id}
    title = material["title"]
    api.update("materials", by_id, {"status": "generating", "updated_at": now()})

    # すでに表示中の世代があれば、失敗しても前の投稿が出続けるので、資料は ready に戻す
    status_on_failure = "ready" if material.get("current_generation_id") else "failed"
    with run_job(api, material, "generate", status_on_failure) as job:
        all_chunks = api.select("chunks", {"material_id": f"eq.{material_id}"}, order="seq.asc")
        chunks = _select_chunks(all_chunks, limit_chunks, chunk_seqs)

        # 1. 知識項目の抽出
        def extract(chunk: Row) -> KnowledgeExtraction:
            return llm.structured(
                prompts.KNOWLEDGE_SYSTEM,
                prompts.knowledge_user(title, chunk["toc_path"], chunk["page_start"], chunk["page_end"], chunk["text"]),
                KnowledgeExtraction,
                validate=_check_pages(chunk["page_start"], chunk["page_end"]),
            )

        items: list[tuple[Row, Row]] = []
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
        post_rows = _write_posts(llm, title, items, job, generation_id)
        api.insert("posts", post_rows)

        # 3. 表示する世代を切り替えて、古い世代を消す（知識項目を消すと投稿も消える）
        api.update("materials", by_id, {"current_generation_id": generation_id, "status": "ready", "updated_at": now()})
        api.delete("knowledge_items", {"material_id": f"eq.{material_id}", "generation_id": f"neq.{generation_id}"})
        job.progress(len(items), phase="done")
        print(f"知識項目 {len(items)} 件、投稿 {len(post_rows)} 件")
    return generation_id


def run_regenerate_posts(
    api: DataApi, llm: Llm, material_id: str, limit_chunks: int | None = None, chunk_seqs: list[int] | None = None
) -> None:
    """表示中の世代の知識項目はそのままに、投稿だけを書き直す（投稿のプロンプトを調整するとき用）。

    世代は切り替えない。対象の知識項目の投稿だけを消して、同じ世代の投稿として書き直す。
    """
    material = load_material(api, material_id)
    generation_id = material.get("current_generation_id")
    if not generation_id:
        raise LookupError("表示中の世代がない。先に dopa generate を最後まで流す")

    with run_job(api, material, "generate", status_on_failure=None) as job:
        all_chunks = api.select("chunks", {"material_id": f"eq.{material_id}"}, order="seq.asc")
        chunks = {c["id"]: c for c in _select_chunks(all_chunks, limit_chunks, chunk_seqs)}
        knowledge = api.select(
            "knowledge_items", {"material_id": f"eq.{material_id}", "generation_id": f"eq.{generation_id}"}
        )
        items = [(k, chunks[k["chunk_id"]]) for k in knowledge if k["chunk_id"] in chunks]

        post_rows = _write_posts(llm, material["title"], items, job, generation_id)
        if items:
            ids = ",".join(k["id"] for k, _ in items)
            api.delete("posts", {"knowledge_item_id": f"in.({ids})"})
        api.insert("posts", post_rows)
        job.progress(len(items), phase="done")
        print(f"知識項目 {len(items)} 件から、投稿 {len(post_rows)} 件を書き直した")
