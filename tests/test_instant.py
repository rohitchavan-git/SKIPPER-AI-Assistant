import time

import pytest

from friday.instant import match

NOON = time.mktime((2026, 12, 22, 12, 5, 0, 0, 0, -1))


def test_time_and_date_without_a_model():
    assert match("Friday, what time is it?", now=NOON).reply == "It's 12:05 PM, Boss."
    assert match("what's the date", now=NOON).reply == "It's Tuesday, the 22nd of December."


@pytest.mark.parametrize(
    "text,action",
    [
        ("open safari", "open_app Safari"),
        ("Hey Friday, launch the spotify app please", "open_app Spotify"),
        ("open youtube.com", "open_app youtube.com"),
        ("volume 40", "volume 40"),
        ("set the volume to 75 percent", "volume 75"),
        ("turn the volume up", "volume up"),
        ("mute", "volume mute"),
        ("set a timer for 5 minutes", "timer 300s"),
        ("set a 10 minute timer", "timer 600s"),
        ("timer for an hour and a half", "timer 5400s"),
        ("set a 10 minute timer for tea", "timer 600s tea"),
        ("timer for 5 minutes for the pasta", "timer 300s the pasta"),
        ("how much battery is left", "battery"),
        ("search for pav bhaji recipe", "search pav bhaji recipe"),
        ("look up the weather in pune", "search the weather in pune"),
        ("play arijit singh on youtube", "youtube arijit singh"),
    ],
)
def test_instant_commands(text, action):
    r = match(text)
    assert r is not None and r.actions == [action]


@pytest.mark.parametrize(
    "text",
    [
        "open safari and search for flights",
        "look up the total of order #1042 on localhost:8765/orders and put it in a new note titled order",
        "look up the price on amazon.in",
        "search for the bill and pay it",
        "what time is it in Tokyo",
        "open the settings then turn on dark mode",
        "tell me about the Iron Man suits",
        "set a timer",
    ],
)
def test_complex_requests_go_to_the_model(text):
    assert match(text) is None


def test_stop_and_exit():
    assert match("stop").stop
    assert match("Friday, never mind").stop
    assert match("goodbye").exit
