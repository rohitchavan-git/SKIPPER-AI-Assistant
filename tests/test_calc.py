"""Exact sums: he never works numbers out in his head (real-life asks: average price, EMI, GST)."""

from fractions import Fraction

import pytest
from test_agent import act, make, step

from skipper.actions import Actions, parse
from skipper.calc import answer, evaluate, grouped, number, show, worked
from skipper.config import Config
from skipper.memory import Memory
from skipper.persona import build_system_prompt


def test_average_price_after_buying_more():
    assert answer("avg 10@3200 5@2900") == \
        "10 × ₹3,200 + 5 × ₹2,900 = ₹46,500 for 15 shares: average ₹3,100 a share."
    assert "₹1,466.67" in answer("avg 20@1500 10@1,400", "mr") and "सरासरी" in answer("avg 20@1500 10@1400", "mr")
    assert "औसत ₹1,466.67" in answer("avg 20 @ ₹1500, 10 at 1400", "hi")


@pytest.mark.parametrize("arg,lang,want", [
    ("change 3200 2900", "en", "₹3,200 to ₹2,900: down ₹300, that's 9.38% down."),
    ("pnl 10@3200 2950", "en", "10 × (₹2,950 − ₹3,200) = a loss of ₹2,500 (7.81%)."),
    ("pnl 10@3200 3450", "hinglish", "10 × (₹3,450 − ₹3,200) = ₹2,500 ka profit (7.81%)."),
    ("gst 1000 18", "en", "18% GST on ₹1,000 is ₹180; total ₹1,180."),
    ("split 2400 4", "en", "₹2,400 split 4 ways is ₹600 each."),
    ("emi 500000 9.5 60", "en", "EMI ₹10,500.93 a month for 60 months. You pay ₹6,30,055.84 in all, "
                                "₹1,30,055.84 of it interest."),
    ("emi 120000 0 12", "en", "EMI ₹10,000 a month for 12 months. You pay ₹1,20,000 in all, ₹0 of it interest."),
])
def test_the_everyday_formulas(arg, lang, want):
    assert answer(arg, lang) == want


def test_sums_numbers_and_grouping():
    assert evaluate("(10*3200 + 5*2,900) / 15") == 3100 and evaluate("18% of 1250") == 225
    assert evaluate("1250 × 12") == 15000 and evaluate("१२५० x १२") == 15000 and evaluate("₹1.5 lakh / 12") == 12500
    assert evaluate("0.1 + 0.2") == Fraction(3, 10)  # exact, not 0.30000000000000004
    assert number("₹3,200.50") == Fraction("3200.5") and number("2 crore") == 20_000_000
    assert grouped(4650000) == "46,50,000" and show(Fraction(-5, 2), True) == "-₹2.50"
    assert answer("10 * 3200") == "10 × 3200 = 32,000"


@pytest.mark.parametrize("bad", ['__import__("os").system("ls")', "open('x')", "2**1000000", "1/0", "a+b",
                                 "(1" * 120, "9" * 300])
def test_nothing_runs_as_code_and_bad_sums_are_said_plainly(bad):
    said, ok = worked(bad)
    assert not ok and said.startswith("I couldn't work that out")


def test_calc_is_a_command_in_your_reply_language(tmp_path):
    logged = []
    actions = Actions(Memory(tmp_path), lambda s: None, logged.append)
    assert parse(">> calc avg 10@3200 5@2900").verb == "calc" and parse(">> calculate 2+2").verb == "calc"
    actions.lang = "hi"
    assert "औसत ₹3,100" in actions.run(">> calc avg 10@3200 5@2900")
    assert logged == ["✓ Worked out “avg 10@3200 5@2900”"]
    assert actions.run(">> calc 1/0").startswith("यह हिसाब नहीं") and len(logged) == 1  # no ✓ for a failed sum


def test_the_brain_is_told_to_use_it_and_not_to_give_trading_advice(tmp_path):
    prompt = build_system_prompt(Config(home=tmp_path, control="full"), [])
    assert ">> calc" in prompt and "never work it out yourself" in prompt
    assert "never advice on what to buy or sell" in prompt


def test_on_screen_he_works_out_sums_exactly_and_uses_the_result(tmp_path):
    agent, brain, said, logged, *_ = make(tmp_path, [
        step("", [act("calc", text="avg 10@3200 5@2900")]),
        step("Your new average would be ₹3,100 a share.", status="done")], control="live")
    assert agent.run("what's my average if I buy 5 more TCS at 2900?") == "done"
    assert "calc avg 10@3200 5@2900: 10 × ₹3,200 + 5 × ₹2,900 = ₹46,500 for 15 shares: average ₹3,100" \
        in brain.calls[1]["prompt"]
    assert agent.hands.calls == [] and any(line.startswith("✓ 10 × ₹3,200") for line in logged)


def test_a_look_can_work_out_a_sum_too(tmp_path):
    agent, brain, said, logged, *_ = make(tmp_path, [
        step("", [act("calc", text="change 3200 2950")]),
        step("It's down 7.81% from your average.", status="done")], control="guide")
    assert agent.run("how much is TCS down from my average?", look=True) == "done"
    assert "calc change 3200 2950" in brain.calls[1]["prompt"]


def test_a_whole_request_says_the_exact_sum_in_your_reply_language(tmp_path):
    from test_assistant import ScriptedProvider
    from test_assistant import make as assistant

    a, speaker, out = assistant(tmp_path, ScriptedProvider("Let me work that out.\n>> calc avg 10@3200 5@2900"))
    assert a.handle("if I buy 5 more TCS at 2900, what's my average? I have 10 at 3200")
    assert speaker.said[-1] == "10 × ₹3,200 + 5 × ₹2,900 = ₹46,500 for 15 shares: average ₹3,100 a share."
    assert "✓ Worked out" in out.getvalue()  # worked out even in a dry run: a sum changes nothing

    a, speaker, _ = assistant(tmp_path, ScriptedProvider("हिशोब करतो.\n>> calc avg 20@1500 10@1400"),
                              reply_language="mr")
    assert a.handle("माझे २० INFY शेअर १५०० ला आहेत, अजून १० शेअर १४०० ला घेतले तर सरासरी किती?")
    assert speaker.said[-1] == "20 × ₹1,500 + 10 × ₹1,400 = ₹44,000, 30 शेअरसाठी: सरासरी ₹1,466.67 प्रति शेअर."
