"""Clicking through Accessibility: the real label under a click, pressing without moving your pointer,
and asking before buttons that send, delete or pay."""

import pytest
from test_agent import act, make, step
from test_full_access import full

from skipper.screen.ax import Element, find_target
from skipper.screen.safety import button_risk


class FakeAX:
    """A tiny accessibility tree: {(x, y): element}, and each element's parent."""

    def __init__(self, at, parents=None):
        self.at, self.parents = at, parents or {}

    def element_at(self, x, y):
        return self.at.get((x, y))

    def parent(self, el):
        return self.parents.get(id(el))


def el(role, title="", pid=42, actions=("AXPress",), **kw):
    return Element(role, title, pid=pid, actions=actions, **kw)


def test_the_text_inside_a_button_finds_the_button():
    text, button = el("AXStaticText", "Send", actions=()), el("AXButton", "Send")
    ax = FakeAX({(10, 10): text}, {id(text): button})
    assert find_target(ax, 10, 10, own_pid=1) is button


def test_an_icon_button_gets_the_label_of_what_is_inside_it():
    image, button = el("AXImage", "Compose", actions=()), el("AXButton", "")
    ax = FakeAX({(1, 1): image}, {id(image): button})
    target = find_target(ax, 1, 1, own_pid=1)
    assert target is button and target.describe() == 'the "Compose" button'


def test_a_row_in_a_list_isnt_pressed_but_its_label_is_known():
    text, row, table = el("AXStaticText", "Inbox", actions=()), el("AXRow", actions=()), el("AXTable", actions=())
    ax = FakeAX({(5, 5): text}, {id(text): row, id(row): table})
    target = find_target(ax, 5, 5, own_pid=1)
    assert target is text and not target.pressable and target.describe() == 'the "Inbox" text'


def test_skippers_own_panel_and_empty_space_are_nothing():
    assert find_target(FakeAX({(1, 1): el("AXButton", "Stop", pid=7)}), 1, 1, own_pid=7) is None
    assert find_target(FakeAX({}), 1, 1, own_pid=7) is None


def test_fields_are_described_but_never_read():
    assert el("AXTextField", subrole="AXSecureTextField", actions=()).describe() == "a password field"
    assert el("AXTextField", "To:", actions=()).focusable
    assert not el("AXTextArea", actions=()).focusable  # where the click lands in the text matters
    # Finder's file names in list view are text fields you can't type in: a real click selects the file
    assert not el("AXTextField", "invoice.pdf", actions=(), editable=False).focusable


@pytest.mark.parametrize("label,what", [
    ("Send", ("send or post it", False)), ("Reply All", ("send or post it", False)), ("Post", ("send or post it", False)),
    ("Move to Trash", ("delete or remove it", True)), ("Delete", ("delete or remove it", True)),
    ("Delete Immediately", ("delete it for good", False)), ("Empty Trash", ("delete it for good", False)),
    ("Shut Down", ("end everything you have open", False)), ("भेजें", ("send or post it", False)),
    ("पाठवा", ("send or post it", False)), ("हटाएँ", ("delete or remove it", True)),
    ("Save", None), ("Open", None), ("Sending options", None), ("", None),
])
def test_button_risk(label, what):
    assert button_risk(label) == what


def board(agent, targets):
    """Put buttons where the model's screenshot shows them (screen points are scaled from it)."""
    def at(x, y):
        for (tx, ty), target in targets.items():
            if abs(tx - x) < 25 and abs(ty - y) < 25:
                return target
        return None

    agent.hands.target_at = at


def test_a_click_on_a_button_is_a_press_and_the_pointer_stays(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("Opening it.", [act("click", 100, 100)]),
                                                         step("Done.", status="done")], control="live")
    board(agent, {(100, 100): el("AXButton", "Open")})
    assert agent.run("open it") == "done"
    assert agent.hands.calls == [("press", "Open")] and agent.hands.position() == (10, 10)  # where it started
    assert "✓ Clicked “Open”" in logged  # a plain checklist line, not "click at 100,100 on …"
    assert 'the "Open" button (pressed it through Accessibility)' in brain.calls[1]["prompt"]
    assert [p[2] for p in agent.overlay.points] == ["flash"]  # a ring shows where, since the pointer didn't move


def test_a_text_field_is_focused_and_typing_follows(tmp_path):
    agent, *_ = make(tmp_path, [step("", [act("click", 50, 50), act("type", text="Groceries")]),
                                step("", status="done")], control="live")
    board(agent, {(50, 50): el("AXTextField", "Title", actions=())})
    agent.run("name it")
    assert agent.hands.calls == [("focus", "Title"), ("type", "Groceries")]


def test_with_pointer_move_every_click_is_real(tmp_path):
    agent, *_ = make(tmp_path, [step("", [act("click", 100, 100)]), step("", status="done")], control="live")
    board(agent, {(100, 100): el("AXButton", "Open")})
    agent.hands.keep_pointer = False
    agent.run("open it")
    assert [c[0] for c in agent.hands.calls] == ["click"]


def test_send_asks_first_when_the_model_forgot(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 9, 9), act("keys", text="cmd+w")])],
                                               control="live", answers=[False])
    board(agent, {(9, 9): el("AXButton", "Send")})
    assert agent.run("send it") == "declined"
    assert asked == ['Clicking "Send" will send or post it. Go ahead? That can\'t be taken back.']
    assert agent.hands.calls == []  # not the click, and not the rest of the step


def test_an_approved_step_doesnt_ask_twice(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 9, 9)], "ask", "Send it to Mom?"),
                                          step("", status="done")], control="live", answers=[True])
    board(agent, {(9, 9): el("AXButton", "Send")})
    agent.run("send it")
    # the brain's own question says it can't be taken back, so only the Yes button answers it (#1)
    assert asked == ["Send it to Mom? That can't be taken back."] and agent.hands.calls == [("press", "Send")]


def test_full_access_asks_before_sending_paying_and_deleting_for_good(tmp_path):
    # #1: sending can't be taken back, so Full access asks even when he has read nothing someone else wrote
    agent, brain, said, logged, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)]), step("", status="done")],
                                                answers=[True])
    agent.hands.front = "Notes"
    board(agent, {(1, 1): el("AXButton", "Send")})
    agent.run("send it")
    assert asked == ['Clicking "Send" will send or post it. Go ahead? That can\'t be taken back.']
    assert agent.hands.calls == [("press", "Send")]
    assert any("Full access still asks before this" in line for line in logged)
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)]), step("", status="done")])
    board(agent, {(1, 1): el("AXButton", "Move to Trash")})
    agent.run("trash it")
    assert asked == [] and agent.hands.calls == [("press", "Move to Trash")]  # the Trash gives it back
    for label, question in [("Place order", 'Click "Place order"? It spends money.'),
                            ("Empty Trash", 'Clicking "Empty Trash" will delete it for good. Go ahead? '
                                            "That can't be taken back.")]:
        agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
        board(agent, {(1, 1): el("AXButton", label)})
        assert agent.run("do it") == "declined"
        assert asked == [question] and agent.hands.calls == []


def test_the_question_is_in_her_language(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)])], control="live", answers=[False])
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    board(agent, {(1, 1): el("AXButton", "Send")})
    agent.run("Mom ko email bhej do")
    assert asked == ['"Send" pe click karun? (yeh send ya post ho jayega) Yeh wapas nahi ho sakta.']  # no English


def test_a_real_click_doesnt_flash(tmp_path):
    agent, *_ = make(tmp_path, [step("", [act("click", 100, 100)]), step("", status="done")], control="live")
    agent.run("click there")
    assert agent.overlay.points == [] and [c[0] for c in agent.hands.calls] == ["click"]


def test_front_pid_reads_lsappinfo(monkeypatch):
    from skipper.screen import macos

    out = {("lsappinfo", "front"): "ASN:0x0-0x55d55d:\n",
           ("lsappinfo", "info", "-only", "pid", "ASN:0x0-0x55d55d:"):
               "[ NULL ]  [ NULL ]\n    bundleID=[ NULL ]\n    pid = 43875 !cgsConnection !signalled\n"}
    monkeypatch.setattr(macos, "IS_MAC", True)
    monkeypatch.setattr(macos, "_out", lambda args: out.get(tuple(args), ""))
    assert macos.front_pid() == 43875
    monkeypatch.setattr(macos, "_out", lambda args: "")
    assert macos.front_pid() == 0
