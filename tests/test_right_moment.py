"""Help at the right moment (#16): one next step, offered as a card when a task ends and never while you're idle,
with Do it, Not now and Never for this, and Settings > Suggestions as the dial from Quiet to Chatty."""

import threading
import time
from datetime import datetime, timedelta

import pytest

from skipper import cli, suggest
from skipper.app.settings import SETTINGS, SUGGEST
from skipper.config import Config
from skipper.persona import SUGGEST_RULE, build_system_prompt
from skipper.suggest import DAY_MAX, MAX_LEN, PAUSE_AFTER, Suggestions, parse, refused

from test_app import FakeAssistant, FakeView
from test_wiring import assistant

MON_10 = datetime(2026, 12, 28, 10, 0)


# ---- what may be offered -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("request_", [
    "Remind me on the 5th to pay the electricity bill",  # a reminder may mention a bill
    "Move the invoice into Documents/Bills",
    "Draft a reply to Priya about Friday",
    "Kal subah 9 baje yaad dila dena",
    "उद्या सकाळी आठवण करून दे",
])
def test_reading_and_preparing_may_be_offered(request_):
    assert refused(request_) == ""


@pytest.mark.parametrize("request_", [
    "Pay the electricity bill now",
    "Send the report to Priya",
    "Delete the old downloads",
    "Buy the cheaper one",
    "Install the update",
    "Type my password into the bank site",
    "Rahul ko paise bhej do",
    "राहुल को पैसे भेजो",
    "राहुलला पैसे पाठव",
    "Open AnyDesk so they can help",
    "Remind me to log in to the bank with my OTP",  # never anything with a code, even as a reminder
    "Save my card 4111 1111 1111 1111 in Notes",
    "Remind me\nand then send it",
    "x" * (MAX_LEN + 1),
    "",
])
def test_paying_sending_deleting_and_secrets_never_are(request_):
    assert refused(request_)


def test_a_suggest_line_is_split_into_its_kind_and_request():
    assert parse("reminder | Remind me tomorrow at 10 to call the bank") == (
        "reminder", "Remind me tomorrow at 10 to call the bank")
    assert parse("File it in Documents") == ("other", "File it in Documents")
    assert parse(" Re-minder!! |  Call   the bank ") == ("reminder", "Call the bank")


# ---- the dial, Not now and Never for this ---------------------------------------------------------------------------


def test_quiet_never_offers_and_now_and_then_spaces_them_out(tmp_path):
    s = Suggestions(tmp_path)
    assert s.offer("file", "File it in Documents", "off", MON_10) == ("", "Settings > Suggestions is Quiet")
    assert s.offer("file", "File it in Documents", "some", MON_10) == ("File it in Documents", "")
    assert s.offer("note", "Make a note of it", "some", MON_10 + timedelta(minutes=5))[0] == ""  # too soon
    times = [MON_10 + timedelta(minutes=25 * i) for i in range(1, 6)]
    shown = [s.offer("note", "Make a note of it", "some", t)[0] for t in times]
    assert shown.count("Make a note of it") == DAY_MAX["some"] - 1  # four a day, the first included
    assert s.offer("note", "Make a note of it", "some", MON_10 + timedelta(days=1))[0]  # a new day


def test_chatty_offers_after_every_task(tmp_path):
    s = Suggestions(tmp_path)
    assert all(s.offer("file", "File it in Documents", "often", MON_10 + timedelta(seconds=i))[0]
               for i in range(5))


def test_never_for_this_turns_that_kind_off_and_reset_brings_it_back(tmp_path):
    s = Suggestions(tmp_path)
    assert s.answer("reminder", "never", MON_10)
    later = MON_10 + timedelta(days=30)
    assert s.offer("reminder", "Remind me to call the bank", "often", later) == ("", "you said never for reminder")
    assert s.offer("file", "File it in Documents", "often", later)[0]  # other kinds still come
    assert s.turned_off(later) == (["reminder"], {})
    assert s.reset() == 1
    assert s.offer("reminder", "Remind me to call the bank", "often", later + timedelta(hours=1))[0]


def test_three_not_nows_in_a_row_rest_that_kind_for_a_week(tmp_path):
    s = Suggestions(tmp_path)
    assert not s.answer("file", "not now", MON_10)
    assert not s.answer("file", "do", MON_10)  # a yes in between starts the count again
    rested = [s.answer("file", "not now", MON_10) for _ in range(PAUSE_AFTER)]
    assert rested == [False] * (PAUSE_AFTER - 1) + [True]
    assert s.offer("file", "File it", "often", MON_10 + timedelta(days=3))[1].startswith("file rests")
    assert s.turned_off(MON_10 + timedelta(days=3))[1] == {"file": "2027-01-04"}
    assert s.offer("file", "File it", "often", MON_10 + timedelta(days=8))[0] == "File it"


# ---- the brain proposes, SKIPPER keeps it until the task is over --------------------------------------------------


def test_the_brain_suggests_one_next_step_and_it_is_kept_not_run_or_said(tmp_path):
    a = assistant(tmp_path, "Downloaded it.\n>> screen download the electricity bill\n"
                            ">> suggest reminder | Remind me on the 5th to pay it\n>> suggest file | File it")
    a.handle("download my electricity bill")
    assert a.next_step == ("reminder", "Remind me on the 5th to pay it")  # only the first
    assert a.speaker.said == ["Downloaded it."]


def test_no_next_step_after_a_screen_task_that_did_not_finish(tmp_path):
    a = assistant(tmp_path, "On it.\n>> screen download the bill\n>> suggest file | File it in Documents")
    a._agent.run = lambda task, look=False, language="": "stopped"
    a.handle("download my bill")
    assert a.next_step is None
    a._agent.run = lambda task, look=False, language="": "done"
    a.handle("download my bill")
    assert a.next_step == ("file", "File it in Documents")


def test_the_rule_is_in_the_prompt_unless_suggestions_are_quiet(tmp_path):
    assert SUGGEST_RULE in build_system_prompt(Config(home=tmp_path), [])
    assert SUGGEST_RULE not in build_system_prompt(Config(home=tmp_path, suggest="off"), [])
    assert "Never suggest paying" in SUGGEST_RULE and ">> suggest" in SUGGEST_RULE


# ---- the card in the panel -----------------------------------------------------------------------------------------


class CardView(FakeView):
    def __init__(self):
        super().__init__()
        self.cards = []
        self.shown = threading.Event()

    def suggest(self, text):
        self.cards.append(text)
        if text:
            self.shown.set()


class Suggesting(FakeAssistant):
    """Like FakeAssistant, and its reply ends with a next step: "file | File it in Documents"."""

    def handle(self, text, language="", opened=""):
        super().handle(text, language, opened)
        self.next_step = ("file", "File it in Documents") if text != "plain" else None
        return True


def card_controller(tmp_path, monkeypatch, level="often"):
    view = CardView()
    made = []

    def make(cfg, console):
        made.append(Suggesting(cfg, console))
        return made[-1]

    from skipper.app.controller import Controller

    c = Controller(Config(home=tmp_path, suggest=level), view, make_assistant=make)
    return c, view, made


def test_a_card_comes_when_the_task_ends_and_do_it_asks_him(tmp_path, monkeypatch):
    c, view, made = card_controller(tmp_path, monkeypatch)
    assert c.submit("download my bill")
    c.wait(2)
    assert view.cards == ["File it in Documents"]
    assert view.states[-1] == "idle"  # the task was over before the card came
    assert c.next_step("do")
    c.wait(2)
    assert made[0].handled[-1][0] == "File it in Documents"  # exactly what the card showed
    assert view.cards[:2] == ["File it in Documents", ""]


def test_not_now_and_never_answer_the_card_and_run_nothing(tmp_path, monkeypatch):
    c, view, made = card_controller(tmp_path, monkeypatch)
    c.submit("download my bill")
    c.wait(2)
    assert c.next_step("never") and view.cards[-1] == ""
    assert made[0].handled == [("download my bill", "")]
    assert not c.next_step("do")  # no card up: nothing to do
    c.submit("download it again")
    c.wait(2)
    assert view.cards.count("File it in Documents") == 1  # that kind is off now


def test_no_card_after_stop_a_routine_or_quiet(tmp_path, monkeypatch):
    c, view, made = card_controller(tmp_path, monkeypatch)
    c.submit("download my bill", suggest=False)  # a routine: you may be away
    c.wait(2)
    assert view.cards == []
    c2, view2, _ = card_controller(tmp_path / "quiet", monkeypatch, level="off")
    c2.submit("download my bill")
    c2.wait(2)
    assert view2.cards == []
    gate = threading.Event()
    c3, view3, _ = card_controller(tmp_path / "stopped", monkeypatch)
    c3._make_assistant = lambda cfg, console: Suggesting(cfg, console, gate=gate)
    c3.submit("download my bill")
    c3.stop()
    gate.set()
    c3.wait(2)
    assert view3.cards == []


def test_a_new_task_or_waiting_too_long_takes_the_card_away(tmp_path, monkeypatch):
    monkeypatch.setattr("skipper.app.controller.SHOW_S", 0.05)
    c, view, made = card_controller(tmp_path, monkeypatch)
    c.submit("download my bill")
    c.wait(2)
    assert view.shown.wait(1)
    deadline = datetime.now() + timedelta(seconds=2)
    while view.cards[-1] != "" and datetime.now() < deadline:
        time.sleep(0.01)
    assert view.cards[-1] == "" and c._next is None  # nobody answered: gone, and that's neither yes nor no
    monkeypatch.setattr("skipper.app.controller.SHOW_S", 30)
    c.submit("download it again")  # "often": straight away
    c.wait(2)
    assert view.cards[-1] == "File it in Documents"
    c.submit("plain")
    c.wait(2)
    assert view.cards[-1] == "" and c._next is None


def test_the_setting_and_its_default(tmp_path):
    assert SUGGEST in SETTINGS and Config(home=tmp_path).suggest == "some"
    assert [v for _, v in SUGGEST.choices] == list(suggest.LEVELS)
    assert SUGGEST.label_for("off") == "Quiet" and SUGGEST.label_for("often") == "Chatty"


def test_skipper_suggestions_lists_what_is_off_and_resets_it(tmp_path, capsys):
    cfg = Config(home=tmp_path)
    Suggestions(tmp_path).answer("reminder", "never", datetime.now())
    assert cli.cmd_suggestions(cfg, "list") == 0
    out = capsys.readouterr().out
    assert "Now and then" in out and "never: reminder" in out and "skipper suggestions reset" in out
    assert cli.cmd_suggestions(cfg, "reset") == 0
    assert "Brought back 1 kind" in capsys.readouterr().out
    cli.cmd_suggestions(cfg, "reset")
    assert "Nothing was turned off" in capsys.readouterr().out
