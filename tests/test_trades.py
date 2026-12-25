"""Trades stay your click, in any app and any mode: he fills the order in and you press Buy or Sell."""

import pytest
from test_agent import act, make, step
from test_ax import board, el

from skipper.screen.agent import build_system
from skipper.config import Config
from skipper.screen.safety import money_label, trade_label, trading


@pytest.mark.parametrize("label", ["Sell", "Sell 10 shares", "Square off", "Exit position", "Redeem", "Start SIP",
                                   "Invest now", "Swipe to buy", "Buy 5", "बेचें", "विक्री करा"])
def test_trade_buttons_anywhere(label):
    assert trade_label(label)


@pytest.mark.parametrize("label", ["Set price alert", "Create alert", "Add to watchlist", "Best sellers",
                                   "Investor relations", "Buy", "Place order"])
def test_not_trades_outside_a_trading_context(label):
    assert not trade_label(label)  # Buy and Place order are money in a shop: he asks, and may click


def test_in_a_trading_context_buy_and_place_order_are_trades():
    assert trade_label("Buy", context=True) and trade_label("Place order", context=True)
    assert not trade_label("Set price alert", context=True)
    assert trading("Sell my TCS shares") and trading("TCS ke 5 shares kharid lo") and trading(app="Zerodha Kite")
    assert trading("localhost:8765/indmoney") and not trading("Is the blue mug in stock? Buy it.")
    assert not trade_label("TCS · 10 shares · ₹3,200", "AXRow") and money_label("Buy")  # a row is content


def test_he_fills_the_order_and_hands_sell_to_you_even_in_full_access(tmp_path):
    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("Filling in the sell order.", [act("click", 50, 50), act("type", text="10"),
                                                       act("click", 90, 90)]),
                   step("Done.", status="done")], control="full", consent=False)
    board(agent, {(50, 50): el("AXTextField", "Quantity", actions=()), (90, 90): el("AXButton", "Sell")})
    assert agent.run("sell my 10 TCS shares") == "ready for you"
    assert ("type", "10") in agent.hands.calls and ("press", "Sell") not in agent.hands.calls
    assert asked == []  # no question to say yes to: it's never his click
    assert said[-1] == 'The order is filled in. Check it and press "Sell" yourself: I never place trades.'


def test_buy_on_a_broker_is_a_trade_but_in_a_shop_it_is_a_money_question(tmp_path):
    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("", [act("click", 90, 90)]), step("Done.", status="done")], control="full",
        consent=False, answers=[True])
    board(agent, {(90, 90): el("AXButton", "Buy")})
    agent.hands.front = "INDmoney"
    assert agent.run("buy 5 more TCS") == "ready for you" and ("press", "Buy") not in agent.hands.calls

    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("", [act("click", 90, 90)]), step("Done.", status="done")], control="full",
        consent=False, answers=[True])
    board(agent, {(90, 90): el("AXButton", "Buy")})
    agent.hands.front = "Safari"
    assert agent.run("buy the blue mug on the shop") == "done"
    assert asked and ("press", "Buy") in agent.hands.calls  # a purchase: he asked, you said yes


def test_return_in_an_order_form_and_unreadable_trade_buttons_are_yours(tmp_path):
    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("", [act("click", 50, 50), act("type", text="5"), act("keys", text="return")]),
                   step("Done.", status="done")], control="full", consent=False)
    board(agent, {(50, 50): el("AXTextField", "Qty", actions=())})
    assert agent.run("buy 5 TCS shares") == "ready for you"
    assert ("type", "5") in agent.hands.calls and not any(c[0] == "keys" for c in agent.hands.calls)

    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("Pressing sell.", [act("click", 300, 300)]), step("Done.", status="done")],
        control="full", consent=False)
    assert agent.run("sell my TCS shares") == "ready for you" and agent.hands.calls == []


def test_alerts_on_a_broker_are_fine(tmp_path):
    agent, brain, said, logged, asked, _ = make(
        tmp_path, [step("Setting the alert.", [act("click", 50, 50), act("type", text="3000"),
                                               act("click", 90, 90)]),
                   step("Alert set at 3,000.", status="done")], control="full", consent=False)
    board(agent, {(50, 50): el("AXTextField", "Price", actions=()), (90, 90): el("AXButton", "Create alert")})
    agent.hands.front = "INDmoney"
    assert agent.run("set a price alert for TCS at 3000") == "done"
    assert ("press", "Create alert") in agent.hands.calls and asked == []


def test_the_brain_is_told_too(tmp_path):
    rules = build_system(Config(home=tmp_path, control="full"), "full")
    assert "Never place a trade" in rules and "Price alerts, watchlists and charts are fine" in rules
