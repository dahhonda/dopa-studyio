"""解析ステップ: PDF を読み、チャンクと図を保存する（本番では Fargate で動く）。"""

import uuid

from dopa_pipeline.backend import DataApi, Row
from dopa_pipeline.jobs import now, run_job
from dopa_pipeline.parse import parse_pdf
from dopa_pipeline.storage import Storage, content_type, material_key


def load_material(api: DataApi, material_id: str) -> Row:
    rows = api.select("materials", {"id": f"eq.{material_id}"})
    if not rows:
        raise LookupError(f"資料が見つからない: {material_id}")
    return rows[0]


def load_current_generation(api: DataApi, material_id: str) -> tuple[Row, str]:
    """資料と、その表示中の世代の id。表示中の世代が無ければ LookupError。"""
    material = load_material(api, material_id)
    generation_id = material.get("current_generation_id")
    if not generation_id:
        raise LookupError("表示中の世代がない。先に dopa generate を最後まで流す")
    return material, generation_id


def run_parse(api: DataApi, storage: Storage, material_id: str) -> None:
    material = load_material(api, material_id)
    by_id = {"id": f"eq.{material_id}"}
    api.update("materials", by_id, {"status": "parsing", "updated_at": now()})

    with run_job(api, material, "parse") as job:
        result = parse_pdf(storage.get(material_key(material_id, "source.pdf")))
        owner = {"owner_id": material["owner_id"], "material_id": material_id}

        # 解析し直す場合は前の結果を消す（チャンクを消すと、そこから作った知識項目・投稿・ショートも消える）。
        # 消える世代を表示中のままにしないよう、先に表示中の世代の指し先を外す
        api.update("materials", by_id, {"current_generation_id": None, "updated_at": now()})
        api.delete("chunks", {"material_id": f"eq.{material_id}"})
        api.delete("figures", {"material_id": f"eq.{material_id}"})

        api.insert(
            "chunks",
            [
                {
                    **owner,
                    "seq": c.seq,
                    "toc_path": c.toc_path,
                    "page_start": c.page_start,
                    "page_end": c.page_end,
                    "text": c.text,
                }
                for c in result.chunks
            ],
        )
        job.progress(len(result.chunks), phase="figures")

        figure_rows: list[Row] = []
        for figure in result.figures:
            figure_id = str(uuid.uuid4())
            original_key = material_key(material_id, f"figures/{figure_id}.{figure.original_ext}")
            storage.put(original_key, figure.original, content_type(figure.original_ext))
            preview_key = None
            if figure.preview is not None:
                preview_key = material_key(material_id, f"figures/{figure_id}.preview.png")
                storage.put(preview_key, figure.preview, content_type("png"))
            figure_rows.append(
                {
                    **owner,
                    "id": figure_id,
                    "page": figure.page,
                    "bbox": list(figure.bbox),
                    "kind": figure.kind,
                    "original_s3_key": original_key,
                    "preview_s3_key": preview_key,
                    "caption_candidate": figure.caption_candidate,
                }
            )
        api.insert("figures", figure_rows)

        values: Row = {"page_count": result.page_count, "updated_at": now()}
        if not material.get("author") and result.author:
            values["author"] = result.author
        api.update("materials", by_id, values)
