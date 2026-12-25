"""Wave 2, the partner: memory you can see (#12), one honest personality (#13), and everyday work in Reminders,
Calendar and Mail (#15). AppleScript is faked: no real app is touched."""

import json
import subprocess
from datetime import datetime

import pytest

from skipper import everyday
from skipper.actions import Actions
from skipper.config import Config
from skipper.journal import Journal
from skipper.memory import Memory
from skipper.persona import HONESTY, build_system_prompt


def acts(tmp_path):
    a = Actions(Memory(tmp_path), say=print, log=lambda _l: None)
    a.system = "Darwin"
    a.journal = Journal(tmp_path)
    return a


# ---- memory you can see (#12) ---------------------------------------------------------------------------------


def test_each_fact_keeps_where_it_came_from(tmp_path):
    m = Memory(tmp_path)
    m.remember("Asha prefers tea")
    m.remember("The office is in Pune", source="Claude Code asked")
    e = m.entries()
    assert [(x.text, x.source) for x in e] == [("Asha prefers tea", "you asked"),
                                              ("The office is in Pune", "Claude Code asked")]
    assert all(x.when > 0 for x in e)
    assert m.delete("Asha prefers tea") and not m.delete("nothing like it")
    assert [x.text for x in m.entries()] == ["The office is in Pune"]
    assert list(json.loads(m.path.read_text())["about"]) == ["The office is in Pune"]  # no orphans


def test_facts_saved_before_015_still_read(tmp_path):
    (tmp_path / "memory.json").write_text(json.dumps({"facts": ["Likes chai"]}))
    e = Memory(tmp_path).entries()
    assert e[0].text == "Likes chai" and e[0].when == 0 and e[0].source == ""


def test_export(tmp_path):
    m = Memory(tmp_path)
    m.remember("Works at a bank")
    out = json.loads(m.export())
    assert out["facts"][0]["text"] == "Works at a bank" and "instructions" in out


def test_secrets_are_never_remembered(tmp_path):
    a = acts(tmp_path)
    assert a.run("remember my card is 4111 1111 1111 1111").startswith("I won't remember that")
    assert Memory(tmp_path).facts() == []
    assert a.run("remember Asha's birthday is 12 March") is None
    assert Memory(tmp_path).facts() == ["Asha's birthday is 12 March"]


def test_private_mode(tmp_path):
    a = acts(tmp_path)
    a.private_mode = lambda: True
    assert a.run("remember I like jazz") == "Private mode is on, so I'm not remembering anything new."
    assert Memory(tmp_path).facts() == []


def test_private_mode_keeps_facts_from_the_brain(tmp_path, monkeypatch):
    from test_journal import assistant

    a = assistant(tmp_path)
    a.memory.remember("Lives in Nashik")
    sent = []
    monkeypatch.setattr(a.provider, "stream", lambda s, m: sent.append(s) or iter(["Okay."]))
    a._handle_model("hello")
    assert "Lives in Nashik" in sent[-1]
    a.cfg.private = "on"
    a._handle_model("hello")
    assert "Lives in Nashik" not in sent[-1]


def test_the_memory_cli(tmp_path, capsys):
    from skipper.cli import cmd_memory

    Memory(tmp_path).remember("Likes cricket")
    cmd_memory(Config(home=tmp_path), "show")
    out = capsys.readouterr().out
    assert "Likes cricket" in out and "you asked" in out
    cmd_memory(Config(home=tmp_path), "export")
    assert json.loads(capsys.readouterr().out)["facts"][0]["text"] == "Likes cricket"


# ---- honest first (#13) ---------------------------------------------------------------------------------------


def test_the_honesty_rule_is_in_every_prompt(tmp_path):
    for model in ("chatgpt", "claude-code"):
        prompt = build_system_prompt(Config(home=tmp_path, model=model), [])
        assert all(rule in prompt for rule in HONESTY)
    assert "never make up a fact" in HONESTY[0]


# ---- Reminders, Calendar and Mail (#15) -----------------------------------------------------------------------


class FakeOsa:
    def __init__(self, out="x-apple-reminder://ABC", code=0, err=""):
        self.calls, self.out, self.code, self.err = [], out, code, err

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw.get("input", "")))
        return subprocess.CompletedProcess(argv, self.code, self.out, self.err)


def test_parsing_what_the_brain_sends():
    assert everyday.split_reminder("Buy milk") == ("Buy milk", None)
    assert everyday.split_reminder("2026-12-26 | Call Asha") == ("Call Asha", datetime(2026, 12, 26, 9, 0))
    assert everyday.split_event("2026-12-26 15:00 | Dentist") == ("Dentist", datetime(2026, 12, 26, 15, 0), 60)
    assert everyday.split_draft("| Hi | Body")[0] == ""
    for bad in (lambda: everyday.split_reminder("tomorrow | x"), lambda: everyday.split_event("Dentist"),
                lambda: everyday.split_draft("not-an-email | Hi | x"), lambda: everyday.split_reminder("  ")):
        with pytest.raises(everyday.EverydayError):
            bad()


def test_your_words_are_arguments_never_script():
    osa = FakeOsa()
    everyday.add_reminder('Say "hi" & end tell', datetime(2026, 12, 26, 9, 30), osa)
    argv, script = osa.calls[0]
    assert argv[:2] == ["osascript", "-"] and argv[2] == 'Say "hi" & end tell'
    assert argv[3:] == ["1", "2026", "12", "26", str(9 * 60 + 30)]
    assert 'Say "hi"' not in script and "on run argv" in script


def test_a_reminder_with_undo(tmp_path, monkeypatch):
    osa = FakeOsa()
    monkeypatch.setattr("skipper.actions._run_input", osa)
    a = acts(tmp_path)
    assert a.run("reminder 2026-12-26 09:30 | Call the bank") == \
        "Added to Reminders: Call the bank Sat 26 Dec, 09:30."
    step = a.journal.last()
    assert step.undo == {"kind": "reminder", "id": "x-apple-reminder://ABC"}
    osa.out = ""
    assert a.undo(step) == (True, "")
    assert osa.calls[-1][0][2] == "x-apple-reminder://ABC" and "delete" in osa.calls[-1][1]


def test_an_event_in_the_calendar(tmp_path, monkeypatch):
    osa = FakeOsa(out="UID-1")
    monkeypatch.setattr("skipper.actions._run_input", osa)
    a = acts(tmp_path)
    assert a.run("event 2026-12-26 15:00 30 | Dentist").startswith("Added to your calendar: Dentist")
    assert osa.calls[0][0][2:] == ["Dentist", "2026", "12", "26", str(15 * 60), "30"]
    assert a.journal.last().undo == {"kind": "event", "id": "UID-1"}


def test_a_mail_draft_is_never_sent(tmp_path, monkeypatch):
    osa = FakeOsa(out="")
    monkeypatch.setattr("skipper.actions._run_input", osa)
    a = acts(tmp_path)
    said = a.run("draft asha@example.com | Tomorrow | Hi Asha,\\nSee you at 5.")
    assert said == "The mail to asha@example.com is open in Mail. Read it, and send it when you're happy."
    argv, script = osa.calls[0]
    assert argv[2:] == ["asha@example.com", "Tomorrow", "Hi Asha,\nSee you at 5."]
    assert "send" not in script.lower().replace("sender", "")  # he opens it; you press Send
    assert a.journal.last().why == "draft"
    assert a.run("draft | Card | my card 4111 1111 1111 1111").startswith("I couldn't do that in Mail: I won't")


def test_when_macos_hasnt_allowed_the_app(tmp_path, monkeypatch):
    monkeypatch.setattr("skipper.actions._run_input", FakeOsa(code=1, err="execution error: Not authorized to send "
                                                                          "Apple events to Reminders. (-1743)"))
    said = acts(tmp_path).run("reminder Buy milk")
    assert said.startswith("I couldn't do that in Reminders: macOS hasn't let SKIPPER use that app yet")


# ---- the privacy filter (#18) ---------------------------------------------------------------------------------


def test_what_counts_as_private_on_screen():
    from skipper.screen.privacy import private_text

    assert private_text("Card 4111 1111 1111 1111") and private_text("PAN: ABCPD1234F")
    assert private_text("Your OTP is 482913") and private_text("482913 is your verification code")
    assert not private_text("Order #48291 shipped") and not private_text("Price 2,850.00") and not private_text("")


def test_the_mask_paints_the_boxes():
    import io

    from PIL import Image

    from skipper.screen.privacy import mask

    buf = io.BytesIO()
    Image.new("RGB", (200, 100), (255, 255, 255)).save(buf, "PNG")
    out = Image.open(io.BytesIO(mask(buf.getvalue(), "image/png", [(50, 20, 60, 30)])))
    assert out.getpixel((80, 35))[0] < 60 and out.getpixel((10, 10)) == (255, 255, 255)
    assert mask(b"same", "image/png", []) == b"same"


def test_screenshots_leave_without_private_numbers(tmp_path):
    import io

    from PIL import Image

    from test_agent import make, step

    agent, brain, said, logged, asked, commands = make(tmp_path, [step("Done.", [], "done")])
    agent.hands.private_frames = lambda: [(100.0, 100.0, 200.0, 40.0)]  # a card number at this spot
    agent.run("what's my balance")
    sent = Image.open(io.BytesIO(brain.calls[0]["image"])) if "image" in brain.calls[0] else None
    assert any("Hid 1 private thing" in line for line in logged)
    if sent is not None:
        x, y = round(200 * sent.width / 1440), round(120 * sent.height / 900)
        assert sum(sent.convert("RGB").getpixel((x, y))) < 200


def test_nothing_private_nothing_changed(tmp_path):
    from test_agent import make, step

    agent, brain, said, logged, asked, commands = make(tmp_path, [step("Done.", [], "done")])
    agent.hands.private_frames = lambda: []
    agent.run("look")
    assert not any("Hid" in line for line in logged)
