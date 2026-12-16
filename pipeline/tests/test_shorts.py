import io
import wave

import pytest

from dopa_pipeline.llm import LlmOutputError
from dopa_pipeline.models.episode_schema import Episode
from dopa_pipeline.shorts_step import _check_episode, select_items, write_shorts
from dopa_pipeline.tts_step import LEAD_IN, LINE_GAP, SCENE_GAP, TAIL, build_audio

RATE = 1000


def fake_wav(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"\1\0" * round(seconds * RATE))
    return out.getvalue()


EPISODE = {
    "title": "テストの動画",
    "scenes": [
        {
            "type": "dialogue",
            "heading": "見出し1",
            "lines": [{"speaker": "zundamon", "text": "あ"}, {"speaker": "metan", "text": "いい"}],
        },
        {"type": "dialogue", "heading": "見出し2", "lines": [{"speaker": "metan", "text": "ううう"}]},
    ],
}


def test_build_audio_timeline_follows_real_lengths():
    # セリフの文字数 = 秒数になる偽の合成
    audio, timeline, duration = build_audio(EPISODE, lambda text, speaker: fake_wav(len(text)))

    first_end = LEAD_IN + 1
    second_start = first_end + LINE_GAP
    third_start = round(second_start + 2 + SCENE_GAP, 3)
    assert timeline == [
        {"scene": 0, "line": 0, "start": LEAD_IN, "end": first_end},
        {"scene": 0, "line": 1, "start": second_start, "end": second_start + 2},
        {"scene": 1, "line": 0, "start": third_start, "end": round(third_start + 3, 3)},
    ]
    assert duration == pytest.approx(third_start + 3 + TAIL)
    with wave.open(io.BytesIO(audio)) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(duration)


def test_select_items_keeps_book_order_of_most_important():
    items = [({"importance": imp}, {"seq": i}) for i, imp in enumerate([3, 5, 2, 5, 4])]
    assert [chunk["seq"] for _, chunk in select_items(items, limit=3)] == [1, 3, 4]


class FailingLlm:
    def structured(self, *args, **kwargs):
        raise LlmOutputError("不正")


class FakeJob:
    def progress(self, done, total=None, phase=None):
        pass


def test_write_shorts_goes_on_when_no_script_is_valid():
    # 台本が書けなくても、投稿だけの世代に切り替えられるようにする
    items = [({"importance": 3, "summary": "要点", "topics": []}, {"text": "本文"})]
    assert write_shorts(FailingLlm(), "書名", items, FakeJob(), "generation") == []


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
