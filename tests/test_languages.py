"""Hindi, Marathi and other languages: telling them apart, replying in them, showing them."""

import json

import pytest

from skipper.config import Config
from skipper.languages import (PHRASES, guess_language, heard_style, is_hinglish, language_name, marathi_or_hindi,
                              phrase)
from skipper.listen import find_wake
from skipper.persona import build_system_prompt
from skipper.speech import stt as stt_mod
from skipper.speech.stt import STTError, create_stt, pcm_to_float16k, whisper_language, whisper_prompt
from test_agent import act, live_agent, make, step  # the screen agent's test helpers

# What Whisper wrote for spoken commands (a Hindi voice reading Marathi, so a few words are off).
MARATHI = [
    "Notes उघड आने किराना नावाची नवीन नोंद क्यार कर.",
    "Rohit, आज हवामान कसन आहे.",
    "Rohit, Safari, उघडून, YouTube वर गानी लाव.",
    "माझ्या साथी पाच मेने तांचा ताइमर लाव.",
    "मला आज की महेत्वाची कामन सांग.",
    "मला WhatsApp उघडून आईला मेसेज पाठव",
]
HINDI = [
    "Rohit, Notes खोलो और किराने की सूची वाला नया नोट बनाओ.",
    "Rohit, Safari खोल कर YouTube पर गाने चलाओ.",
    "मेरे लिए पांच मिनत का ताइमर लगाओ.",
    "मुझे WhatsApp खोलकर मम्मी को मैसेज भेजो",
    "Rohit, आज मौसम कैसा है?",
]


@pytest.mark.parametrize("text", MARATHI)
def test_marathi_commands_read_as_marathi(text):
    assert marathi_or_hindi(text) == "mr"


@pytest.mark.parametrize("text", HINDI)
def test_hindi_commands_read_as_hindi(text):
    assert marathi_or_hindi(text) == "hi"


def test_words_both_languages_share_decide_nothing():
    assert marathi_or_hindi("बंद कर दो") == ""
    assert marathi_or_hindi("Rohit open Notes") == ""


def test_guess_language_for_her_own_sentences():
    assert guess_language(MARATHI[1]) == "mr"
    assert guess_language(HINDI[0]) == "hi"
    assert guess_language("नमस्ते") == "hi"  # Devanagari he can't place: Hindi
    assert guess_language("open Notes") == "en" and guess_language("") == "en"


def test_her_own_sentences_exist_in_all_four_languages():
    for key, texts in PHRASES.items():
        assert set(texts) == {"en", "hi", "mr", "hinglish"}, key
    assert phrase("no_look", "hinglish") == "Theek hai, main aapki screen nahi dekhunga."
    assert phrase("stopped_yours", "mr", why=", " + phrase("you moved the mouse", "mr")) == \
        "थांबलो, तुम्ही माउस हलवला. आता सगळं तुमच्या हातात."
    assert phrase("no_look", "ta") == phrase("no_look", "en")  # no Tamil yet: English


def test_language_names():
    assert language_name("mr") == "Marathi" and language_name("pt-BR") == "Portuguese"
    assert language_name("") == "" and language_name("xx") == ""


# Hinglish as Whisper writes it: Devanagari with English words, or Roman letters.
HINGLISH = [
    "Rohit, मेरा WhatsApp open करो, और Mom को message भेजो.",
    "यार Rohit, Notes में एक new note बनाओ, टाइटल ग्रासरीज रखो.",
    "Rohit, mera YouTube kholo aur koi acha song lagao.",
    "Rohit. Mujhe kal subah 7 baje ka alarm laga do.",
    "Rohit yaar, mera laptop ka battery kitna bacha hai?",
    "Safari open karke Google pe cricket score search karo",
]
NOT_HINGLISH = [
    "Rohit, Notes खोलो और किराने की सूची वाला नया note बनाओ.",  # Hindi, one English word
    "Rohit, Safari उघडून YouTube वर गाणी लाव.",  # Marathi with app names
    "open Notes and make a new note",
    "Rohit, play Kal Ho Naa Ho",  # an English request with a Hindi song name
    "abre WhatsApp y manda un mensaje a mamá",
    "buka WhatsApp dan kirim pesan ke ibu",
]


@pytest.mark.parametrize("text", HINGLISH)
def test_hinglish_is_spotted(text):
    assert is_hinglish(text) and guess_language(text) == "hinglish"


@pytest.mark.parametrize("text", NOT_HINGLISH)
def test_other_languages_are_not_hinglish(text):
    assert not is_hinglish(text)


def test_she_answers_hinglish_speech_in_hinglish():
    assert heard_style("hi", HINGLISH[0]) == "hinglish"
    assert heard_style("en", HINGLISH[3]) == "hinglish"
    assert heard_style("hi", NOT_HINGLISH[0]) == "hi"
    assert heard_style("mr", "Rohit, Notes उघड and new note कर please") == "mr"  # Marathi stays Marathi
    assert heard_style("es", NOT_HINGLISH[4]) == "es"


def test_hinglish_is_decoded_in_roman_letters():
    assert whisper_language("hinglish") == "en" and whisper_language("hi") == "hi"
    roman = whisper_prompt("hinglish")
    assert roman.startswith("Rohit.") and "kholo" in roman and not any("\u0900" <= c <= "\u097f" for c in roman)
    assert "open करो" in whisper_prompt("hi")  # Hindi keeps English words in English letters


def test_hinglish_setting_hears_hindi_on_other_engines(tmp_path, monkeypatch):
    monkeypatch.setattr(stt_mod, "mlx_available", lambda: False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert create_stt(Config(home=tmp_path, stt="openai", language="hinglish")).language == "hi"


def test_hey_skipper_in_hindi():
    assert find_wake("arre Rohit, mera WhatsApp kholo", "rohit") == (True, "mera WhatsApp kholo")
    assert find_wake("सुनो रोहित, नोट्स खोलो", "rohit") == (True, "नोट्स खोलो")


def test_screen_sentences_in_hinglish(tmp_path):
    agent, _, said, *_ = make(tmp_path, [], consent=False, answers=[False])
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    agent.run("mera WhatsApp kholo aur Mom ko message bhejo")
    assert said == ["Theek hai, main aapki screen nahi dekhunga."]


# ---- replies in the language you used --------------------------------------------


def test_she_replies_in_the_language_she_heard(tmp_path):
    same = Config(home=tmp_path, reply_language="same")
    auto = build_system_prompt(same, [], now=0)
    assert "Reply in the language the user writes or speaks" in auto
    assert "masculine" in auto and "करता हूँ" in auto and "kar raha hoon" in auto
    assert "(Hinglish), answer the same way" in auto
    heard_mr = build_system_prompt(same, [], now=0, heard="mr")
    assert "They just spoke Marathi: reply in Marathi (मराठी), not Hindi." in heard_mr
    heard_hi = build_system_prompt(same, [], now=0, heard="hi")
    assert "They just spoke Hindi: reply in Hindi." in heard_hi
    fixed = build_system_prompt(Config(home=tmp_path, language="mr", reply_language="same"), [], now=0, heard="hi")
    assert "The user speaks Marathi. Reply in Marathi (मराठी), not Hindi." in fixed  # your setting wins
    heard_mix = build_system_prompt(same, [], now=0, heard="hinglish")
    assert "They just spoke Hinglish: reply in Hinglish: Hindi mixed with English, written in Roman" in heard_mix


def test_the_screen_agent_speaks_your_language_too(tmp_path):
    from skipper.screen.agent import build_system

    assert "language the task is written in" in build_system(Config(home=tmp_path, reply_language="same"), "live")
    assert "Write say and question in Marathi (मराठी), not Hindi." in build_system(
        Config(home=tmp_path, language="mr", reply_language="same"), "live")
    assert "Write say and question in Hinglish:" in build_system(Config(home=tmp_path, language="hinglish", reply_language="same"), "live")


def test_her_screen_sentences_follow_the_task_language(tmp_path):
    agent, _, said, *_ = make(tmp_path, [], consent=False, answers=[False])
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    assert agent.run("Notes उघड आणि नवीन नोंद कर") == "no consent"
    assert said == ["ठीक आहे, मी तुमची स्क्रीन पाहणार नाही."]


def test_the_consent_question_is_asked_in_marathi(tmp_path):
    agent, _, said, _, asked, _ = make(tmp_path, [], consent=False, answers=[False])
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    agent.run("मला आजची कामं दाखव")
    assert asked == ["हे करण्यासाठी मी तुमच्या स्क्रीनचे स्क्रीनशॉट ChatGPT (OpenAI) ला पाठवतो. "
                     "यापुढे याची परवानगी आहे का?"]
    agent2, _, _, _, asked2, _ = make(tmp_path / "en", [], consent=False, answers=[False])
    agent2.run("show my tasks")
    assert "through your ChatGPT plan" in asked2[0]


def test_stopping_is_said_in_hindi(tmp_path):
    agent, said, _ = live_agent(tmp_path, [step("", [act("click", 1, 1)])] * 5, move_on=[1, 2, 3])
    agent.cfg.takeover = "stop"
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    assert agent.run("Notes खोलो और नया नोट बनाओ") == "stopped"
    assert said[-1] == phrase("user_busy", "hi")


def test_waiting_for_you_is_said_in_marathi(tmp_path):
    agent, said, _ = live_agent(tmp_path, [step("", [act("click", 1, 1)])] * 3
                                + [step("", [act("click", 1, 1)], status="done")], move_on=[1, 2, 3])
    agent.resume_after_s, agent.poll_s = 0.02, 0.005
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    assert agent.run("Notes उघड आणि नवीन नोट बनव") == "done"
    assert phrase("paused", "mr") in said and phrase("carry_on", "mr") in said


# ---- hearing it ---------------------------------------------------------------------


def test_the_wake_word_in_hindi_and_marathi():
    assert find_wake("रोहित, नोट्स खोलो", "rohit") == (True, "नोट्स खोलो")
    assert find_wake("अरे रोहित नवीन नोंद कर", "rohit") == (True, "नवीन नोंद कर")
    assert find_wake("Rohit नोट्स उघड", "rohit") == (True, "नोट्स उघड")
    assert find_wake("skipperish", "skipper")[0] is False
    assert find_wake("Rohitash, open Notes", "rohit")[0] is False  # another name that starts the same
    assert find_wake("रोहीत, नोट्स उघड", "rohit") == (True, "नोट्स उघड")  # how Whisper sometimes spells it
    assert find_wake("स्किपर, नोट्स खोलो", "skipper") == (True, "नोट्स खोलो")  # "Skipper" works too, if you choose it


def test_whisper_gets_her_name_and_app_names_to_copy():
    mr = whisper_prompt("mr")
    assert mr.startswith("रोहित, Rohit.") and "WhatsApp" in mr and "आहे" in mr
    assert "खोलो" in whisper_prompt("hi")
    assert whisper_prompt("en", "Jarvis") == "जार्विस, Jarvis. Notes, Safari, YouTube, WhatsApp, Chrome, Mail."
    assert whisper_prompt("", "Karen").startswith("Karen.")  # no Devanagari spelling known


def test_microphone_audio_becomes_16k_floats():
    np = pytest.importorskip("numpy")
    pcm = (np.array([0, 16384, -16384, 32767], dtype=np.int16)).tobytes()
    same = pcm_to_float16k(pcm, 16000)
    assert same.dtype == np.float32 and abs(same[1] - 0.5) < 1e-6
    assert len(pcm_to_float16k(np.zeros(48000, dtype=np.int16).tobytes(), 48000)) == 16000  # 1 s at 48 kHz


def test_auto_speech_to_text_picks_what_is_there(tmp_path, monkeypatch):
    monkeypatch.setattr(stt_mod, "mlx_available", lambda: False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert create_stt(Config(home=tmp_path, stt="auto")).name.startswith("openai:")
    monkeypatch.delenv("OPENAI_API_KEY")

    def no_local(*a, **k):
        raise STTError("no faster-whisper")

    monkeypatch.setattr(stt_mod, "LocalWhisper", no_local)
    with pytest.raises(STTError, match="skipper-ai-assistant\\[voice\\]"):
        create_stt(Config(home=tmp_path, stt="auto"))


def test_auto_prefers_whisper_on_the_mac(tmp_path, monkeypatch):
    made = {}

    class FakeMLX:
        def __init__(self, model, language, name):
            made.update(model=model, language=language, name=name)
            self.name = "mlx:turbo"

    monkeypatch.setattr(stt_mod, "mlx_available", lambda: True)
    monkeypatch.setattr(stt_mod, "MLXWhisper", FakeMLX)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")  # even with a key: free, private, any language
    assert create_stt(Config(home=tmp_path, stt="auto", language="mr")).name == "mlx:turbo"
    assert made == {"model": "", "language": "mr", "name": "Rohit"}
    create_stt(Config(home=tmp_path, stt="mlx:small"))
    assert made["model"] == "small"


# ---- showing it ---------------------------------------------------------------------


def _png_size(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def test_captions_in_devanagari_are_drawn_by_macos():
    from skipper.screen import drawing

    if not drawing.available():
        pytest.skip("needs macOS and PyObjC")
    png, w, h = drawing.caption_png("बॉस, पाच मिनिटांचा टाइमर लावतो.", "Skipper", 600, 5, (255, 43, 179))
    assert _png_size(png) == (w * 2, h * 2) and w <= 600
    long_png, w2, h2 = drawing.caption_png("नवीन नोंद तयार केली आहे. " * 60, "Skipper", 600, 5, (255, 43, 179))
    assert w2 <= 600 and h < h2 < 260  # wrapped, and only the last lines kept
    label, lw, lh, cx, cy = drawing.label_png("येथे क्लिक करा", 30, (255, 43, 179, 255))
    assert _png_size(label) == (lw * 2, lh * 2) and cx == 36 and cy == lh // 2


def test_caption_png_falls_back_to_pillow(monkeypatch):
    from skipper.screen import caption, drawing

    monkeypatch.setattr(drawing, "available", lambda: False)
    png, w, h = caption.render_png("Paris, Boss.", "Skipper")
    assert _png_size(png) == (w * 2, h * 2)
    assert json.dumps({"text": "मराठी"}, ensure_ascii=False)  # captions travel as UTF-8 JSON lines


def test_listening_loads_the_speech_model_while_she_says_hello():
    import threading

    from skipper.cli import _warm_up
    from skipper.console import Console

    loaded = threading.Event()

    class SlowEars:
        def load(self):
            loaded.set()

    _warm_up(SlowEars(), Console("Skipper"))
    assert loaded.wait(2)
    _warm_up(object(), Console("Skipper"))  # engines with nothing to load: nothing happens


# ---- his greeting ------------------------------------------------------------------

def _greeting(tmp_path, language, monkeypatch, hour=19, reply="same"):
    import time as _time

    from skipper.assistant import Assistant
    from skipper.config import Config

    real = _time.localtime
    monkeypatch.setattr(_time, "localtime", lambda *a: _time.struct_time(real()[:3] + (hour,) + real()[4:]))
    a = Assistant.__new__(Assistant)
    a.cfg = Config(home=tmp_path, language=language, reply_language=reply)
    return {a.greeting() for _ in range(60)}


def test_she_greets_you_in_hinglish(tmp_path, monkeypatch):
    said = _greeting(tmp_path, "hinglish", monkeypatch)
    assert said == {"Good evening, Boss. Skipper online hai.", "Skipper haazir hai. Batao Boss, kya karna hai?",
                    "Good evening, Boss. Saare systems ready hain."}


def test_she_greets_you_in_hindi_and_marathi(tmp_path, monkeypatch):
    assert "सुप्रभात, Boss। Skipper ऑनलाइन है।" in _greeting(tmp_path, "hi", monkeypatch, hour=8)
    assert "शुभ संध्याकाळ, Boss. Skipper ऑनलाइन आहे." in _greeting(tmp_path, "mr", monkeypatch)


def test_on_auto_or_another_language_she_greets_in_english(tmp_path, monkeypatch):
    assert "Good afternoon, Boss. Skipper online." in _greeting(tmp_path, "", monkeypatch, hour=14)
    assert "Good evening, Boss. All systems ready." in _greeting(tmp_path, "ta", monkeypatch)


def test_the_speech_model_loads_from_this_mac_without_the_network(monkeypatch, tmp_path):
    import sys
    import types

    from skipper.speech.stt import model_folder

    calls = []

    def snapshot_download(repo, local_files_only=False, **kw):
        calls.append(local_files_only)
        if local_files_only and repo != "cached/model":
            raise FileNotFoundError("not in the cache")
        return f"/cache/{repo}"

    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(snapshot_download=snapshot_download))
    monkeypatch.setattr("skipper.speech.stt.free_space_mb", lambda folder: None)  # don't depend on this disk
    assert model_folder("cached/model") == "/cache/cached/model" and calls == [True]  # no network, no output
    calls.clear()
    assert model_folder("new/model") == "/cache/new/model" and calls == [True, False]  # the first time: download
    calls.clear()
    assert model_folder(str(tmp_path)) == str(tmp_path) and calls == []  # a folder of your own
