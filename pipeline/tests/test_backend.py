import json

import pytest

from dopa_pipeline.backend import MAX_BODY_BYTES, _chunk_rows, sigv4_encoded_url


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
