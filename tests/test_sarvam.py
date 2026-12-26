"""Sarvam for Hindi and Marathi, on your own key (#19). Sarvam itself is a stand-in here."""

import base64
import json
import threading
import time
from email import message_from_bytes
from types import SimpleNamespace

import httpx
import pytest

from skipper import config
from skipper.app.controller import Controller
from skipper.app.settings import EARS, SETTINGS, VOICE, shown_choice
from skipper.config import Config
from skipper.speech import tts
from skipper.speech.ears import Ears
from skipper.speech.sarvam import SarvamSTT, ears_language, voice_language
from skipper.speech.stt import STTError, create_stt

RATE = 16000


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setattr(config, "keychain_key", lambda env: None)


def fields(request) -> dict:
    """The form's fields, by name (the file as bytes)."""
    raw = b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n" + request.read()
    return {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
            for p in message_from_bytes(raw).get_payload()}


def ears(handler, **kw):
    stt = SarvamSTT(api_key="sk-test", **kw)
    stt.http = httpx.Client(transport=httpx.MockTransport(handler))
    return stt


def answering(text="Safari खोलो", language="hi-IN", seen=None):
    def handler(request):
        if seen is not None:
            seen.append((request, fields(request)))
        return httpx.Response(200, json={"request_id": "r", "transcript": text, "language_code": language})

    return handler


# ---- your voice -------------------------------------------------------------------------


def test_what_is_sent_and_what_comes_back():
    seen = []
    stt = ears(answering("Safari उघड", "mr-IN", seen), who="Rohit")
    assert stt.transcribe(b"\0\0" * RATE, RATE) == "Safari उघड"
    assert stt.last_language == "mr"
    request, form = seen[0]
    assert str(request.url) == "https://api.sarvam.ai/speech-to-text"
    assert request.headers["api-subscription-key"] == "sk-test"
    assert form["model"] == b"saaras:v4" and form["mode"] == b"codemix" and form["language_code"] == b"unknown"
    assert form["file"][:4] == b"RIFF"
    assert "Rohit" in json.loads(form["keyterms"]) and "WhatsApp" in json.loads(form["keyterms"])


@pytest.mark.parametrize("language, code, mode", [
    ("", b"unknown", b"codemix"), ("mr", b"mr-IN", b"codemix"), ("hi", b"hi-IN", b"codemix"),
    ("hinglish", b"hi-IN", b"translit"), ("en", b"en-IN", b"codemix")])
def test_your_language_setting(language, code, mode):
    seen = []
    ears(answering(seen=seen), language=language).transcribe(b"\0\0" * 100, RATE)
    assert seen[0][1]["language_code"] == code and seen[0][1]["mode"] == mode


def test_a_language_it_does_not_know_is_said_not_guessed():
    with pytest.raises(STTError, match="Indian languages"):
        ears_language("es")
    assert ears_language("or") == "od-IN"


def test_a_long_recording_goes_in_parts_it_accepts_and_none_is_lost():
    seen = []
    text = ears(answering("एक", seen=seen)).transcribe(b"\1\0" * RATE * 60, RATE)
    assert text == "एक एक एक"
    sizes = [len(form["file"]) - 44 for _, form in seen]
    assert max(sizes) <= 30 * RATE * 2 and sum(sizes) == 60 * RATE * 2


def test_silence_says_nothing_and_forgets_the_last_language():
    stt = ears(answering())
    stt.transcribe(b"\0\0", RATE)
    stt.http = httpx.Client(transport=httpx.MockTransport(answering("", None)))
    assert stt.transcribe(b"\0\0", RATE) == "" and stt.last_language == ""


@pytest.mark.parametrize("status, code, says", [
    (403, "invalid_api_key_error", "didn't accept your key"), (402, "x", "credit is used up"),
    (429, "insufficient_quota_error", "credit is used up"), (429, "rate_limit_exceeded_error", "too many requests"),
    (500, "internal_server_error", "HTTP 500")])
def test_problems_in_plain_words(status, code, says):
    stt = ears(lambda r: httpx.Response(status, json={"error": {"code": code, "message": "m"}}))
    with pytest.raises(STTError, match=says) as e:
        stt.transcribe(b"\0\0", RATE)
    assert "sk-test" not in str(e.value)


def test_offline_and_a_strange_answer():
    def offline(request):
        raise httpx.ConnectError("no network")

    with pytest.raises(STTError, match="check your connection"):
        ears(offline).transcribe(b"\0\0", RATE)
    for body in (b"<html>", b"[]"):
        with pytest.raises(STTError, match="couldn't read"):
            ears(lambda r, body=body: httpx.Response(200, content=body)).transcribe(b"\0\0", RATE)


def test_only_what_you_finished_saying_is_sent():
    assert ears(answering()).live_ok is False


def test_a_spoken_yes_is_never_sure_enough_but_no_and_stop_count():
    class Mic:
        rate = RATE

    answers, stops, told = [], [], []
    e = Ears(Mic(), ears(answering()), "rohit", on_stop=lambda: stops.append(1), on_redirect=lambda *a: None,
             on_answer=answers.append, on_unsure_yes=lambda: told.append(1))
    sure = e.stt.last_confidence
    e.expect(True)
    assert e.hear("हाँ", "hi", sure) == "refused" and answers == [] and told == [1]  # and you hear what to do
    assert e.hear("नहीं", "hi", sure) == "answer" and answers == [False]
    assert e.hear("stop", "en", sure) == "stop" and stops == [1]


# ---- choosing it ---------------------------------------------------------------------------


def test_it_is_used_only_when_chosen(tmp_path, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk-test")
    assert Config(home=tmp_path).stt == "auto" and Config(home=tmp_path).tts == "screen"
    try:
        assert not isinstance(create_stt(Config(home=tmp_path)), SarvamSTT)
    except STTError:
        pass  # no speech model on this computer: still not Sarvam
    stt = create_stt(Config(home=tmp_path, stt="sarvam", language="mr", wake_word="jarvis"))
    assert isinstance(stt, SarvamSTT) and stt.language == "mr-IN" and stt.who == "Jarvis"


def test_without_a_key_it_says_how_to_add_one(tmp_path):
    with pytest.raises(STTError, match="skipper key set sarvam"):
        create_stt(Config(home=tmp_path, stt="sarvam"))
    with pytest.raises(tts.TTSUnavailable, match="skipper key set sarvam"):
        tts.create_engine(Config(home=tmp_path, tts="sarvam"))


class View:
    def __init__(self):
        self.notes = []

    def note(self, text):
        self.notes.append(text)


def test_changing_it_in_settings_works_from_the_next_request(tmp_path, monkeypatch):
    made, view = [], View()

    def make(cfg):
        made.append(cfg.stt)
        return object()

    c = Controller(Config(home=tmp_path), view, make_assistant=lambda *a: None, make_stt=make)
    c.stt()
    c.update("stt", "sarvam")
    assert "skipper key set sarvam" in view.notes[0]
    c.stt()
    assert made == ["auto", "sarvam"]


def test_switching_back_while_he_listens_sends_nothing_more(tmp_path):
    """He's working with his ears open: the ears must leave Sarvam now, not when this task ends."""
    ready = threading.Event()

    def make(cfg):
        assert ready.wait(5)
        return SimpleNamespace(name=cfg.stt)

    c = Controller(Config(home=tmp_path, stt="sarvam"), View(), make_assistant=lambda *a: None, make_stt=make)
    c._ears = SimpleNamespace(stt="sarvam")
    c.update("stt", "auto")
    assert c._ears.stt is None  # nothing is sent while the one on the Mac loads
    ready.set()
    until = time.monotonic() + 5
    while c._ears.stt is None and time.monotonic() < until:
        time.sleep(0.01)
    assert c._ears.stt.name == "auto"


def test_settings_never_say_on_this_mac_when_your_voice_leaves_it():
    assert EARS in SETTINGS
    assert shown_choice(EARS, "auto") == shown_choice(EARS, "mlx:small") == shown_choice(EARS, "local:base") == "auto"
    assert shown_choice(EARS, "sarvam:saaras:v4") == "sarvam"
    assert shown_choice(EARS, "openai") is None and shown_choice(EARS, "groq") is None
    assert shown_choice(VOICE, "sarvam:ritu") == "sarvam" and shown_choice(VOICE, "openai:ash") == "system"
    assert shown_choice(VOICE, "screen") == "system" and shown_choice(VOICE, "off") is None


# ---- his voice -------------------------------------------------------------------------------


@pytest.mark.parametrize("text, reply, code", [
    ("मी Safari उघडतो आहे.", "", "mr-IN"), ("मैं Safari खोल रहा हूँ।", "", "hi-IN"), ("ठीक", "mr", "mr-IN"),
    ("ठीक", "en", "hi-IN"), ("Boss, WhatsApp khol raha hoon.", "hinglish", "hi-IN"),
    ("I opened Safari.", "en", "en-IN"), ("તમે કેમ છો", "gu", "gu-IN"), ("ଓଡ଼ିଆ", "", "od-IN"),
    ("Abrí Safari.", "es", ""), ("Привет", "ru", ""), ("نمستے", "ur", ""), ("ठीक छ", "ne", "")])
def test_each_sentence_is_spoken_in_its_language(text, reply, code):
    assert voice_language(text, reply) == code


@pytest.fixture
def voice(tmp_path, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk-test")
    monkeypatch.setattr(tts, "wav_player", lambda: (["player"], {}))

    class Mac:
        def __init__(self, *a):
            pass

        def prepare(self, text):
            return ("mac", text)

    monkeypatch.setattr(tts, "SystemVoice", Mac)

    def build(handler, spec="sarvam", **kw):
        said = []
        engine = tts.create_engine(Config(home=tmp_path, tts=spec, **kw), on_error=said.append)
        engine.primary.http = httpx.Client(transport=httpx.MockTransport(handler))
        return engine, said

    return build


def test_his_voice_request_and_audio(voice):
    seen = []

    def handler(request):
        seen.append((str(request.url), json.loads(request.content), request.headers["api-subscription-key"]))
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFFsound").decode()]})

    engine, _ = voice(handler, voice="Rishi")  # a Mac voice's name isn't a Sarvam speaker
    clip = engine.prepare("मी उघडतो आहे.")
    assert clip.cleanup.read_bytes() == b"RIFFsound"
    clip.discard()
    url, body, key = seen[0]
    assert url == "https://api.sarvam.ai/text-to-speech" and key == "sk-test"
    assert (body["language_code"], body["model"], body["speaker"]) == ("mr-IN", "bulbul:v3", "shubh")
    assert voice(handler, "sarvam:Ritu")[0].primary.voice == "ritu"


def test_the_system_voice_takes_over(voice):
    engine, said = voice(lambda r: httpx.Response(402, json={}))
    assert engine.prepare("नमस्ते") == ("mac", "नमस्ते")
    assert "credit is used up" in said[0] and "system voice" in said[0]
    engine, _ = voice(lambda r: pytest.fail("Russian isn't sent"))
    assert engine.prepare("Привет") == ("mac", "Привет")
