"""jobs テーブルへの進捗の書き込み。資料管理画面はこれを見て進捗を表示する。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from dopa_pipeline.backend import DataApi, Row


def now() -> str:
    return datetime.now(UTC).isoformat()


class Job:
    def __init__(self, api: DataApi, row: Row):
        self.api = api
        self.id: str = row["id"]

    def progress(self, done: int, total: int | None = None, phase: str | None = None) -> None:
        values: Row = {"progress_done": done, "updated_at": now()}
        if total is not None:
            values["progress_total"] = total
        if phase is not None:
            values["phase"] = phase
        self.api.update("jobs", {"id": f"eq.{self.id}"}, values)


@contextmanager
def run_job(api: DataApi, material: Row, kind: str, status_on_failure: str | None = "failed") -> Iterator[Job]:
    """ジョブを running で作り、抜けるときに succeeded / failed にする。

    失敗したときは資料の状態を status_on_failure にする（None なら変えない）。表示中の投稿が残る処理では、
    失敗しても資料は使えるので failed にしない。
    """
    row = api.insert(
        "jobs",
        [
            {
                "owner_id": material["owner_id"],
                "material_id": material["id"],
                "kind": kind,
                "status": "running",
                "started_at": now(),
            }
        ],
        returning=True,
    )[0]
    job = Job(api, row)
    try:
        yield job
    except BaseException as e:
        api.update(
            "jobs",
            {"id": f"eq.{job.id}"},
            {"status": "failed", "error": f"{type(e).__name__}: {e}"[:2000], "finished_at": now(), "updated_at": now()},
        )
        if status_on_failure is not None:
            api.update("materials", {"id": f"eq.{material['id']}"}, {"status": status_on_failure, "updated_at": now()})
        raise
    api.update("jobs", {"id": f"eq.{job.id}"}, {"status": "succeeded", "finished_at": now(), "updated_at": now()})
