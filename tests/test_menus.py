"""Any app's commands, by name, through its menus: surer than hunting for an icon."""

from test_agent import act, make, step

from skipper.screen.agent import parse_step
from skipper.screen.ax import pick_title, split_menu_path
from skipper.screen.capture import FakeScreen

NOTES = {"File": ["New Note", "Export as PDF…", "Share ›"], "Edit": ["Undo", "Copy", "Paste", "Delete"],
         "Format": ["Font ›", "Checklist"], "Notes": ["Settings…", "Quit Notes"]}


def menu_agent(tmp_path, steps, control="live", **kw):
    agent, brain, said, logged, asked, commands = make(tmp_path, steps, control=control, **kw)
    agent.hands.front, agent.hands.menu_bar = "Notes", dict(NOTES)
    return agent, brain, said, logged, asked


def test_he_chooses_a_menu_item_and_sees_the_menus(tmp_path):
    agent, brain, said, logged, asked = menu_agent(tmp_path, [step("", [act("menu", text="File > Export as PDF")]),
                                                              step("Exported.", status="done")])
    assert agent.run("export this note as a PDF") == "done"
    assert agent.hands.calls == [("menu", "File > Export as PDF")] and "✓ Chose File › Export as PDF" in logged
    first = brain.calls[0]["prompt"]
    assert "Menus of Notes (for the menu action): File: New Note, Export as PDF…, Share ›; Edit:" in first
    assert "chose it through Accessibility" in brain.calls[1]["prompt"]


def test_a_missing_item_says_what_is_there(tmp_path):
    agent, brain, *_ = menu_agent(tmp_path, [step("", [act("menu", text="Fiel > Export")]), step("", status="done")])
    agent.run("export it")
    assert 'there is no "Fiel" in the menu bar' in brain.calls[1]["prompt"] and agent.hands.calls == []


def test_menu_items_get_the_same_checks_as_buttons(tmp_path):
    agent, brain, said, logged, asked = menu_agent(
        tmp_path, [step("", [act("menu", text="Edit > Delete")]), step("", status="done")], answers=[False])
    agent.run("delete this note")
    assert asked and "Delete" in asked[0] and agent.hands.calls == []  # ask first: you said no

    agent, brain, said, logged, asked = menu_agent(
        tmp_path, [step("", [act("menu", text="Notes > Quit Notes")]), step("", status="done")], answers=[False])
    agent.run("quit notes")
    assert asked and agent.hands.calls == []

    agent, brain, said, logged, asked = menu_agent(
        tmp_path, [step("", [act("menu", text="Trade > Sell")]), step("", status="done")], control="full")
    agent.hands.menu_bar = {"Trade": ["Buy", "Sell"]}
    assert agent.run("sell my shares") == "ready for you" and agent.hands.calls == []


def test_never_in_his_own_terminal(tmp_path):
    agent, brain, *_ = menu_agent(tmp_path, [step("", [act("menu", text="Edit > Paste")]), step("", status="done")])
    agent.hands.front = agent.hands.host = "Terminal"
    agent.hands.menu_bar = {"Edit": ["Paste"]}
    agent.run("paste it")
    assert agent.hands.calls == [] and "where I'm running" in brain.calls[1]["prompt"]


def test_menus_that_name_what_you_visited_stay_on_your_mac(tmp_path):
    agent, brain, *_ = menu_agent(tmp_path, [step("", status="done")])
    agent.hands.front = "Safari"
    agent.hands.menu_bar = {"File": ["New Tab"], "History": ["Show All History", "My bank · statements"],
                            "Bookmarks": ["Payroll portal"], "Window": ["Minimize", "Tax return 2026.pdf"]}
    agent.run("open a new tab")
    prompt = brain.calls[0]["prompt"]
    assert "File: New Tab; History: (not listed); Bookmarks: (not listed); Window: (not listed)" in prompt
    assert "bank" not in prompt and "Tax return" not in prompt


def test_the_menus_are_read_once_per_app(tmp_path):
    agent, brain, *_ = menu_agent(tmp_path, [step("", [act("wait", amount=0.1)]), step("", [act("wait", amount=0.1)]),
                                            step("", status="done")])
    reads = []
    real = agent.hands.menus
    agent.hands.menus = lambda: (reads.append(1), real())[1]
    agent.run("look around")
    assert len(reads) == 1 and all("Menus of Notes" in c["prompt"] for c in brain.calls)


def test_paths_and_titles():
    assert split_menu_path("Format › Font → Bold") == ["Format", "Font", "Bold"]
    assert pick_title(["New Note", "Export as PDF…"], "export as pdf") == 1
    assert pick_title(["Save", "Save As…"], "save") == 0 and pick_title(["Save as…", "Save all"], "Sav") is None
    shot = FakeScreen(1440, 900).grab()
    bad = parse_step(step("", [act("menu", text="Export")]), shot)  # a path needs its menu too
    assert bad.actions == [] and "menu needs a path" in bad.problems[0]
    assert parse_step(step("", [act("menu", text="File›Export as PDF…")]), shot).actions[0].text == \
        "File > Export as PDF…"


class FakeAX:
    """The parts of ApplicationServices the menu code uses, over a tree shaped like macOS's own:
    menu bar > bar item > AXMenu > menu item (> AXMenu > item for a submenu)."""

    def __init__(self, bar):
        self.pressed, self.attrs = [], {}
        self.app = self._node({"AXMenuBar": self._bar(bar)})

    def _node(self, attrs):
        ref = object()
        self.attrs[id(ref)] = (ref, attrs)
        return ref

    def _menu(self, items):
        kids = []
        for title, spec in items.items():
            attrs = {"AXTitle": title, "AXEnabled": spec is not False}
            if isinstance(spec, dict):
                attrs["AXChildren"] = [self._node({"AXChildren": self._menu(spec)})]
            kids.append(self._node(attrs))
        return kids

    def _bar(self, bar):
        tops = [self._node({"AXTitle": "Apple", "AXChildren": []})]
        tops += [self._node({"AXTitle": t, "AXChildren": [self._node({"AXChildren": self._menu(items)})]})
                 for t, items in bar.items()]
        return self._node({"AXChildren": tops})

    def AXUIElementCreateApplication(self, pid):  # noqa: N802 - the macOS names
        return self.app

    def AXUIElementSetMessagingTimeout(self, *_):  # noqa: N802
        return 0

    def AXUIElementCopyAttributeValue(self, ref, name, _):  # noqa: N802
        attrs = self.attrs[id(ref)][1]
        return (0, attrs[name]) if name in attrs else (-25205, None)

    def AXUIElementSetAttributeValue(self, *_):  # noqa: N802
        return 0

    def AXUIElementPerformAction(self, ref, action):  # noqa: N802
        self.pressed.append(self.attrs[id(ref)][1]["AXTitle"])
        return 0


def mac_ax(bar):
    from skipper.screen.ax import MacAX

    ax = MacAX.__new__(MacAX)
    ax.A = FakeAX(bar)
    return ax


def test_the_accessibility_walk_lists_and_presses_menus():
    ax = mac_ax({"File": {"New Note": True, "Export as PDF…": True, "Print…": False},
                 "Format": {"Font": {"Bold": True, "Italic": True}, "Checklist": True}})
    assert ax.menus(1) == [("File", ["New Note", "Export as PDF…"]), ("Format", ["Font ›", "Checklist"])]
    assert ax.press_menu(1, ["File", "export as pdf"]) == "pressed"
    assert ax.press_menu(1, ["Format", "Font", "Bold"]) == "pressed" and ax.A.pressed == ["Export as PDF…", "Bold"]
    assert ax.press_menu(1, ["File", "Print"]) == '"Print" is greyed out right now'
    assert ax.press_menu(1, ["Edit", "Paste"]).startswith('there is no "Edit" in the menu bar (it has: Apple, File')
    assert ax.press_menu(1, ["Format", "Font", "Underline"]).startswith('there is no "Underline" in Format > Font')
