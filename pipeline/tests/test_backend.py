import json

import httpx
import pytest
from botocore.credentials import Credentials

from dopa_pipeline import backend
from dopa_pipeline.backend import (
    MAX_BODY_BYTES,
    MAX_ROWS_PER_READ,
    DataApi,
    DataApiError,
    _chunk_rows,
    sigv4_encoded_url,
)


def test_comma_in_query_is_encoded_like_sigv4():
    # httpx はカンマをそのまま送るが、SigV4 の署名は %2C で計算する（docs/design.md「スパイクで分かったこと」）
    url = sigv4_encoded_url("https://x.backend.amplify.app/rest/materials?select=id,title&id=eq.abc")
    assert url == "https://x.backend.amplify.app/rest/materials?select=id%2Ctitle&id=eq.abc"


def test_rows_are_split_under_the_body_limit():
    rows = [{"text": "あ" * 2000} for _ in range(100)]
    batches = list(_chunk_rows(rows))
    assert sum(len(b) for b in batches) == 100
    assert len(batches) > 1
    for batch in batches:
        assert len(json.dumps(batch, ensure_ascii=False).encode()) <= MAX_BODY_BYTES


def test_a_row_too_large_is_an_error():
    with pytest.raises(ValueError):
        list(_chunk_rows([{"text": "x" * (MAX_BODY_BYTES + 1)}]))


def _api(handler) -> DataApi:
    return DataApi(
        "https://x.backend.amplify.app",
        "ap-northeast-1",
        Credentials("a", "b"),
        httpx.Client(transport=httpx.MockTransport(handler)),
    )


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(backend.time, "sleep", lambda _: None)


def test_select_reads_past_the_row_limit():
    total = MAX_ROWS_PER_READ + 1
    offsets = []

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        rows = [{"id": i} for i in range(offset, min(offset + MAX_ROWS_PER_READ, total))]
        return httpx.Response(200, json=rows)

    assert len(_api(handler).select("knowledge_items")) == total
    assert offsets == [0, MAX_ROWS_PER_READ]


def test_idempotent_requests_are_retried_after_transient_errors():
    responses = iter([httpx.ConnectError("切断"), httpx.Response(502), httpx.Response(204)])

    def handler(request: httpx.Request) -> httpx.Response:
        result = next(responses)
        if isinstance(result, Exception):
            raise result
        return result

    _api(handler).update("jobs", {"id": "eq.1"}, {"progress_done": 1})


def test_insert_is_not_retried_after_a_lost_response():
    # 届いたのに応答だけ失われた POST を送り直すと、行が重複しうる
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("応答なし")

    with pytest.raises(httpx.ReadTimeout):
        _api(handler).insert("posts", [{"body": "x"}])
    assert len(calls) == 1


def test_insert_is_not_retried_after_502():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(502)

    with pytest.raises(DataApiError):
        _api(handler).insert("posts", [{"body": "x"}])
    assert len(calls) == 1
