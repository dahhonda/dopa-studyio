"""ショート動画の台本（エピソード JSON）を書く。重要度の高い知識項目から 1 本ずつ作る（本番では GPU タスクで動く）。

音声は別のタスク（tts_step）で合成する。秒数は LLM に決めさせず、合成した音声の長さで決める。
"""

import os
from collections.abc import Callable
from datetime import datetime

from dopa_pipeline import prompts
from dopa_pipeline.backend import DataApi, Row
from dopa_pipeline.generate_step import _parallel, check_post_text
from dopa_pipeline.jobs import Job, run_job
from dopa_pipeline.llm import Llm
from dopa_pipeline.models.episode_schema import Episode
from dopa_pipeline.parse_step import load_material

# 1 冊あたりに作るショートの本数（重要度の高い順）
SHORTS_PER_MATERIAL = int(os.environ.get("DOPA_SHORTS_PER_MATERIAL", "30"))
MIN_TOTAL_CHARS, MAX_TOTAL_CHARS = 150, 600


def select_items(items: list[tuple[Row, Row]], limit: int = SHORTS_PER_MATERIAL) -> list[tuple[Row, Row]]:
    """重要度の高い知識項目から limit 件選ぶ。同じ重要度なら本の前のほうを優先する。"""
    order = sorted(range(len(items)), key=lambda i: (-items[i][0]["importance"], i))
    return [items[i] for i in sorted(order[:limit])]


def _check_episode(source: str) -> Callable[[Episode], None]:
    def validate(episode: Episode) -> None:
        lines = [line for scene in episode.scenes for line in scene.lines]
        speakers = {line.speaker for line in lines}
        if speakers != {"zundamon", "metan"}:
            raise ValueError(f"2 人の掛け合いになっていない（話者: {sorted(speakers)}）")
        total = sum(len(line.text) for line in lines)
        if not MIN_TOTAL_CHARS <= total <= MAX_TOTAL_CHARS:
            raise ValueError(f"セリフの合計が {total} 字（{MIN_TOTAL_CHARS}〜{MAX_TOTAL_CHARS} 字にする）")
        check_post_text(" ".join(line.text for line in lines), source)

    return validate


def write_shorts(llm: Llm, title: str, items: list[tuple[Row, Row]], job: Job, generation_id: str) -> list[Row]:
    """知識項目ごとに台本を書き、shorts の行にする。items は (知識項目の行, 元のチャンク)。"""

    def write(task: tuple[Row, Row]) -> Episode:
        item, chunk = task
        return llm.structured(
            prompts.EPISODE_SYSTEM,
            prompts.episode_user(title, item["summary"], item["topics"], chunk["text"]),
            Episode,
            validate=_check_episode(chunk["text"]),
        )

    return [
        {
            "owner_id": item["owner_id"],
            "material_id": item["material_id"],
            "generation_id": generation_id,
            "knowledge_item_id": item["id"],
            "episode": episode.model_dump(mode="json"),
        }
        for (item, _), episode in _parallel(select_items(items), write, job, "writing_shorts")
        if episode is not None
    ]


def run_regenerate_shorts(api: DataApi, llm: Llm, material_id: str) -> None:
    """表示中の世代の知識項目から、ショートの台本だけを書き直す。

    台本を書き直せた知識項目のショートだけを置き換える。書き直した分の音声は消えるので、あとで dopa tts を流す。
    """
    material = load_material(api, material_id)
    generation_id = material.get("current_generation_id")
    if not generation_id:
        raise LookupError("表示中の世代がない。先に dopa generate を最後まで流す")

    with run_job(api, material, "generate", status_on_failure=None) as job:
        llm.wait_until_ready()
        chunks = {c["id"]: c for c in api.select("chunks", {"material_id": f"eq.{material_id}"})}
        knowledge = api.select(
            "knowledge_items", {"material_id": f"eq.{material_id}", "generation_id": f"eq.{generation_id}"}
        )
        items = sorted(((k, chunks[k["chunk_id"]]) for k in knowledge), key=lambda kc: kc[1]["seq"])
        rows = write_shorts(llm, material["title"], items, job, generation_id)
        # 新しい台本を入れてから、同じ知識項目のそれより前のショートを消す（途中で失敗しても、消えたままにならない）
        inserted = api.insert("shorts", rows, returning=True)
        if inserted:
            ids = ",".join(sorted({row["knowledge_item_id"] for row in inserted}))
            since = min((row["created_at"] for row in inserted), key=datetime.fromisoformat)
            api.delete(
                "shorts",
                {"material_id": f"eq.{material_id}", "knowledge_item_id": f"in.({ids})", "created_at": f"lt.{since}"},
            )
        job.progress(len(rows), phase="done")
        print(f"ショートの台本 {len(rows)} 本を書き直した")
