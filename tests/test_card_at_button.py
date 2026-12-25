"""Q11: the question at the button. A ring on the real control and a card beside it that says what will happen,
with buttons named for the action; the panel asks too, and a click on the card answers there. Before your
phone number, email, address, UPI ID, an amount or bank details go into a web page, he asks first."""

import sys
import threading

import pytest
from test_agent import act, make, step
from test_ax import board, el
from test_typing import working

from skipper.screen.ax import Element
from skipper.screen.card import CARD_W, CardSpec, hit, parse, place, ring_rect

# ---- the card's layout -------------------------------------------------------------------------


def test_the_ring_fits_the_control_or_goes_round_the_point():
    assert ring_rect(CardSpec("Go?", frame=(100, 200, 80, 24))) == (95, 195, 90, 34)
    assert ring_rect(CardSpec("Go?", x=300, y=400)) == (278, 378, 44, 44)


def test_the_card_goes_beside_the_control_and_stays_on_the_display():
    area = (0, 0, 1440, 900)
    assert place((100, 200, 90, 34), CARD_W, 150, area) == (202, 142)  # to the right, centred on the ring
    x, y = place((1300, 200, 90, 34), CARD_W, 150, area)  # no room on the right: on the left
    assert x + CARD_W <= 1300 and y == 142
    x, y = place((600, 20, 90, 34), CARD_W, 150, (450, 0, 400, 900))  # no room either side: below
    assert y == 20 + 34 + 12 and 450 <= x <= 850 - CARD_W
    x, y = place((100, 5, 90, 34), CARD_W, 150, area)
    assert y >= 8  # never off the top


def test_which_button_a_click_is_on():
    rects = {"no": (150, 100, 80, 30), "yes": (240, 100, 76, 30)}
    assert hit(rects, 160, 110) == "no" and hit(rects, 300, 129) == "yes" and hit(rects, 20, 20) is None


def test_reading_the_spec():
    spec = parse('{"title": "Send it?", "lines": ["That can\'t be taken back.", ""], "yes": "Send", '
                 '"frame": [1, 2, 3, 4], "strong": true, "buttons": false, "area": [0, 0, 1440, 900]}')
    assert spec.title == "Send it?" and spec.lines == ["That can't be taken back."] and spec.yes == "Send"
    assert spec.frame == (1, 2, 3, 4) and spec.strong and not spec.buttons and spec.no == "No"
    assert parse("not json") is None and parse('{"lines": []}') is None


@pytest.mark.skipif(sys.platform != "darwin", reason="drawn by macOS")
def test_it_draws_in_any_script():
    from skipper.screen.card import card_png

    for spec in [CardSpec('Clicking "Send" will send or post it. Go ahead?', ["That can't be taken back."], "Send",
                          "Not now", strong=True),
                 CardSpec('"Send" पर क्लिक करूँ? (भेजा जाएगा)', ["यह वापस नहीं हो सकता।"], "Send", "अभी नहीं")]:
        png, w, h, rects = card_png(spec)
        assert png[:4] == b"\x89PNG" and w == CARD_W
        for bx, by, bw, bh in rects.values():
            assert 0 <= bx and bx + bw <= w and 0 <= by and by + bh <= h
        assert rects["no"][0] + rects["no"][2] < rects["yes"][0]  # No, then the action on the right


# ---- he shows it when he asks --------------------------------------------------------------------


class CardRecorder:
    """The overlay, for tests: keeps each card, and can click its Yes or No straight away."""

    def __init__(self, click=None):
        self.cards, self.closed, self.click = [], 0, click

    def point(self, x, y, label=""):
        pass

    def flash(self, x, y):
        pass

    def ask_card(self, spec, on_answer):
        self.cards.append(spec)
        if self.click is not None:
            on_answer(self.click)
        recorder = self

        class Shown:
            def close(self):
                recorder.closed += 1
        return Shown()


def with_cards(agent, click=None):
    agent.overlay = CardRecorder(click)
    return agent.overlay


def test_a_paying_button_gets_the_card_beside_it(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    cards = with_cards(agent)
    board(agent, {(1, 1): Element("AXButton", "Place order", pid=42, actions=("AXPress",), frame=(600, 400, 120, 32))})
    agent.run("buy the blue mug")
    card = cards.cards[0]
    assert card["title"] == 'Click "Place order"? It spends money.' and card["yes"] == "Place order"
    assert card["no"] == "Not now" and card["frame"] == [600, 400, 120, 32] and card["strong"]
    assert card["buttons"] is False  # nothing to answer it with here: the question is asked where you are
    assert cards.closed == 1 and asked == ['Click "Place order"? It spends money.']


def test_a_click_on_the_card_answers_the_question(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)]), step("", status="done")])
    with_cards(agent, click=True)
    answered, result = threading.Event(), []
    agent.answer_card = lambda yes: (result.append(yes), answered.set())  # the panel's answer()
    agent.confirm = lambda q: answered.wait(2) and result[0]  # the panel waits for it
    board(agent, {(1, 1): el("AXButton", "Send")})
    agent.hands.front = "Mail"
    agent.run("send the draft")
    assert agent.overlay.cards[0]["buttons"] is True and agent.overlay.cards[0]["yes"] == "Send"
    assert agent.overlay.cards[0]["lines"] == ["That can't be taken back.", "During this task I've read words you "
                                               "didn't write, in Mail."]
    assert agent.hands.calls == [("press", "Send")]


def test_the_brains_own_question_goes_by_the_button_it_clicks(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)], "ask", "Delete the old draft?"),
                                                           step("", status="done")], answers=[True])
    cards = with_cards(agent)
    board(agent, {(1, 1): el("AXButton", "Delete")})
    agent.run("tidy the drafts")
    assert cards.cards[0]["title"] == "Delete the old draft?"  # it names the button already
    assert cards.cards[0]["yes"] == "Delete" and not cards.cards[0]["strong"]


def test_a_setting_on_a_security_page(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)])], control="full",
                                                consent=False, answers=[False])
    cards = with_cards(agent)
    agent.hands.front, agent.hands.window = "System Settings", "Privacy & Security"
    board(agent, {(1, 1): el("AXCheckBox", "Terminal")})
    agent.run("let Terminal see the screen")
    assert cards.cards[0]["yes"] == "Change it" and cards.cards[0]["x"] is not None


def test_keys_have_no_control_on_screen_so_only_the_panel_asks(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("keys", text="cmd+q")])], answers=[False])
    cards = with_cards(agent)
    agent.run("quit it")
    assert len(asked) == 1 and cards.cards == []


def test_in_hindi(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    agent.cfg.reply_language = "same"
    cards = with_cards(agent)
    board(agent, {(1, 1): el("AXButton", "Delete")})
    agent.run("पुराना ड्राफ्ट हटा दो", language="hi")
    assert cards.cards[0]["no"] == "अभी नहीं" and cards.cards[0]["yes"] == "Delete"


def test_the_panel_hands_its_answer_to_the_card():
    import tempfile
    from pathlib import Path

    c, view, made, gate = working(Path(tempfile.mkdtemp()))
    c.assistant()
    assert made[0].answer == c.answer


# ---- personal and money details on a web page ------------------------------------------------------


def typing(tmp_path, texts, page="Sign up – Acme Rewards", front="Safari", label="Mobile number", answers=(True,),
           control="full"):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("type", text=t)]) for t in texts]
                                                + [step("", status="done")], control=control,
                                                consent=control != "full", answers=list(answers))
    agent.hands.front, agent.hands.window = front, page
    agent.hands.focused = Element("AXTextField", label, pid=42)
    return agent, asked


def test_he_asks_before_your_phone_number_goes_into_a_web_page(tmp_path):
    agent, asked = typing(tmp_path, ["98765 43210"])
    agent.run("sign me up for the rewards newsletter")
    assert asked == ["Type a phone number (\u201c98765 43210\u201d) into \u201cMobile number\u201d on \u201cSign up "
                     "\u2013 Acme Rewards\u201d? During this task I've read words you didn't write, in Safari."]
    assert [c[0] for c in agent.hands.calls] == ["type"]


def test_one_yes_covers_that_page_for_the_task(tmp_path):
    agent, asked = typing(tmp_path, ["98765 43210", "asha@example.com"])
    agent.run("fill in the form")
    assert len(asked) == 1 and len(agent.hands.calls) == 2


def test_no_means_it_isnt_typed(tmp_path):
    agent, asked = typing(tmp_path, ["asha@okicici"], label="UPI ID", answers=[False])
    assert agent.run("pay the deposit") == "declined"
    assert agent.hands.calls == [] and "a UPI ID" in asked[0]


@pytest.mark.parametrize("front,label,text", [("Notes", "Mobile number", "98765 43210"),
                                              ("Safari", "Search", "pav bhaji recipe"),
                                              ("Safari", "Full name", "Asha Rao")])
def test_other_typing_doesnt_ask(tmp_path, front, label, text):
    agent, asked = typing(tmp_path, [text], front=front, label=label)
    agent.run("type it")
    assert asked == [] and len(agent.hands.calls) == 1


def test_the_card_goes_by_the_field(tmp_path):
    agent, asked = typing(tmp_path, ["Flat 4, MG Road"], label="Address line 1", answers=[False])
    cards = with_cards(agent)
    agent.hands.focused = Element("AXTextField", "Address line 1", pid=42, frame=(400, 300, 260, 28))
    agent.run("fill in my address")
    assert cards.cards[0]["frame"] == [400, 300, 260, 28] and cards.cards[0]["yes"] == "Type it"


def test_details_in_marathi(tmp_path):
    agent, asked = typing(tmp_path, ["asha@example.com"], label="Email", answers=[False])
    agent.cfg.reply_language = "same"
    agent.run("माझा ईमेल भर", language="mr")
    assert asked[0].startswith("\u201cSign up \u2013 Acme Rewards\u201d वर \u201cEmail\u201d मध्ये ईमेल पत्ता")
