"""#1: ask before what can't be undone, in every mode. With Full access too he asks before sending, posting or
sharing, accepting terms or giving permission, and changing a security or account setting (by a button's
label, and on System Settings' security pages). The question says what will happen, that it can't be taken
back, the text it sends, and who asked; only the Yes button answers a question about what can't be undone."""

import pytest
from test_agent import act, make, step
from test_ax import board, el
from test_typing import until, working

from skipper.languages import PHRASES
from skipper.screen.safety import ACCEPTS, SECURITY, button_risk, click_only, full_access_free, security_pane


def full(tmp_path, steps, **kw):
    kw.setdefault("consent", False)
    return make(tmp_path, steps, control="full", **kw)


# ---- the labels -------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["Accept all", "Accept All Cookies", "I agree", "Agree and continue", "Allow",
                                   "Always Allow", "Allow access", "Trust This Computer", "Grant access",
                                   "Accept invitation", "स्वीकार करें", "सहमत हूँ", "अनुमति दें", "अनुमती द्या",
                                   "परवानगी द्या", "मान्य करा"])
def test_accepting_terms_or_giving_permission(label):
    assert button_risk(label) == (ACCEPTS, False)


@pytest.mark.parametrize("label", ["Reject all", "Don't Allow", "Do not allow", "Decline", "Not now", "Deny",
                                   "अस्वीकार करें", "असहमत", "Accepted", "Allowance", "Save"])
def test_refusing_or_other_words_need_no_yes(label):
    assert button_risk(label) is None


@pytest.mark.parametrize("label", ["Change password", "Reset password", "Change email address", "Update phone number",
                                   "Turn off two-factor authentication", "Disable 2FA", "Remove passkey",
                                   "Sign out of all devices", "Log out of other sessions", "Revoke access",
                                   "Transfer ownership", "Make public", "Deactivate account", "Turn off FileVault",
                                   "पासवर्ड बदलें", "पासवर्ड बदला", "मोबाईल नंबर बदला"])
def test_security_and_account_settings(label):
    assert button_risk(label) == (SECURITY, True)


def test_what_full_access_still_does_without_asking():
    assert full_access_free(*button_risk("Move to Trash"))  # the Trash gives it back
    assert not full_access_free(*button_risk("Send"))
    assert not full_access_free(*button_risk("Change password"))
    assert not full_access_free(*button_risk("Allow"))
    assert not full_access_free(*button_risk("Empty Trash"))


# ---- Full access asks too -------------------------------------------------------------------


@pytest.mark.parametrize("label,question", [
    ("Accept all", 'Clicking "Accept all" will accept terms or give permission. Go ahead? That can\'t be taken back.'),
    ("Change password", 'Clicking "Change password" will change a security or account setting. Go ahead?'),
    ("Allow", 'Clicking "Allow" will accept terms or give permission. Go ahead? That can\'t be taken back.'),
])
def test_full_access_asks_before_terms_permission_and_security(tmp_path, label, question):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    agent.hands.front = "Notes"
    board(agent, {(1, 1): el("AXButton", label)})
    assert agent.run("go on") == "declined"
    assert asked == [question] and agent.hands.calls == []


def test_full_access_asks_before_the_send_keys_even_before_reading_anything(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("keys", text="cmd+return")])], answers=[True])
    agent.hands.front = "Notes"
    agent.run("send it")
    assert asked == ["Pressing cmd+return will send. Go ahead? That can't be taken back."]
    assert [c[0] for c in agent.hands.calls] == ["keys"]


def test_full_access_still_quits_and_trashes_without_asking(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("keys", text="cmd+q"), act("keys", text="cmd+backspace")])])
    agent.run("quit it")
    assert asked == [] and len(agent.hands.calls) == 2


# ---- what the question says ------------------------------------------------------------------


def test_he_reads_back_what_he_typed_before_sending_it(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("type", text="See you at 5")]),
                                          step("", [act("click", 1, 1)]), step("", status="done")], answers=[False])
    agent.hands.front = "Notes"
    board(agent, {(1, 1): el("AXButton", "Send")})
    agent.run("tell Asha I'll see her at 5")
    assert asked == ['Clicking "Send" will send or post it. Go ahead? That can\'t be taken back. '
                     "It sends: \u201cSee you at 5\u201d."]


def test_the_question_says_who_asked_and_where_he_read(tmp_path):
    agent, *_, asked, _ = full(tmp_path, [step("", [act("open_url", text="https://www.example.com/offer")]),
                                          step("", [act("click", 1, 1)])], answers=[False])
    agent.hands.front = "Notes"
    board(agent, {(1, 1): el("AXButton", "Post")})
    agent.run("share the offer")
    assert asked[-1].endswith("During this task I've read words you didn't write, in example.com.")
    agent, *_, asked, _ = full(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    agent.outside = "Claude Code"
    board(agent, {(1, 1): el("AXButton", "Allow")})
    agent.run("allow it")
    assert asked[-1].endswith("That can't be taken back. Claude Code asked for this, not you.")


def test_the_brains_own_question_says_so_when_it_cant_be_undone(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)], "ask", "Accept the cookies?"),
                                          step("", status="done")], answers=[True])
    board(agent, {(1, 1): el("AXButton", "Accept all")})
    agent.run("get rid of the banner")
    # it adds the button its question didn't name, and that it can't be taken back: one yes covers both
    assert asked == ['Accept the cookies? (This clicks "Accept all".) That can\'t be taken back.']
    assert agent.hands.calls == [("press", "Accept all")]
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)], "ask", 'Click "Delete"?'),
                                          step("", status="done")], answers=[True])
    board(agent, {(1, 1): el("AXButton", "Delete")})
    agent.run("delete it")
    assert asked == ['Click "Delete"?']  # deleting to the Trash can be undone: no note


def test_in_hindi_and_marathi(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("keys", text="cmd+shift+d")])], answers=[False])
    agent.cfg.reply_language = "same"
    agent.hands.front = "Notes"
    agent.run("ड्राफ्ट मम्मी को भेज दो", language="hi")
    assert asked == ["cmd+shift+d दबाऊँ? (ईमेल भेजा जाएगा) यह वापस नहीं हो सकता।"]
    agent, *_, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)])], answers=[False])
    agent.cfg.reply_language = "same"
    board(agent, {(1, 1): el("AXButton", "Change password")})
    agent.run("पासवर्ड बदल", language="mr")
    assert asked == ['"Change password" वर क्लिक करू का? (सुरक्षा किंवा अकाउंटची सेटिंग बदलेल)']


# ---- System Settings' security pages --------------------------------------------------------------


def settings(tmp_path, page, target, control="full", answers=(False,)):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("click", 1, 1)]), step("", status="done")],
                                                control=control, consent=control != "full", answers=list(answers))
    agent.hands.front = "System Settings"
    agent.hands.window = page
    board(agent, {(1, 1): target})
    return agent, asked


def test_a_switch_on_a_security_page_asks_even_with_full_access(tmp_path):
    agent, asked = settings(tmp_path, "Screen & System Audio Recording", el("AXCheckBox", "Terminal"))
    assert agent.run("let Terminal record the screen") == "declined"
    assert asked == ['Clicking "Terminal" changes a setting on the \u201cScreen & System Audio Recording\u201d page '
                     "of System Settings. Go ahead?"]
    assert agent.hands.calls == []


def test_a_switch_he_cant_read_asks_too(tmp_path):
    agent, asked = settings(tmp_path, "Privacy & Security", el("AXCheckBox", ""), control="live")
    agent.run("turn it on")
    assert asked == ["Clicking this control changes a setting on the \u201cPrivacy & Security\u201d page of System "
                     "Settings. Go ahead?"]


def test_one_yes_and_the_button_isnt_asked_twice(tmp_path):
    agent, asked = settings(tmp_path, "Privacy & Security", el("AXButton", "Allow"), answers=[True])
    agent.run("allow the app")
    assert len(asked) == 1 and agent.hands.calls == [("press", "Allow")]


def test_ordinary_settings_pages_dont_ask(tmp_path):
    agent, asked = settings(tmp_path, "Appearance", el("AXRadioButton", "Dark"))
    agent.run("turn on dark mode")
    assert asked == [] and agent.hands.calls == [("press", "Dark")]


def test_which_pages_are_about_security():
    for page in ["Privacy & Security", "Accessibility", "Screen & System Audio Recording", "Full Disk Access",
                 "Users & Groups", "Touch ID & Password", "Passwords", "Lock Screen", "Sharing", "Firewall",
                 "FileVault", "Login Items & Extensions", "System & App Protection Override"]:
        assert security_pane("System Settings", page), page
    for page in ["Appearance", "Displays", "Sound", "Wallpaper", "Battery"]:
        assert not security_pane("System Settings", page), page
    assert not security_pane("Safari", "Privacy & Security")  # a web page about privacy is just a page


# ---- only the Yes button -------------------------------------------------------------------------------


def test_click_only_questions():
    assert click_only('Click "Pay ₹499"? It spends money.')
    for lang, text in PHRASES["no_undo"].items():
        assert click_only(f"Send it? {text}"), lang
    assert not click_only('Clicking "Delete" will delete or remove it. Go ahead?')
    assert not click_only("Send it to Mom?")  # the brain's words alone: the code adds the note when it sends


def test_typing_yes_doesnt_do_what_cant_be_undone(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen ask Send the email? That can't be taken back.")
    until(lambda: view.asked.is_set())
    c.submit("yes")
    assert ("note", "This can't be taken back, so click Yes to go ahead. Saying no works.") in view.calls
    c.answer(True)
    c.wait(2)
    assert made[0].answers == [True]
