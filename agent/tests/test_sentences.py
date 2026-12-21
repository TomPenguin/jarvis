from jarvis_agent.sentences import SentenceSplitter, clean


def feed_all(parts):
    s = SentenceSplitter()
    out = []
    for p in parts:
        out += s.feed(p)
    return out + s.flush()


def test_cuts_at_sentence_ends_while_streaming():
    s = SentenceSplitter()
    assert s.feed("明日は晴れ") == []
    assert s.feed("です。傘は") == ["明日は晴れです。"]
    assert s.feed("要りません") == []
    assert s.flush() == ["傘は要りません"]


def test_keeps_closing_brackets_and_waits_for_double_marks():
    assert feed_all(["「了解です。」と", "申しました。"]) == ["「了解です。」", "と申しました。"]
    s = SentenceSplitter()
    assert s.feed("本当ですか？") == []
    assert s.feed("！ええ。") == ["本当ですか？！", "ええ。"]


def test_long_clause_cut_at_comma():
    s = SentenceSplitter(max_chars=10)
    out = s.feed("今日の東京は晴れのち曇り、最高気温は")
    assert out == ["今日の東京は晴れのち曇り、"]


def test_clean_drops_markup_and_urls():
    assert clean("**結果**は https://example.com/x を見て") == "結果は を見て"
    assert clean("- 一つ目\n- 二つ目") == "一つ目 二つ目"
    assert clean("[記事](https://a.b)です") == "記事です"


def test_newline_ends_a_sentence_and_empty_pieces_drop():
    assert feed_all(["一行目\n\n二行目"]) == ["一行目", "二行目"]
