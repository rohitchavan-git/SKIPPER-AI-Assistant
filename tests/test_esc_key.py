"""Esc twice without Input Monitoring: in SKIPPER.app, Esc is a hotkey he holds only while he acts.
Nothing here registers a real hotkey: Carbon and the main thread are stand-ins."""

import threading

import pytest

from skipper.app.hotkey import KEY_ESCAPE, EscKey
from skipper.screen import watch
from skipper.screen.hands import KEYCODES, MacHands, RecordingHands
from skipper.screen.watch import ESC_GRACE_S, ESC_TWICE, TYPED, Watchdog


class Carbon:
    """A stand-in for one Carbon hotkey."""

    def __init__(self, fired, refuse=False):
        self.fired, self.refuse = fired, refuse
        self.held = None

    def set_code(self, code, mods):
        if self.refuse:
            raise RuntimeError("error -9878")
        self.held = (code, mods)

    def clear(self):
        self.held = None


def esc_key(refuse=False):
    made = []

    def make(fired):
        made.append(Carbon(fired, refuse))
        return made[-1]

    return EscKey(make, on_main=lambda call: call()), made


def test_esc_is_held_only_while_she_acts():
    key, made = esc_key()
    pressed = []
    key.watch(lambda: pressed.append(1))
    assert key.active and made[0].held == (KEY_ESCAPE, 0)  # Esc, with no modifier
    made[0].fired()
    assert pressed == [1]
    key.unwatch()
    assert not key.active and made[0].held is None  # your Esc goes back to your apps
    made[0].fired()  # a press already on its way
    assert pressed == [1] and len(made) == 1


def test_when_esc_cant_be_held_she_says_so_and_falls_back():
    key, _ = esc_key(refuse=True)
    key.watch(lambda: None)
    assert not key.active and "9878" in key.problem


def test_esc_twice_on_the_hotkey_stops_her_and_one_esc_does_nothing():
    key, made = esc_key()
    stop = threading.Event()
    dog = Watchdog(stop, RecordingHands(), esc_key=key, interval=30)
    dog.start()
    assert made[0].held  # held from the start of the task
    dog.esc_pressed(10.0)
    assert not stop.is_set()
    dog.esc_pressed(12.0)  # two seconds later: still one press
    assert not stop.is_set()
    dog.esc_pressed(12.5)
    assert stop.is_set() and dog.reason == ESC_TWICE
    dog.close()
    assert made[0].held is None


def test_the_poll_doesnt_count_esc_twice_while_the_hotkey_holds_it():
    key, _ = esc_key()
    stop = threading.Event()
    dog = Watchdog(stop, RecordingHands(), esc_down=lambda: True, esc_key=key, interval=30)
    dog.start()
    dog.esc_pressed(1.0)  # one real press: the hotkey saw it ...
    dog.check_once(1.05)  # ... and so would a poll, with Input Monitoring on
    assert not stop.is_set()
    dog.close()
    pressed = [False]
    dog.esc_down = lambda: pressed[0]  # while he waits for you he lets go of Esc and polls instead
    for now, down in [(5.0, True), (5.1, False), (5.4, True)]:
        pressed[0] = down
        dog.check_once(now)
    assert stop.is_set() and dog.reason == ESC_TWICE


def test_her_own_esc_presses_dont_count():
    stop = threading.Event()
    hands = RecordingHands()
    dog = Watchdog(stop, hands)
    hands.keyed_at = 3.0
    dog.esc_pressed(3.1)
    dog.esc_pressed(3.2)
    assert not stop.is_set()


class Keys:
    def __init__(self):
        self.down_at = None

    def idle(self, now):
        return None if self.down_at is None else now - self.down_at


def test_an_esc_press_is_not_taken_for_typing_while_she_holds_esc():
    key, _ = esc_key()
    stop = threading.Event()
    keys, clock = Keys(), [0.0]
    dog = Watchdog(stop, RecordingHands(), keys_idle=lambda: keys.idle(clock[0]), esc_key=key, interval=0.03)
    dog._esc_key_on, key.active = True, True  # as start() leaves them, without the thread
    keys.down_at = 1.0
    for t in (1.01, 1.05, 1.1):
        clock[0] = t
        dog.check_once(t)
        if t == 1.05:
            dog.esc_pressed(1.04)  # the hotkey's Esc arrives a moment after the key went down
    clock[0] = 1.0 + ESC_GRACE_S + 0.01
    dog.check_once(clock[0])
    assert not stop.is_set()  # it was Esc
    keys.down_at = 3.0  # a letter, with no Esc
    for t in (3.01, 3.05, 3.0 + ESC_GRACE_S + 0.01):
        clock[0] = t
        dog.check_once(t)
    assert stop.is_set() and dog.reason == TYPED


def test_typing_is_noticed_at_once_without_the_hotkey():
    stop = threading.Event()
    keys = Keys()
    keys.down_at = 1.0
    dog = Watchdog(stop, RecordingHands(), keys_idle=lambda: keys.idle(1.02))
    dog.check_once(1.02)
    assert stop.is_set() and dog.reason == TYPED


class Mac:
    def __init__(self, front):
        self.front, self.sent = front, []

    def front_pid(self):
        return self.front

    def key_event(self, code, down, flags, text=""):
        return (code, down)

    def post(self, event):
        self.sent.append(("everywhere", event))

    def post_to(self, pid, event):
        self.sent.append((pid, event))


@pytest.fixture
def holding_esc(monkeypatch):
    key, _ = esc_key()
    monkeypatch.setattr(watch, "esc_hotkey", key)
    return key


def hands_with(mac):
    h = MacHands.__new__(MacHands)
    h.mac, h.keyboard = mac, None
    return h


def test_her_esc_goes_straight_to_the_app_while_she_holds_esc(holding_esc):
    mac = Mac(front=4242)
    h = hands_with(mac)
    holding_esc.watch(lambda: None)
    h._tap(KEYCODES["escape"])
    assert mac.sent == [(4242, (53, True)), (4242, (53, False))]  # past his own hotkey
    h._tap(KEYCODES["return"])
    assert mac.sent[-1] == ("everywhere", (36, False))  # other keys as usual
    holding_esc.unwatch()
    h._tap(KEYCODES["escape"])
    assert mac.sent[-1] == ("everywhere", (53, False))


def test_one_esc_while_she_asks_goes_to_the_controller_and_two_still_stop(monkeypatch):
    from skipper.screen import watch

    pressed = []
    monkeypatch.setattr(watch, "on_esc", lambda: pressed.append(1))
    key, made = esc_key()
    stop = threading.Event()
    dog = Watchdog(stop, RecordingHands(), esc_key=key, interval=30)
    dog.start()
    dog.esc_pressed(10.0)
    assert pressed == [1] and not stop.is_set()  # one Esc: No, if he's asking
    dog.esc_pressed(10.3)
    assert pressed == [1, 1] and stop.is_set() and dog.reason == ESC_TWICE
    dog.close()


def test_a_broken_esc_answer_never_blocks_stopping(monkeypatch):
    from skipper.screen import watch

    def broken():
        raise RuntimeError("no")

    monkeypatch.setattr(watch, "on_esc", broken)
    stop = threading.Event()
    dog = Watchdog(stop, RecordingHands(), interval=30)
    dog.esc_pressed(1.0)
    dog.esc_pressed(1.2)
    assert stop.is_set()
