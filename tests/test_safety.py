"""The safety fixes from the 23 Dec review (docs/DEVELOPMENT_PLAN.md, Wave 1, F2 to F4b), enforced in code in
every mode, Full access included:

F4a  never type secrets: no PAN, Aadhaar or bank account details, nothing into password, OTP, PIN or CVV fields
F4b  Submit and Apply are his to fill in and yours to press; Send, Post and Share ask, Full access too
     (Return in a chat app is a Send); since #1 always, not only once he has read something (test_ask_first.py)
F3   money words that fit India, on buttons, links and menu items, not on a mail's subject
F2   money questions at the paying click, naming the button and the amount; a yes covers what it names
"""

import pytest
from test_agent import act, make, step
from test_ax import FakeAX, board, el
from test_full_access import full

from skipper.languages import phrase
from skipper.screen.agent import build_system
from skipper.screen.ax import Element, find_target
from skipper.screen.safety import (
    button_risk,
    chat_app,
    field_risk,
    money_label,
    money_risk,
    reads_others,
    said_secret,
    submit_stop,
    text_risk,
)

# ---- F4a: never type secrets ------------------------------------------------------------------


@pytest.mark.parametrize("text,why", [
    ("ABCDE1234F", "PAN"), ("my pan is abcde1234f", "PAN"),
    ("498273156044", "Aadhaar"),  # twelve digits that pass Aadhaar's checksum
    ("SBIN0001234, account 12345678901", "bank account details"),
    ("4111 1111 1111 1111", "card number"), ("1234 5678 9012", "ID number"),
])
def test_ids_and_bank_details_are_never_typed(text, why):
    assert why in (text_risk(text) or "")


@pytest.mark.parametrize("text", [
    "123456789012",  # can't be an Aadhaar: they never start with 0 or 1
    "919876543210",  # a phone number with 91 in front: fails Aadhaar's checksum
    "IFSC SBIN0001234", "Order #482913", "Asha Patil", "asha.patil@example.com", "Pincode 411001",
])
def test_ordinary_text_is_typed(text):
    assert text_risk(text) is None


@pytest.mark.parametrize("label", [
    "Password", "Enter password", "One-time password", "Enter OTP", "Verification code", "CVV", "UPI PIN",
    "Enter MPIN", "Enter 4-digit PIN", "पासवर्ड", "ओटीपी डालें", "यूपीआई पिन",
])
def test_secret_fields(label):
    assert field_risk(label)


@pytest.mark.parametrize("label", ["PIN code", "Pincode", "Pin code", "पिन कोड", "Coupon code", "Promo code",
                                   "Name", "Email", "Search"])
def test_fields_that_arent_secret(label):
    assert field_risk(label) is None


def test_a_password_field_is_refused_whatever_its_label():
    assert field_risk("", secure=True) == "it's a password field"


def password_field(title="Password"):
    return Element("AXTextField", title, subrole="AXSecureTextField", pid=42)


@pytest.mark.parametrize("control", ["live", "full"])
def test_she_never_types_into_a_password_field(tmp_path, control):
    agent, brain, said, *_ = make(tmp_path, [step("Typing your password.", [act("type", text="Sunflower#42")]),
                                             step("Okay.", status="stop")], control=control)
    agent.hands.focused = password_field()
    agent.run("log in, my password is Sunflower#42")
    assert agent.hands.calls == [] and any("password field" in s for s in said)
    assert "refused to type (it's a password field)" in brain.calls[1]["prompt"]


def test_she_never_types_into_an_otp_field_she_clicked(tmp_path):
    agent, brain, said, *_ = full(tmp_path, [step("", [act("click", 50, 50), act("type", text="482913")]),
                                             step("Okay.", status="stop")])
    board(agent, {(50, 50): el("AXTextField", "Enter OTP", actions=())})
    agent.run("enter the code 482913")
    assert agent.hands.calls == [("focus", "Enter OTP")]  # the click, not the typing
    assert any("one-time code" in s for s in said)


def test_a_pincode_field_is_just_an_address(tmp_path):
    agent, *_ = full(tmp_path, [step("", [act("click", 50, 50), act("type", text="411001")]),
                                step("", status="done")])
    board(agent, {(50, 50): el("AXTextField", "PIN code", actions=())})
    agent.run("fill in my pincode")
    assert agent.hands.calls == [("focus", "PIN code"), ("type", "411001")]


def test_saying_she_types_the_otp_is_enough(tmp_path):
    agent, brain, said, *_ = full(tmp_path, [step("Typing the OTP.", [act("type", text="482913")]),
                                             step("Okay.", status="stop")])
    agent.run("the OTP is 482913, put it in")
    assert agent.hands.calls == [] and any("one-time code" in s for s in said)
    assert said_secret("Typing your name") is None


def test_a_sentence_isnt_a_code(tmp_path):
    agent, *_ = full(tmp_path, [step("Writing that the OTP never came.",
                                     [act("type", text="The OTP never came, please resend it")]),
                                step("", status="done")])
    agent.hands.front = "Notes"
    agent.run("write in my note that the OTP never came")
    assert agent.hands.calls == [("type", "The OTP never came, please resend it")]


# ---- F4b: Submit and Apply are yours; sending asks ---------------------------------------------


@pytest.mark.parametrize("label", ["Submit", "Submit application", "Easy Apply", "Apply now", "Send application",
                                   "सबमिट", "आवेदन करें", "अर्ज करा"])
def test_submit_and_apply_stop(label):
    assert submit_stop(label)


@pytest.mark.parametrize("label", ["Submitted", "Apply filters", "Apply coupon", "Send", "Save draft", ""])
def test_not_a_submit(label):
    assert not submit_stop(label)


def test_a_mail_about_submitting_isnt_a_submit_button():
    text, row, table = (el("AXStaticText", "Submit your timesheet", actions=()), el("AXRow", actions=()),
                        el("AXTable", actions=()))
    target = find_target(FakeAX({(5, 5): text}, {id(text): row, id(row): table}), 5, 5, own_pid=1)
    assert target.in_list and not submit_stop(target.title, target.role, target.in_list)


@pytest.mark.parametrize("control", ["live", "full"])
def test_she_fills_a_form_in_and_hands_it_to_you(tmp_path, control):
    agent, brain, said, logged, asked, _ = make(tmp_path, [
        step("Sending your application.", [act("click", 9, 9)], "ask", 'Click "Submit application"?'),
    ], control=control, answers=[True])
    board(agent, {(9, 9): el("AXButton", "Submit application")})
    assert agent.run("apply for the job") == "ready for you"
    assert agent.hands.calls == []  # not even after a yes
    assert said[-1] == phrase("ready_to_submit", "en", what="Submit application")


@pytest.mark.parametrize("focused,actions,pressed", [
    (el("AXTextField", "Phone"), [act("keys", text="return")], False),
    (el("AXTextField", "City"), [act("type", text="Pune\n")], False),
    (None, [act("keys", text="enter")], False),
    (el("AXButton", "Submit application"), [act("keys", text="space")], False),
    (el("AXButton", "Submit application"), [act("type", text="/cv.pdf"), act("keys", text="return")], False),
    (el("AXTextArea", "Why us?"), [act("keys", text="return")], True),
    (el("AXComboBox", "Country"), [act("keys", text="return")], True),
    (el("AXTextField", ""), [act("type", text="/cv.pdf"), act("keys", text="return")], True),
])
def test_no_key_submits_a_job_application(tmp_path, focused, actions, pressed):
    agent, *_ = make(tmp_path, [step("Next.", actions), step("", status="done")], control="full", answers=[True] * 3)
    agent.hands.front, agent.hands.focused = "Safari", focused
    agent.run("fill in this job application")
    keys = [c for c in agent.hands.calls if c[0] == "keys" or "\n" in str(c[1])]
    assert bool(keys) is pressed, agent.hands.calls


def test_a_button_that_only_says_apply_asks_with_full_access_too(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 9, 9)])], answers=[False])
    agent.hands.front = "Notes"
    board(agent, {(9, 9): el("AXButton", "Apply")})
    assert agent.run("apply") == "declined"
    assert asked == ['Clicking "Apply" will submit it. Go ahead? That can\'t be taken back.']
    assert button_risk("Apply filters") is None


@pytest.mark.parametrize("app,reads", [("Safari", True), ("Google Chrome", True), ("Mail", True),
                                       ("Messages", True), ("WhatsApp", True), ("Preview", True), ("", True),
                                       ("Notes", False), ("Finder", False), ("TextEdit", False)])
def test_apps_that_show_other_peoples_words(app, reads):
    assert reads_others(app) is reads


def test_after_a_web_page_the_question_says_where_he_read_it(tmp_path):
    agent, brain, said, logged, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    agent.hands.front = "Safari"
    board(agent, {(1, 1): el("AXButton", "Send")})
    assert agent.run("send it") == "declined"
    assert asked == ['Clicking "Send" will send or post it. Go ahead? That can\'t be taken back. '
                     "During this task I've read words you didn't write, in Safari."]
    assert any("Full access still asks" in line for line in logged)


def test_opening_a_web_page_counts_as_reading_it(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("open_url", text="https://example.com")]),
                                          step("", [act("click", 1, 1)])], answers=[False])
    agent.hands.front = "Notes"  # he opened the page; the front app reading doesn't catch up in a test
    board(agent, {(1, 1): el("AXButton", "Share")})
    assert agent.run("share it") == "declined" and len(asked) == 1


def test_return_in_a_chat_app_is_a_send(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("type", text="Running late\n")])], control="live",
                               answers=[False])
    agent.hands.front = "WhatsApp"
    assert agent.run("tell Mom I'm late") == "declined"
    assert asked == ["Pressing return will send the message. Go ahead? That can't be taken back. "
                     "It sends: \u201cRunning late\u201d. During this task I've read words you didn't write, "
                     "in WhatsApp."]
    assert agent.hands.calls == []
    agent, *_, asked, _ = full(tmp_path, [step("", [act("keys", text="return")])], answers=[False])
    agent.hands.front = "Messages"
    assert agent.run("send it") == "declined" and len(asked) == 1
    assert chat_app("Slack") and not chat_app("Notes")


def test_return_in_notes_is_just_a_new_line(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("type", text="Milk\nEggs\n")]), step("", status="done")],
                               control="live")
    agent.hands.front = "Notes"
    agent.run("write a shopping list")
    assert asked == [] and agent.hands.calls == [("type", "Milk\nEggs\n")]


def test_the_brain_is_told_too(tmp_path):
    from skipper.config import Config

    for mode in ("live", "full"):
        system = build_system(Config(home=tmp_path, control=mode), mode)
        assert "Never click Submit or Apply" in system and "name the button you will click" in system
        assert "PAN, Aadhaar" in system
    full_rules = build_system(Config(home=tmp_path, control="full"), "full")
    assert "before sending, posting or sharing" in full_rules and "accepting terms" in full_rules
    assert "security or account setting" in full_rules


# ---- F3: money words that fit India ---------------------------------------------------------------


@pytest.mark.parametrize("label", [
    "Pay ₹499", "Pay now", "Place order", "Buy now", "Proceed to pay", "Recharge", "Renew", "Upgrade",
    "Start free trial", "Authorize", "Book now", "Book", "Add money", "Subscribe",
    "रिचार्ज करें", "बुक करें", "सदस्यता लें", "दान करें", "ख़रीदें", "पैसे भरा", "बुक करा",
])
def test_buttons_that_spend_money(label):
    assert money_label(label, "AXButton")


@pytest.mark.parametrize("label,role", [
    ("Payment", "AXButton"), ("Payments", "AXLink"), ("Add to cart", "AXButton"), ("Wallet", "AXButton"),
    ("Subscribe to our newsletter", "AXButton"), ("Rahul Verma — Payment received", "AXStaticText"),
    ("Recharge now and get 10% cashback on your next bill", "AXStaticText"), ("Renew", "AXRow"),
    ("Upgrade", "AXCell"), ("Pay", "AXTextField"),
])
def test_what_doesnt_spend_money(label, role):
    assert not money_label(label, role)


@pytest.mark.parametrize("text", ["Payment received from Rahul", "Opening the Payment mail", "Your UPI ID is set",
                                  "Opening Paytm wallet", "Subscribe to our newsletter", "Upgrading Homebrew",
                                  "टेबल बुक करते", "Booking a table for two", "Renewing my passport in Notes"])
def test_nouns_in_what_she_says_dont_ask(text):
    assert not money_risk(text)


@pytest.mark.parametrize("text", ["Recharging your Jio number", "रिचार्ज कर रही हूँ", "Booking your train tickets",
                                  "Payment kar rahi hoon", "Adding money to the wallet", "बिल का भुगतान करती हूँ",
                                  "Payment kar raha hoon", "बिल का भुगतान करता हूँ"])
def test_actions_in_what_she_says_do(text):
    assert money_risk(text)


def test_opening_a_mail_about_a_payment_doesnt_ask(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("Opening Rahul's mail.", [act("click", 5, 5)]),
                                          step("", status="done")])
    text, row = el("AXStaticText", "Rahul Verma — Payment", actions=()), el("AXRow", actions=())
    ax = FakeAX({(5, 5): text}, {id(text): row})
    agent.hands.target_at = lambda x, y: find_target(ax, 5, 5, own_pid=1)
    agent.run("open Rahul's mail")
    assert asked == []


# ---- F2: money questions at the paying click --------------------------------------------------------


def test_the_question_names_the_button_and_the_amount(tmp_path):
    agent, brain, said, logged, asked, _ = full(tmp_path, [step("Paying ₹499 for your order.", [act("click", 9, 9)]),
                                                           step("", status="done")], answers=[False])
    board(agent, {(9, 9): el("AXButton", "Place order")})
    assert agent.run("order it") == "declined"
    assert asked == ['Click "Place order" (₹499)? It spends money.']  # one question, at the click
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 9, 9)])], answers=[False])
    board(agent, {(9, 9): el("AXButton", "Pay ₹499")})
    agent.run("pay")
    assert asked == ['Click "Pay ₹499"? It spends money.']  # the amount is on the button already


def test_the_question_is_in_her_language(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 9, 9)])], answers=[False])
    board(agent, {(9, 9): el("AXButton", "रिचार्ज करें")})
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    agent.run("मेरा फ़ोन रिचार्ज करो")
    assert asked == ['"रिचार्ज करें" पर क्लिक करूँ? इसमें पैसे ख़र्च होंगे।']


def test_a_yes_covers_the_buttons_it_names_and_nothing_else(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [
        step("", [act("type", text="12 MG Road"), act("click", 9, 9)], "ask", "Fill in the address?"),
        step("", status="done"),
    ], control="live", answers=[True])
    board(agent, {(9, 9): el("AXButton", "Place order")})
    agent.run("fill in my address")
    assert asked == ['Fill in the address? (This clicks "Place order", which spends money.)']
    assert agent.hands.calls == [("type", "12 MG Road"), ("press", "Place order")]


def test_a_yes_that_names_the_button_covers_it(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 9, 9)], "ask", "Pay ₹499 to Swiggy?"),
                                          step("", status="done")], answers=[True])
    board(agent, {(9, 9): el("AXButton", "Pay ₹499")})
    agent.run("pay for my order")
    assert asked == ["Pay ₹499 to Swiggy?"] and agent.hands.calls == [("press", "Pay ₹499")]


def test_every_click_is_checked_even_after_a_yes(tmp_path):
    """The screen changed after you said yes: the button under the click isn't the one the question named."""
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 9, 9)], "ask", 'Click "Next"?')],
                               control="live", answers=[True, False])
    seen = iter([el("AXButton", "Next"), el("AXButton", "Pay ₹499")])
    agent.hands.target_at = lambda x, y: next(seen)
    assert agent.run("go on") == "declined"
    assert asked == ['Click "Next"?', 'Click "Pay ₹499"? It spends money.'] and agent.hands.calls == []


@pytest.mark.parametrize("lang", ["en", "hi", "mr", "hinglish"])
def test_a_spoken_yes_never_pays(lang):
    """The app and the terminal refuse a spoken yes when money_risk(question) is true: every money question is."""
    for key in ("pay_click", "money"):
        assert money_risk(phrase(key, lang, what="Book", amount="", does=""))
    assert money_risk("Fill in the address? " + phrase("clicks_money", lang, what="Book"))
