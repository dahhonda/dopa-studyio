import pytest

from dopa_pipeline.models.episode_schema import Episode
from dopa_pipeline.shorts_step import _check_episode, select_items


def test_select_items_keeps_book_order_of_most_important():
    items = [({"importance": imp}, {"seq": i}) for i, imp in enumerate([3, 5, 2, 5, 4])]
    assert [chunk["seq"] for _, chunk in select_items(items, limit=3)] == [1, 3, 4]


def episode(lines: list[tuple[str, str]]) -> Episode:
    return Episode.model_validate(
        {
            "title": "テストの動画",
            "scenes": [
                {"type": "dialogue", "heading": "見出し", "lines": [{"speaker": s, "text": t} for s, t in lines[:2]]},
                {"type": "dialogue", "heading": "見出し", "lines": [{"speaker": s, "text": t} for s, t in lines[2:]]},
            ],
        }
    )


def test_check_episode_requires_both_speakers_and_length():
    long_line = "これはテストのためのセリフで、それなりの長さがあるのだ。もう少し続けるのだ。"
    ok = episode([("zundamon", long_line), ("metan", long_line)] * 2)
    _check_episode("無関係な原典")(ok)

    with pytest.raises(ValueError, match="掛け合い"):
        _check_episode("無関係な原典")(episode([("metan", long_line)] * 4))
    with pytest.raises(ValueError, match="合計"):
        _check_episode("無関係な原典")(episode([("zundamon", "短い"), ("metan", "短い")] * 2))
