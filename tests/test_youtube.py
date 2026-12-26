"""Playing something on YouTube, in the browser you name, without clicking on the screen."""

import subprocess

import pytest
from test_journal import assistant

from skipper import actions as actions_module
from skipper import instant
from skipper.youtube import first_video

PAGE = ('{"adSlotRenderer":{"videoId":"adadadadada"}},{"videoRenderer":{"videoId":"Umqb9KENgmk","thumbnail":{"x":1},'
        '"title":{"runs":[{"text":"Tum Hi Ho \\"Aashiqui 2\\" \\u0026 more"}]}}},'
        '{"videoRenderer":{"videoId":"second00000","title":{"runs":[{"text":"Other"}]}}}')


@pytest.mark.parametrize("said, line", [
    ("open the safari and youtube play song from ashique 2 movie", "play song from ashique 2 movie | Safari"),
    ("open safari search youtube and play song from ashique 2 movie", "play song from ashique 2 movie | Safari"),
    ("playsong on safari youtube from ashique 2 search that on youtube", "play song from ashique 2 | Safari"),
    ("play song from ashique 2 movie", "play song from ashique 2 movie"),
    ("play a hindi song by arijit singh", "play hindi song by arijit singh"),
    ("Rohit, open Safari, go to YouTube and play Tum Hi Ho.", "play tum hi ho | Safari"),
    ("open safari and play tum hi ho on youtube", "play tum hi ho | Safari"),
    ("play arijit singh on youtube", "play arijit singh"),
    ("play tum hi ho on youtube in chrome", "play tum hi ho | Google Chrome"),
    ("open youtube and play beauty and a beat", "play beauty and a beat"),
    ("youtube play tum hi ho", "play tum hi ho"),
    ("youtube par tum hi ho chalao", "play tum hi ho"),
    ("Safari kholo aur YouTube par Aashiqui 2 ka gaana bajao", "play aashiqui 2 ka gaana | Safari"),
    ("tum hi ho youtube pe lagao", "play tum hi ho"),
    ("Safari खोल कर YouTube पर गाने चलाओ.", "play गाने | Safari"),
    ("Rohit, Safari, उघडून, YouTube वर गानी लाव.", "play गानी | Safari"),
    ("यूट्यूब पर तुम ही हो बजाओ", "play तुम ही हो"),
])
def test_a_song_to_play(said, line):
    assert instant.match(said).actions == [line] and instant.asks_play(said)


@pytest.mark.parametrize("said", [
    "open safari", "open youtube", "play it on youtube", "play the next video on youtube", "play some music",
    "play the songs from my library", "play a song by arijit singh on spotify",
    "open safari and play tum hi ho on youtube and send it to rahul", "open notes and play tum hi ho on youtube",
    "how do i play videos from youtube offline", "play", "youtube", "search youtube for pav bhaji",
    "open the youtube video i was watching",
])
def test_not_a_song_to_play(said):
    assert not instant.asks_play(said)


def test_the_first_video_not_the_advert():
    assert first_video("tum hi ho", lambda q: PAGE) == ("Umqb9KENgmk", 'Tum Hi Ho "Aashiqui 2" & more')
    assert first_video("x", lambda q: "<html>Before you continue</html>") is None

    def offline(q):
        raise OSError("no network")

    assert first_video("x", offline) is None


@pytest.fixture
def mac(tmp_path, monkeypatch):
    a = assistant(tmp_path)
    a.actions.system = "Darwin"
    ran, opened, said = [], [], []

    def run(argv, **kw):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(actions_module, "_run", run)
    monkeypatch.setattr(actions_module.webbrowser, "open", opened.append)
    monkeypatch.setattr(a, "say", said.append)
    monkeypatch.setattr(a, "opening", lambda *k, **kw: pytest.fail("this needs no screen work"))
    monkeypatch.setattr(a, "_handle_model", lambda *k, **kw: pytest.fail("this needs no model"))
    return a, ran, opened, said


def test_the_whole_request_opens_the_video_in_safari(mac, monkeypatch):
    a, ran, opened, said = mac
    monkeypatch.setattr("skipper.youtube._fetch", lambda q: PAGE)
    a.handle("open the safari and youtube play song from ashique 2 movie")
    assert ["open", "-a", "Safari", "https://www.youtube.com/watch?v=Umqb9KENgmk"] in ran and opened == []
    assert said == ['Opened Tum Hi Ho "Aashiqui 2" & more on YouTube.']


def test_without_a_video_he_opens_the_results_and_says_so(mac, monkeypatch):
    a, ran, opened, said = mac
    monkeypatch.setattr("skipper.youtube._fetch", lambda q: "")
    a.handle("play tum hi ho on youtube")
    assert opened == ["https://www.youtube.com/results?search_query=tum+hi+ho"] and "couldn't pick" in said[0]


def test_only_a_browser_gets_the_address(mac, monkeypatch):
    a, ran, opened, said = mac
    monkeypatch.setattr("skipper.youtube._fetch", lambda q: PAGE)
    a.actions.run("play tum hi ho | Terminal")
    assert opened == ["https://www.youtube.com/watch?v=Umqb9KENgmk"] and not [r for r in ran if r[0] == "open"]


def test_a_long_ramble_is_read_quickly():
    import time

    start = time.monotonic()
    assert not instant.asks_play("open " + "and then " * 300 + "youtube x play y")
    assert not instant.asks_play("youtube par " * 300 + "x")
    assert time.monotonic() - start < 1


def test_the_brain_is_told_that_playing_is_not_copying(tmp_path):
    """On the Mac the brain said "I can't fetch copyrighted songs" and played nothing."""
    from skipper.config import Config
    from skipper.persona import build_system_prompt

    system = build_system_prompt(Config(home=tmp_path), [])
    assert ">> play <song" in system and "never refuse it for copyright" in system
