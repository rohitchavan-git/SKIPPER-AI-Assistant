import threading

import pytest
from PIL import Image

from skipper.screen.capture import FakeScreen, Shot, draw_grid, prepare, target_size
from skipper.screen.hands import RecordingHands, parse_keys
from skipper.screen.overlay import render
from skipper.screen.safety import key_risk, luhn_ok, text_risk
from skipper.screen.watch import Watchdog

# ---- capture ---------------------------------------------------------------


def test_target_size_fits_the_models_limits_and_keeps_the_shape():
    assert target_size(2880, 1800) == (1229, 768)
    assert target_size(1440, 900) == (1229, 768)
    assert target_size(3840, 1080) == (2048, 576)  # very wide: the long side decides
    assert target_size(800, 600) == (800, 600)  # never enlarged


def test_shot_maps_image_pixels_to_screen_points_and_back():
    shot = Shot(b"", "image/jpeg", 1229, 768, 1440, 900)
    assert shot.to_screen(0, 0) == (0, 0)
    sx, sy = shot.to_screen(614.5, 384)
    assert abs(sx - 720) < 1 and abs(sy - 450) < 1
    assert shot.to_screen(5000, -20) == (shot.to_screen(1228, 0))  # clamped to the image
    assert shot.to_image(720, 450) == (614, 384)


def test_prepare_shrinks_a_retina_capture_and_encodes_jpeg():
    shot = prepare(Image.new("RGBA", (2880, 1800), (10, 20, 30, 255)), 1440, 900)
    assert (shot.width, shot.height, shot.mime) == (1229, 768, "image/jpeg")
    assert shot.data[:2] == b"\xff\xd8"


def test_grid_draws_lines_without_changing_the_size():
    img = Image.new("RGB", (400, 300), (0, 0, 0))
    out = draw_grid(img)
    assert out.size == img.size
    assert out.getpixel((100, 150)) != (0, 0, 0)  # a grid line
    assert out.getpixel((150, 150)) == (0, 0, 0)  # between lines


def test_fake_screen_counts_grabs():
    screen = FakeScreen(1440, 900)
    assert screen.grab().width == 1229
    assert screen.grabs == 1


# ---- keys and safety ------------------------------------------------------


@pytest.mark.parametrize("combo, expected", [
    ("cmd+t", ({"cmd"}, "t")),
    ("Command+Shift+T", ({"cmd", "shift"}, "t")),
    ("option+esc", ({"alt"}, "escape")),
    ("return", (set(), "return")),
    ("ctrl + alt + delete", ({"ctrl", "alt"}, "delete")),
])
def test_parse_keys(combo, expected):
    mods, key = parse_keys(combo)
    assert (set(mods), key) == expected


@pytest.mark.parametrize("bad", ["", "cmd+", "hyper+a", "cmd+banana"])
def test_parse_keys_rejects_unknown_keys(bad):
    with pytest.raises(ValueError):
        parse_keys(bad)


@pytest.mark.parametrize("combo, risk", [
    ("cmd+q", "quit the app"),
    ("Command+Q", "quit the app"),
    ("cmd+shift+backspace", "empty the Trash"),
    ("cmd+delete", "delete or move to the Trash"),
    ("cmd+return", "send"),
    ("cmd+option+escape", "open Force Quit"),
    ("cmd+t", None),
    ("return", None),
    ("cmd+c", None),
    ("nonsense+", None),
])
def test_key_risk(combo, risk):
    assert key_risk(combo) == risk


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


@pytest.mark.parametrize("text, refused", [
    ("4111 1111 1111 1111", True),
    ("my card is 4111-1111-1111-1111 thanks", True),
    ("123-45-6789", True),
    ("1234 5678 9012", True),  # 12 digits in groups of four: an Aadhaar-style ID
    ("GB82 WEST 1234 5698 7654 32", True),
    ("Milk, eggs, bread", False),
    ("Call me at 555 0100", False),
    ("Order 1234567890123 shipped", False),  # 13 digits, not a valid card number
    ("FY24 plan docs final", False),
])
def test_text_risk(text, refused):
    assert (text_risk(text) is not None) == refused


# ---- the watchdog ----------------------------------------------------------


def test_watchdog_stops_when_you_move_the_mouse():
    stop = threading.Event()
    hands = RecordingHands((100, 100))
    dog = Watchdog(stop, hands)
    hands.last = (100, 100)
    dog.check_once()
    assert not stop.is_set()
    hands._pos = (300, 100)  # you grabbed the mouse
    dog.check_once()
    assert not stop.is_set()  # one reading could be a glitch
    dog.check_once()
    assert stop.is_set() and dog.reason == "you moved the mouse"
    assert dog.detail == "the pointer moved 200 points, from 100,100 to 300,100"


def test_watchdog_ignores_one_odd_reading():
    stop = threading.Event()
    hands = RecordingHands((100, 100))
    dog = Watchdog(stop, hands)
    hands._pos = (900, 900)
    dog.check_once()
    hands._pos = (100, 100)  # back where he left it on the next check
    dog.check_once()
    dog.check_once()
    assert not stop.is_set()


def test_the_app_skipper_was_started_from():
    from skipper.screen.macos import app_from_ps

    claude = """
      1     0 /sbin/launchd
    500     1 /Applications/Claude.app/Contents/MacOS/Claude
    510   500 /Applications/Claude.app/Contents/Helpers/disclaimer
    520   510 /Users/me/Library/Application Support/Claude/claude-code/claude.app/Contents/MacOS/claude
    530   520 /bin/zsh
    540   530 /Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python
    """
    assert app_from_ps(claude, 540) == "Claude"  # the outermost app, not Python.app or a helper
    terminal = """
      1     0 /sbin/launchd
    700     1 /System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal
    710   700 login
    720   710 -zsh
    730   720 /Users/me/.local/share/uv/python/cpython-3.12/bin/python3.12
    """
    assert app_from_ps(terminal, 730) == "Terminal"
    tmux = "  1 0 /sbin/launchd\n  800 1 tmux\n  810 800 -zsh\n  820 810 python3\n"
    assert app_from_ps(tmux, 820) == ""  # not started from an app: no guard
    assert app_from_ps("", 820) == ""


def test_watchdog_ignores_her_own_moves():
    stop = threading.Event()
    hands = RecordingHands((0, 0))
    dog = Watchdog(stop, hands)
    hands.move(500, 500)  # updates hands.last too
    dog.check_once()
    hands.busy, hands._pos = True, (900, 900)  # mid-glide
    dog.check_once()
    assert not stop.is_set()


def test_watchdog_stops_on_escape_twice_within_a_second():
    stop = threading.Event()
    pressed = [False]
    dog = Watchdog(stop, RecordingHands(), esc_down=lambda: pressed[0])
    for now, down in [(0.0, True), (0.1, False), (0.5, True)]:
        pressed[0] = down
        dog.check_once(now)
    assert stop.is_set() and "Esc" in dog.reason


def test_watchdog_one_escape_or_two_slow_ones_do_nothing():
    stop = threading.Event()
    pressed = [False]
    dog = Watchdog(stop, RecordingHands(), esc_down=lambda: pressed[0])
    for now, down in [(0.0, True), (0.1, False), (2.0, True), (2.1, True)]:  # second press 2 s later, then held
        pressed[0] = down
        dog.check_once(now)
    assert not stop.is_set()


def test_watchdog_thread_starts_and_closes():
    stop = threading.Event()
    hands = RecordingHands((5, 5))
    with Watchdog(stop, hands, interval=0.005) as dog:
        hands._pos = (400, 400)
        assert stop.wait(1.0)
    assert dog.reason == "you moved the mouse"


# ---- the pointer -----------------------------------------------------------


def test_pointer_image_is_transparent_with_the_ring_where_promised():
    img, w, h, cx, cy = render("Click here")
    assert img.mode == "RGBA" and img.size == (w * 2, h * 2)
    assert img.getpixel((1, 1))[3] == 0  # see-through corner
    assert img.getpixel((cx * 2, cy * 2))[3] == 255  # the dot in the middle
    plain, w2, _, _, _ = render("")
    assert w2 < w


def test_a_disarmed_watchdog_ignores_the_pointer_but_not_escape():
    stop = threading.Event()
    hands = RecordingHands((0, 0))
    pressed = [False]
    dog = Watchdog(stop, hands, esc_down=lambda: pressed[0])
    dog.disarm()
    hands._pos = (500, 500)
    dog.check_once(0.0)
    assert not stop.is_set()
    dog.arm()  # watches from where the pointer is now
    dog.check_once(0.1)
    assert not stop.is_set()
    dog.disarm()
    for now, down in [(1.0, True), (1.1, False), (1.4, True)]:
        pressed[0] = down
        dog.check_once(now)
    assert stop.is_set() and "Esc" in dog.reason
