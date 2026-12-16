import pytest

from dopa_pipeline.generate_step import _check_styles, _parallel, assign_styles, check_post_text, clean_text, saved_quiz
from dopa_pipeline.llm import LlmOutputError

SOURCE = "〔p.6〕\nこのパターンの良いところは、キャッシュが落ちてもデータベース\nから読めばサービスを続けられることだ。"


def test_normal_text_passes():
    check_post_text("キャッシュが止まっても、DB から読めばサービスは続けられる。設計の段階で決めておこう。", SOURCE)


def test_runs_of_whitespace_are_not_runaway():
    check_post_text("段落のあと、          空白が続いても\n\n\n\n\n\n\n問題にしない。", SOURCE)


def test_large_numbers_and_rules_are_not_runaway():
    check_post_text("1 日に 1000000 件のリクエストをさばく。", SOURCE)
    check_post_text("ここまでが前提。\n======\nここからが本題。", SOURCE)
    check_post_text("背景色は #FFFFFF、キーは sk-XXXXXXXX のように伏せる。", SOURCE)
    check_post_text("予算は１０００００００円。\n──────\n次の話題。", SOURCE)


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


def _post(style, quiz):
    from dopa_pipeline.models.post_generation_schema import Post

    return Post.model_validate({"style": style, "body": "あ" * 50, "detail": "い" * 100, "quiz": quiz})


QUIZ = {
    "question": "どれが正しい？",
    "choices": ["甲", "乙"],
    "answer_index": 1,
    "explanation": "乙が正しい理由の説明。",
}


def _generation(*posts):
    from dopa_pipeline.models.post_generation_schema import PostGeneration

    return PostGeneration(posts=list(posts))


def test_styles_rotate_and_a_quarter_are_quizzes():
    styles = [s for i in range(12) for s in assign_styles(i, importance=3)]
    assert styles.count("quiz") == 6  # 24 本中 6 本
    for i in range(12):
        assert len(set(assign_styles(i, 3))) == 2  # 同じ切り口を重ねない


def test_important_items_get_three_posts():
    assert len(assign_styles(0, importance=5)) == 3
    assert len(set(assign_styles(1, importance=4))) == 3


def test_styles_must_match_the_request():
    check = _check_styles(["surprise", "quiz"])
    check(_generation(_post("surprise", None), _post("quiz", QUIZ)))
    with pytest.raises(ValueError, match="切り口が指定と違う"):
        check(_generation(_post("surprise", None), _post("tips", None)))
    with pytest.raises(ValueError, match="quiz がない"):
        check(_generation(_post("surprise", None), _post("quiz", None)))


def test_quiz_answer_index_is_generated_last():
    # 正解の番号のあとに解説などが続くと、LLM が番号を書いたところで閉じようとして閉じられず、空白を出し続ける
    from dopa_pipeline.models.post_generation_schema import PostGeneration

    quiz = PostGeneration.model_json_schema()["$defs"]["Quiz"]["properties"]
    assert list(quiz)[-1] == "answer_index"


def test_quiz_on_non_quiz_post_is_dropped():
    assert saved_quiz(_post("tips", QUIZ)) is None
    assert saved_quiz(_post("quiz", QUIZ))["answer_index"] == 1
    _check_styles(["tips"])(_generation(_post("tips", {**QUIZ, "answer_index": 3})))


def test_reply_calls_are_rejected():
    with pytest.raises(ValueError, match="返信"):
        check_post_text("あなたならどうする？回答はリプライ欄へ！", SOURCE)


def test_choice_labels_are_removed():
    quiz = {**QUIZ, "choices": ["A) 甲", "Ｂ．乙", "(c) 丙", "4. 丁"]}
    assert saved_quiz(_post("quiz", quiz))["choices"] == ["甲", "乙", "丙", "丁"]


def test_letter_labels_before_numbers_are_removed():
    quiz = {**QUIZ, "choices": ["Ａ．３層", "B)4 つ", "(C)2 回"]}
    assert saved_quiz(_post("quiz", quiz))["choices"] == ["３層", "4 つ", "2 回"]


def test_quiz_body_must_not_list_numeric_choices():
    body = "いくつある？ A)3 つ B)4 つ C)5 つ のどれだろう。"
    choices = ["A)3 つ", "B)4 つ", "C)5 つ"]
    post = _post("quiz", {**QUIZ, "choices": choices, "answer_index": 0}).model_copy(update={"body": body})
    with pytest.raises(ValueError, match="本文に選択肢"):
        _check_styles(["quiz"])(_generation(post))


def test_numeric_choices_are_kept():
    quiz = {**QUIZ, "choices": ["1.5 秒", "3:1 の比率", "4、5 回", "１．５秒"]}
    assert saved_quiz(_post("quiz", quiz))["choices"] == quiz["choices"]


def test_quiz_body_must_not_list_the_choices():
    body = "どれが正しい？ A) 甲を選ぶ B) 乙を選ぶ のどちらだろうか。考えてみよう。" + "。" * 20
    post = _post("quiz", {**QUIZ, "choices": ["A) 甲を選ぶ", "B) 乙を選ぶ"]}).model_copy(update={"body": body})
    with pytest.raises(ValueError, match="本文に選択肢"):
        _check_styles(["quiz"])(_generation(post))


def test_quiz_body_may_mention_short_choices():
    body = "TCP と UDP、再送するのはどっち？ 通信の信頼性を思い出してみよう。"
    post = _post("quiz", {**QUIZ, "choices": ["TCP", "UDP"], "answer_index": 0}).model_copy(update={"body": body})
    _check_styles(["quiz"])(_generation(post))


def test_technical_terms_and_code_are_not_copies():
    source = "〔p.4〕\nこれを coordinated omission（協調的な欠落）と呼ぶ。\nSELECT * FROM authors WHERE id = ?;"
    check_post_text("負荷試験で起きる coordinated omission（協調的な欠落）に注意しよう。", source)
    check_post_text("まとめて取るなら SELECT * FROM authors WHERE id IN (...) を使う。", source)


class FakeJob:
    def progress(self, done, total=None, phase=None):
        pass


def _fail_odd(n: int) -> int:
    if n % 2:
        raise LlmOutputError(f"{n} は不正")
    return n


def test_parallel_skips_a_few_invalid_outputs():
    results = _parallel([0, 1, 2], _fail_odd, FakeJob(), "extracting")
    assert [r for _, r in results] == [0, None, 2]


def test_parallel_fails_when_most_outputs_are_invalid():
    # ほとんど空の結果で世代を切り替えて、前の投稿を消さないため
    with pytest.raises(RuntimeError):
        _parallel([1, 2, 3], _fail_odd, FakeJob(), "extracting")
