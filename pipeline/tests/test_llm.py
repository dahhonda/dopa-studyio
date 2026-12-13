from dopa_pipeline.llm import WhitespaceGuard


def test_normal_json_is_not_runaway():
    guard = WhitespaceGuard(limit=20)
    chunks = [
        '{\n  "posts": [\n    {\n',
        '      "style": "tips",\n',
        '      "body": "本文\\n\\n次の段落"\n',
        "    }\n  ]\n}",
    ]
    assert not any(guard.feed(c) for c in chunks)


def test_long_run_of_raw_whitespace_is_runaway():
    guard = WhitespaceGuard(limit=20)
    assert not guard.feed('{"posts": [')
    assert not guard.feed("\n    \n    ")
    assert guard.feed("\n    \n    \n    \n    ")


def test_text_resets_the_run():
    guard = WhitespaceGuard(limit=20)
    guard.feed("\n" * 15)
    assert not guard.feed('"a"' + " " * 10)
    assert guard.run == 10
