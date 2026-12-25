"""Wave 1b, on screen: a ring on the control before each click (Q14), "You have control" and a Stop that says
what's done (Q12), drawings that stay until "clear my screen" (Q15), and marks that read on any background (Q16)."""

from skipper.actions import Actions
from skipper.instant import basics
from skipper.memory import Memory
from skipper.screen.ax import Element
from skipper.screen.overlay import NoOverlay, Overlay, render_shapes
from test_agent import act, make, step


class ShowRecorder:
    """An overlay that remembers what it showed."""

    def __init__(self):
        self.points, self.rings, self.chips, self.drawn = [], [], [], []

    def point(self, x, y, label=""):
        self.points.append((x, y, label))

    def flash(self, x, y):
        pass

    def ring(self, x, y, label, seconds=1.2):
        self.rings.append((round(x), round(y), label))

    def chip(self, x, y, text, seconds=4.0):
        self.chips.append(text)

    def draw(self, shapes):
        self.drawn.append(shapes)

    def clear(self):
        pass


def agent_with(tmp_path, steps, control="live", **kw):
    agent, brain, said, logged, asked, commands = make(tmp_path, steps, control=control, **kw)
    agent.overlay = ShowRecorder()
    agent.ring_s = 0.01
    return agent, said, logged


# ---- the ring before the click (Q14) ---------------------------------------------------------------------------


def test_a_ring_on_the_real_control_before_the_click(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("", [act("click", 600, 400)]), step("Done.", [], "done")])
    sx, sy = 600 * 1440 / 1229, 400 * 900 / 768
    agent.hands.targets[(round(sx), round(sy))] = Element("AXButton", "Save", frame=(690.0, 460.0, 80.0, 30.0))
    assert agent.run("save it") == "done"
    assert agent.overlay.rings == [(730, 475, "Click \u201cSave\u201d")]  # the button's real centre, not the guess
    assert agent.hands.calls[0][0] == "click"


def test_the_ring_speaks_your_language_and_can_be_turned_off(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("", [act("right_click", 100, 100)]), step("", [], "done")])
    agent.cfg.reply_language = "hi"
    agent.run("इस पर राइट क्लिक करो")
    assert agent.overlay.rings and agent.overlay.rings[0][2].endswith("पर राइट-क्लिक")
    off, _, _ = agent_with(tmp_path, [step("", [act("click", 100, 100)]), step("", [], "done")])
    off.cfg.ring = "off"
    off.run("click it")
    assert off.overlay.rings == [] and off.hands.calls[0][0] == "click"


def test_guide_rings_snap_to_the_control(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("It's this one.", [act("point", 600, 400, "Appearance")],
                                                     "done")], control="guide")
    sx, sy = 600 * 1440 / 1229, 400 * 900 / 768
    agent.hands.targets[(round(sx), round(sy))] = Element("AXButton", "Appearance", frame=(680.0, 450.0, 100.0, 40.0))
    agent.run("where is appearance")
    assert agent.overlay.points == [(730.0, 470.0, "Appearance")]


# ---- "You have control", and Stop (Q12) -----------------------------------------------------------------------


def test_you_have_control_when_he_lets_go(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("", [act("click", 100, 100)]), step("Done.", [], "done")])
    agent.run("click it")
    assert agent.overlay.chips == ["You have control"]


def test_no_chip_when_he_did_nothing(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("Nothing to do.", [], "done")])
    agent.run("look")
    assert agent.overlay.chips == []
    guide, _, _ = agent_with(tmp_path, [step("Here.", [act("point", 10, 10, "x")], "done")], control="guide")
    guide.run("where")
    assert guide.overlay.chips == []


# ---- drawings that stay (Q15) ---------------------------------------------------------------------------------


def test_he_draws_marks_that_stay(tmp_path):
    agent, said, logged = agent_with(tmp_path, [step("Watch this price.", [
        act("draw", 600, 300, amount=40), act("draw", 100, 100, to_x=590, to_y=290),
        act("draw", 700, 300, "Support at 2,850")], "done")], control="guide")
    assert agent.run("circle the price for me") == "done"
    shapes = agent.overlay.drawn[0]
    assert [s["kind"] for s in shapes] == ["circle", "arrow", "note"]
    assert shapes[0]["r"] == round(40 * 1440 / 1229) and shapes[2]["text"] == "Support at 2,850"
    assert any("they stay until you say" in line for line in logged)


def test_a_drawing_changes_nothing_so_it_never_needs_a_yes(tmp_path):
    from skipper.screen.agent import Step, ScreenAction, ScreenAgent

    assert not ScreenAgent._acts(Step("", [ScreenAction("draw", 1, 1)], "continue"))
    agent, said, logged = agent_with(tmp_path, [step("", [act("draw", 600, 300, "Here")]), step("", [], "done")],
                                     control="live")
    agent.run("mark it")
    assert agent.overlay.drawn and agent.hands.calls == []


def test_clear_my_screen():
    for said in ("clear my screen", "clear the drawings", "take the circles off", "screen saaf karo",
                 "स्क्रीन साफ़ करो", "स्क्रीन साफ कर"):
        found = basics(said)
        assert found is not None and found.actions == ["clear"], said
    assert basics("clear my browser history") is None


def test_clearing_takes_his_drawings_away(tmp_path):
    actions = Actions(Memory(tmp_path), say=print, log=lambda _l: None)
    actions.clear_drawings = lambda last=False: 1 if last else 3
    assert actions.run("clear") == "Cleared 3 drawing(s) off your screen."
    assert actions.run("clear last") == "Cleared 1 drawing(s) off your screen."
    actions.clear_drawings = lambda last=False: 0
    assert actions.run("clear") == "There's nothing of mine on your screen."


def test_the_overlay_keeps_drawings_when_a_task_ends(monkeypatch):
    started = []

    class Proc:
        def __init__(self, argv, **kw):
            self.argv, self.alive = argv, True
            started.append(self)

        def poll(self):
            return None if self.alive else 0

        def terminate(self):
            self.alive = False

    monkeypatch.setattr("skipper.screen.overlay.subprocess.Popen", Proc)
    o = Overlay()
    o.point(1, 1, "x")
    o.draw([{"kind": "circle", "x": 5, "y": 5}])
    o.clear()  # the task ended: its ring goes, the drawing stays
    assert [p.alive for p in started] == [False, True] and started[1].argv[3] == "--shapes"
    assert o.clear_drawings() == 1 and not started[1].alive
    assert NoOverlay().clear_drawings() == 0


# ---- readable on any background (Q16) -------------------------------------------------------------------------


def test_marks_have_a_dark_backing_under_the_blue():
    img, left, top, w, h = render_shapes([{"kind": "circle", "x": 200, "y": 200, "r": 40}], scale=1)
    colours = {img.getpixel((x, 16 + 40)) for x in range(10, 40)}
    assert any(c[:3] == (88, 150, 255) for c in colours) and any(c[0] < 30 and c[3] > 150 for c in colours)
    bold, *_ = render_shapes([{"kind": "circle", "x": 200, "y": 200, "r": 40}], scale=1, contrast=True)
    count = lambda im: sum(1 for a in im.getchannel("A").tobytes() if a)  # noqa: E731
    assert count(bold) > count(img)  # Increase Contrast: bolder lines


# ---- the pill, the menu bar and sounds (Q13, Q18) -------------------------------------------------------------


def test_the_menu_bar_mark():
    from skipper.app.status import MARKS, mark

    assert [mark(s, False) for s in ("idle", "thinking", "acting", "asking money", "paused")] == \
        ["", "working", "working", "needs you", "needs you"]
    assert mark("idle", True) == "done" and MARKS["done"] == "\u2713"


def test_the_pill_line_and_its_buttons():
    from skipper.app.status import pill, pill_buttons

    assert pill("idle") == ""
    assert pill("acting", "  set an alert at 2,850   ") == "Working on it \u00b7 set an alert at 2,850"
    assert pill("acting", "x" * 80).endswith("\u2026") and len(pill("acting", "x" * 80)) < 60
    assert pill_buttons("paused") == ("Continue", "Stop", "Show me")
    for state in ("asking", "asking money", "asking click", "acting", "guiding", "paused"):
        assert not {"Yes", "Pay", "Approve", "Confirm"} & set(pill_buttons(state))  # answered in the panel


def test_when_the_pill_is_a_notification():
    from skipper.app.status import notify

    assert notify("acting", "asking click", panel_shown=False, sharing=False) == "needs you"
    assert notify("acting", "idle", panel_shown=False, sharing=False) == "done"
    assert notify("acting", "idle", panel_shown=True, sharing=False) == ""  # you're looking at the panel
    assert notify("acting", "asking", panel_shown=False, sharing=True) == ""  # quiet while you share your screen
    assert notify("idle", "idle", panel_shown=False, sharing=False) == ""


def test_screen_sharing_from_window_names():
    from skipper.app.status import sharing

    assert sharing(["Zoom Meeting", "Stop Share"]) and sharing(["meet.google.com is sharing your screen."])
    assert not sharing(["Notes", "Safari — INDmoney", ""])


def test_four_sounds_that_match_the_screen():
    from skipper.app.status import SOUNDS, sound

    assert sound("idle", "listening") == "listen" and sound("listening", "thinking") == "heard"
    assert sound("acting", "asking money") == "need" and sound("asking", "asking click") == ""
    assert sound("acting", "idle") == "done" and sound("thinking", "idle") == ""  # a chat reply needs no chime
    assert set(SOUNDS) == {"listen", "heard", "need", "done"}


def test_on_it_when_the_brain_is_slow(tmp_path, monkeypatch):
    import time as _time

    import skipper.assistant as assistant_module
    from test_journal import assistant

    a = assistant(tmp_path)
    monkeypatch.setattr(assistant_module, "ON_IT_S", 0.05)
    notes = []
    monkeypatch.setattr(a.out, "info", notes.append)

    def slow(system, messages):
        _time.sleep(0.2)
        yield "Hello."

    monkeypatch.setattr(a.provider, "stream", slow)
    a._handle_model("hi")
    assert notes == ["On it\u2026"]
    notes.clear()
    monkeypatch.setattr(a.provider, "stream", lambda s, m: iter(["Hi."]))
    a._handle_model("hi")
    assert notes == []


# ---- "this one" (Q17) -------------------------------------------------------------------------------------------


def test_words_that_may_mean_what_you_point_at():
    from skipper.selection import refers_to_pointer

    for said in ("click this", "what does that one do", "put it here", "ye kya hai", "is button ko dabao",
                 "इसे खोलो", "यह वाला बटन", "हे काय आहे", "इथे क्लिक कर"):
        assert refers_to_pointer(said), said
    for said in ("what is the time", "remind me this evening", "set an alert at 2850", "play some music",
                 "what's the weather this week"):
        assert not refers_to_pointer(said), said


def test_the_brain_hears_what_your_pointer_was_on(tmp_path, monkeypatch):
    from test_journal import assistant

    a = assistant(tmp_path)
    sent = []

    def stream(system, messages):
        sent.append(messages[-1]["content"])
        return iter(["Okay."])

    monkeypatch.setattr(a.provider, "stream", stream)
    a.pointed = ("Safari", 'the "Add alert" button')
    a._handle_model("what does this do?")
    assert 'their pointer was on the "Add alert" button in Safari' in sent[-1]
    a._handle_model("what does this do?")  # taken once, for the request it was taken for
    assert "pointer" not in sent[-1]
    a.pointed = ("Safari", 'the "Add alert" button')
    a._handle_model("what is the time")
    assert "pointer" not in sent[-1] and a.pointed is None
