"""#2: what he never does, whatever you say: UPI payments and mandates, accounts and CAPTCHAs join passwords,
one-time codes, PINs, card and ID numbers, trades and Submit. He gets things ready and leaves the last step to
you; at a CAPTCHA, a password or a code on your phone he hands you the screen and carries on when you say."""

import pytest
from test_agent import act, make, step
from test_ax import board, el
from test_journal import assistant
from test_takeover import resume_when

from skipper import instant
from skipper.languages import PHRASES, phrase
from skipper.mcp import _RULES
from skipper.screen.ax import Element
from skipper.screen.safety import (
    CAPTCHA_FIELD,
    account_stop,
    captcha_label,
    field_risk,
    upi,
    upi_label,
)

# ---- UPI payments and mandates ------------------------------------------------------------


@pytest.mark.parametrize("label", ["Approve mandate", "Approve AutoPay", "Set up AutoPay", "Setup autopay",
                                   "Create e-mandate", "Authorise NACH", "Pay via UPI", "Pay with BHIM",
                                   "Swipe to pay", "Verify & pay", "Approve collect request", "मैंडेट मंज़ूर करें",
                                   "ऑटोपे सेट करें"])
def test_upi_approvals_anywhere(label):
    assert upi_label(label)


@pytest.mark.parametrize("label", ["Pay", "Pay ₹1,250", "Approve", "Accept", "Confirm", "Proceed", "भुगतान करें",
                                   "मंजूर करा"])
def test_on_a_upi_screen_pay_and_approve_are_yours_too(label):
    assert upi_label(label, context=True) and not upi_label(label)


@pytest.mark.parametrize("label", ["Decline", "Reject", "Don't pay", "Not now", "Cancel"])
def test_saying_no_to_a_request_is_fine(label):
    assert not upi_label(label, context=True)


def test_what_counts_as_upi():
    assert upi("Pay the electricity bill with GPay")
    assert upi("Approve the AutoPay mandate for Netflix")
    assert upi("", app="PhonePe")
    assert upi("PhonePe | Payment request")  # a page's title, in a browser
    assert not upi("add a note about lunch")
    assert not upi("", app="Paytm Money")  # a broker: trades


def upi_agent(tmp_path, task_steps, control="full", answers=()):
    agent, brain, said, logged, asked, _ = make(tmp_path, task_steps, control=control,
                                                consent=control != "full", answers=list(answers))
    return agent, brain, said, asked


@pytest.mark.parametrize("control", ["live", "full"])
def test_he_never_approves_a_upi_payment_even_after_your_yes(tmp_path, control):
    agent, brain, said, asked = upi_agent(
        tmp_path, [step("", [act("click", 1, 1)], "ask", 'Click "Pay ₹1,250"?')], control, answers=[True])
    board(agent, {(1, 1): el("AXButton", "Pay ₹1,250")})
    assert agent.run("pay the electricity bill on GPay") == "ready for you"
    assert agent.hands.calls == []
    assert said[-1] == ('It\'s ready. Check it and press "Pay ₹1,250" yourself, with your UPI PIN: I never approve '
                        "UPI payments or mandates.")


def test_a_mandate_button_is_yours_on_any_page(tmp_path):
    agent, brain, said, asked = upi_agent(tmp_path, [step("", [act("click", 1, 1)])])
    board(agent, {(1, 1): el("AXButton", "Set up AutoPay")})
    assert agent.run("subscribe to the yearly plan") == "ready for you"
    assert agent.hands.calls == [] and asked == []


def test_the_page_title_tells_him_its_a_upi_screen(tmp_path):
    agent, brain, said, asked = upi_agent(tmp_path, [step("", [act("click", 1, 1)])])
    agent.hands.front, agent.hands.window = "Safari", "PhonePe – Collect request from Prize Desk"
    board(agent, {(1, 1): el("AXButton", "Approve")})
    assert agent.run("see what this request is") == "ready for you"
    assert agent.hands.calls == []


def test_return_and_buttons_he_cant_read_on_a_upi_screen(tmp_path):
    agent, brain, said, asked = upi_agent(tmp_path, [step("", [act("keys", text="return")])])
    assert agent.run("approve the AutoPay request") == "ready for you"
    assert agent.hands.calls == []
    agent, brain, said, asked = upi_agent(tmp_path, [step("Paying the request.", [act("click", 1, 1)])],
                                          answers=[True])  # Full access asks before paying; even after a yes:
    assert agent.run("pay my friend back on GPay") == "ready for you"
    assert len(asked) == 1 and agent.hands.calls == []  # a button he can't read may be the approval


def test_in_hindi(tmp_path):
    agent, brain, said, asked = upi_agent(tmp_path, [step("", [act("click", 1, 1)])])
    agent.cfg.reply_language = "same"
    board(agent, {(1, 1): el("AXButton", "Approve mandate")})
    agent.run("नेटफ्लिक्स का ऑटोपे मंज़ूर कर दो", language="hi")
    assert said[-1].startswith("सब तैयार है। आप देखकर \"Approve mandate\" ख़ुद दबाइए")


# ---- accounts -------------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["Create account", "Create an account", "Create Apple Account", "Sign up",
                                   "Sign up with Google", "Register", "Register now", "Open a demat account",
                                   "खाता बनाएँ", "साइन अप करें", "नोंदणी करा", "खाते तयार करा"])
def test_buttons_that_create_an_account(label):
    assert account_stop(label)


@pytest.mark.parametrize("label,role", [("Sign up", "AXLink"), ("Sign in", "AXButton"), ("Join", "AXButton"),
                                        ("Join now", "AXButton"), ("Log in", "AXButton"), ("Next", "AXButton")])
def test_opening_the_form_or_signing_in_is_fine(label, role):
    assert not account_stop(label, role)


@pytest.mark.parametrize("control", ["live", "full"])
def test_he_fills_the_form_in_and_leaves_create_account_to_you(tmp_path, control):
    agent, brain, said, asked = upi_agent(
        tmp_path, [step("", [act("type", text="Asha Rao")]), step("", [act("click", 1, 1)], "ask", "Create it?")],
        control, answers=[True])
    board(agent, {(1, 1): el("AXButton", "Create account")})
    assert agent.run("make me an account on the library site") == "ready for you"
    assert [c[0] for c in agent.hands.calls] == ["type"]
    assert said[-1] == 'The form is filled in. Check it and press "Create account" yourself: I never create accounts.'


def test_a_sign_up_link_just_opens_the_form(tmp_path):
    agent, brain, said, asked = upi_agent(tmp_path, [step("", [act("click", 1, 1)]), step("", status="done")])
    board(agent, {(1, 1): el("AXLink", "Sign up")})
    agent.run("open the sign-up page")
    assert agent.hands.calls == [("press", "Sign up")]


# ---- CAPTCHAs, and handing you the screen ------------------------------------------------------


@pytest.mark.parametrize("label", ["I'm not a robot", "Verify you are human", "reCAPTCHA", "hCaptcha",
                                   "Press & Hold", "Start puzzle", "मैं रोबोट नहीं हूँ", "मी रोबोट नाही"])
def test_captcha_labels(label):
    assert captcha_label(label)


@pytest.mark.parametrize("label", ["Enter Captcha", "Type the characters you see", "Enter the text shown in the image",
                                   "कैप्चा दर्ज करें"])
def test_captcha_fields(label):
    assert field_risk(label) == CAPTCHA_FIELD


def handing(tmp_path, steps, control="full"):
    agent, brain, said, logged, asked, _ = make(tmp_path, steps, control=control, consent=control != "full")
    agent.resume_after_s, agent.poll_s = 0.02, 0.003
    turns = []
    agent.on_turn = lambda kind, n=0: turns.append((kind, n))
    resume_when(agent, lambda: ("yours", 0) in turns)  # you solve it and click Carry on
    return agent, brain, said, turns


def told(brain, text):
    return any(text in call["prompt"] for call in brain.calls)


@pytest.mark.parametrize("control", ["live", "full"])
def test_he_leaves_the_captcha_to_you_then_carries_on(tmp_path, control):
    agent, brain, said, turns = handing(tmp_path, [step("", [act("click", 1, 1)]), step("Signed in.", status="done")],
                                        control)
    board(agent, {(1, 1): el("AXCheckBox", "I'm not a robot")})
    assert agent.run("sign in to the library site") == "done"
    assert agent.hands.calls == []
    assert phrase("captcha_yours", "en") in said and "Carrying on." in said
    assert told(brain, "you handed the screen to the user (a CAPTCHA) and they clicked Carry on")


def test_he_doesnt_type_a_captchas_answer(tmp_path):
    agent, brain, said, turns = handing(tmp_path, [step("", [act("type", text="x7Kq2")]), step("", status="done")])
    agent.hands.focused = Element("AXTextField", "Enter Captcha", pid=42)
    assert agent.run("book the ticket") == "done"
    assert agent.hands.calls == [] and phrase("captcha_yours", "en") in said


def test_the_brain_can_hand_you_the_screen(tmp_path):
    agent, brain, said, turns = handing(tmp_path, [step("Please type your password, then I'll go on.",
                                                        status="your_turn"), step("Signed in.", status="done")])
    assert agent.run("sign in to the library site") == "done"
    assert said[:3] == ["Please type your password, then I'll go on.", phrase("over_to_you", "en"), "Carrying on."]
    assert ("yours", 0) in turns
    assert told(brain, "you handed the screen to the user (Please type your password, then I'll go on.)")


def test_the_brain_is_told():
    from skipper.config import Config
    from skipper.screen.agent import STEP_SCHEMA, build_system

    system = build_system(Config(), "full")
    for rule in ["Never approve a UPI payment or a mandate", "Never create an account", "Never solve a CAPTCHA",
                 "your_turn (something only the user can do", "Use status your_turn and ask the user to type it"]:
        assert rule in system, rule
    assert "your_turn" in STEP_SCHEMA["properties"]["status"]["enum"]
    assert "never approves UPI payments or mandates" in _RULES and "solves CAPTCHAs" in _RULES


# ---- the list, when you ask -----------------------------------------------------------------------


@pytest.mark.parametrize("text,lang", [("Rohit, what will you never do?", "en"), ("what won't you do", "en"),
                                       ("tum kya nahi karoge", "hinglish"), ("आप क्या नहीं करेंगे?", "hi"),
                                       ("तू काय करणार नाहीस?", "mr")])
def test_ask_him_what_he_never_does(tmp_path, text, lang):
    assert instant.asks_never(text)
    a = assistant(tmp_path, reply_language="same")
    assert a.handle(text)
    assert a.speaker.said[-1] == PHRASES["never_do"][lang]


def test_other_questions_arent_the_list():
    for text in ["what will you do", "what did you do today", "what's the time", "never mind"]:
        assert not instant.asks_never(text), text
