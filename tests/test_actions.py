import pytest

from skipper.actions import ActionRefused, Actions, parse
from skipper.durations import parse_duration, say_duration
from skipper.memory import Memory


@pytest.mark.parametrize(
    "line,verb,arg",
    [
        ("open_app Safari", "open_app", "Safari"),
        ("open the Notes app", "open_app", "Notes"),
        ("open github.com", "open_url", "https://github.com"),
        ("open_url https://example.com/a?b=c", "open_url", "https://example.com/a?b=c"),
        ("open_url localhost:8765/shop", "open_url", "http://localhost:8765/shop"),  # a site on this computer
        ("open_url 127.0.0.1:3000", "open_url", "http://127.0.0.1:3000"),
        ("open_url localhost.evil.example", "open_url", "https://localhost.evil.example"),
        ("search best biryani in pune", "search", "best biryani in pune"),
        ("volume 30%", "volume", "30"),
        ("battery", "battery", ""),
        ("play lofi beats", "youtube", "lofi beats"),
    ],
)
def test_gate_accepts(line, verb, arg):
    a = parse(line)
    assert (a.verb, a.arg) == (verb, arg)


@pytest.mark.parametrize(
    "line",
    [
        "rm -rf /",
        "shell ls",
        "open_app ; rm -rf ~",
        "open_app ../../bin/sh",
        "open_url file:///etc/passwd",
        "open_url javascript:alert(1)",
        "open_url https://user:pass@evil.example",
        "volume 300",
        "timer forever",
        "search " + "x" * 500,
        "note",
    ],
)
def test_gate_refuses(line):
    with pytest.raises(ActionRefused):
        parse(line)


def test_timer_parses_duration_and_label():
    a = parse("timer 1h30m pasta")
    assert a.seconds == 5400 and a.arg == "pasta"


@pytest.mark.parametrize(
    "text,seconds,rest",
    [
        ("90s", 90, ""),
        ("5 minutes", 300, ""),
        ("1h30m tea", 5400, "tea"),
        ("an hour and a half", 5400, ""),
        ("10 min for the eggs", 600, "the eggs"),
        ("5", 300, ""),
    ],
)
def test_durations(text, seconds, rest):
    assert parse_duration(text) == (seconds, rest)


def test_say_duration():
    assert say_duration(5400) == "1 hour and 30 minutes"
    assert say_duration(61) == "1 minute and 1 second"


def test_memory_and_notes_and_dry_run(tmp_path):
    logs, spoken = [], []
    acts = Actions(Memory(tmp_path), say=spoken.append, log=logs.append)
    assert acts.run("remember Rohit prefers chai over coffee") is None
    assert acts.run("note buy milk") is None
    assert Memory(tmp_path).facts() == ["Rohit prefers chai over coffee"]
    assert "buy milk" in (tmp_path / "notes.md").read_text()
    assert acts.run("forget chai") is None
    assert Memory(tmp_path).facts() == []
    assert acts.run("forget unicorns") == "I didn't have anything like that remembered."
    assert acts.run("launch_missiles now").startswith("I couldn't do that")

    dry = Actions(Memory(tmp_path), say=spoken.append, log=logs.append, dry_run=True)
    assert dry.run("open_app Safari") is None
    assert logs[-1] == "dry run, would run: open_app Safari"
