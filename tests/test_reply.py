from skipper.reply import ReplyParser, clean_for_speech, split_sentences


def run(chunks):
    p = ReplyParser()
    items = []
    for c in chunks:
        items += p.feed(c)
    return items + p.flush()


def chars(text):
    return list(text)


def test_sentences_come_out_as_soon_as_complete():
    p = ReplyParser()
    assert p.feed("Sure thing, Boss") == []
    assert p.feed(". Opening") == [("say", "Sure thing, Boss.")]
    assert p.flush() == [("say", "Opening")]


def test_command_lines_are_run_not_spoken():
    text = "On it, Boss. Opening Safari.\n>> open_app Safari\nAnything else?"
    assert run(chars(text)) == [
        ("say", "On it, Boss."),
        ("say", "Opening Safari."),
        ("act", "open_app Safari"),
        ("say", "Anything else?"),
    ]


def test_command_written_mid_line():
    assert run(chars("Starting a timer now. >> timer 5m tea\nDone.")) == [
        ("say", "Starting a timer now."),
        ("act", "timer 5m tea"),
        ("say", "Done."),
    ]


def test_command_at_the_very_end_without_newline():
    assert run(chars("Searching.\n>> search best pizza near me")) == [
        ("say", "Searching."),
        ("act", "search best pizza near me"),
    ]


def test_command_line_is_held_until_complete():
    p = ReplyParser()
    assert p.feed(">") == []
    assert p.feed("> open_app Sa") == []
    assert p.feed("fari\n") == [("act", "open_app Safari")]


def test_abbreviations_and_decimals_do_not_split():
    sentences, rest = split_sentences("Dr. Banner said 3.5 is fine. Next ")
    assert sentences == ["Dr. Banner said 3.5 is fine."]
    assert rest == "Next "


def test_markdown_and_emoji_are_not_read_out():
    assert clean_for_speech("**Bold** move 🚀 — see [the docs](https://x.y) or https://a.b/c") == (
        "Bold move — see the docs or the link"
    )
    assert clean_for_speech("- first item") == "first item"
    assert clean_for_speech("***") == ""


def test_long_sentence_is_split_at_a_comma():
    long = "Well, " + "this is a very long sentence that keeps going and going, " * 4
    items = ReplyParser().feed(long)
    assert items and items[0][0] == "say"
