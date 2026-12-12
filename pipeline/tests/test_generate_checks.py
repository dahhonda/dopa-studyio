import pytest

from dopa_pipeline.generate_step import check_post_text, clean_text

SOURCE = "〔p.6〕\nこのパターンの良いところは、キャッシュが落ちてもデータベース\nから読めばサービスを続けられることだ。"


def test_normal_text_passes():
    check_post_text("キャッシュが止まっても、DB から読めばサービスは続けられる。設計の段階で決めておこう。", SOURCE)


def test_runs_of_whitespace_are_not_runaway():
    check_post_text("段落のあと、          空白が続いても\n\n\n\n\n\n\n問題にしない。", SOURCE)


def test_clean_text_collapses_whitespace():
    assert clean_text("  一行目        の続き  \n\n\n\n二行目 ") == "一行目 の続き\n\n二行目"


def test_runaway_repetition_is_rejected():
    with pytest.raises(ValueError, match="繰り返し"):
        check_post_text("クイズ：どれが正しい？ " + "😅 " * 10, SOURCE)


def test_too_many_emoji_is_rejected():
    with pytest.raises(ValueError, match="絵文字"):
        check_post_text("速い🚀 安い💰 うまい😋 最高🎉", SOURCE)


def test_verbatim_copy_across_line_breaks_is_rejected():
    # 原典では行の途中で改行されていても、空白を除いて比べる
    with pytest.raises(ValueError, match="丸写し"):
        check_post_text("ポイントは、キャッシュが落ちてもデータベースから読めばサービスを続けられることだ。", SOURCE)
