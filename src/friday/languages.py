"""Languages: their names, telling Marathi from Hindi, spotting Hinglish, and FRIDAY's own
sentences in them.

Her replies come from the model, which answers in whatever language you use. A few
sentences are FRIDAY's own (asking before the first screenshot, saying she stopped),
and those are here in English, Hindi, Marathi and Hinglish. She speaks as a woman, so the
verbs are feminine (करती हूँ, करते, kar rahi hoon).

Hinglish (Hindi mixed with English) has the code "hinglish". Written in Roman letters, the
way people text in India, it is how she answers when you speak or type it.
"""

from __future__ import annotations

import re

# Languages offered in settings: ISO code -> (English name, its own name). Any other language works
# too: with the language on auto she answers in whatever language you use.
LANGUAGE_NAMES = {
    "en": ("English", "English"), "hi": ("Hindi", "हिन्दी"), "mr": ("Marathi", "मराठी"),
    "gu": ("Gujarati", "ગુજરાતી"), "bn": ("Bengali", "বাংলা"), "pa": ("Punjabi", "ਪੰਜਾਬੀ"),
    "ta": ("Tamil", "தமிழ்"), "te": ("Telugu", "తెలుగు"), "kn": ("Kannada", "ಕನ್ನಡ"),
    "ml": ("Malayalam", "മലയാളം"), "ur": ("Urdu", "اردو"), "ne": ("Nepali", "नेपाली"),
    "es": ("Spanish", "Español"), "fr": ("French", "Français"), "de": ("German", "Deutsch"),
    "it": ("Italian", "Italiano"), "pt": ("Portuguese", "Português"), "nl": ("Dutch", "Nederlands"),
    "ru": ("Russian", "Русский"), "tr": ("Turkish", "Türkçe"), "ar": ("Arabic", "العربية"),
    "ja": ("Japanese", "日本語"), "ko": ("Korean", "한국어"), "zh": ("Chinese", "中文"),
    "id": ("Indonesian", "Bahasa Indonesia"), "vi": ("Vietnamese", "Tiếng Việt"), "th": ("Thai", "ไทย"),
    "hinglish": ("Hinglish", "Hinglish"),  # not an ISO code: Hindi and English mixed, in Roman letters
}
HINGLISH = "hinglish"
LANGUAGES = {code: names[0] for code, names in LANGUAGE_NAMES.items()}


def language_name(code: str) -> str:
    """English name for an ISO code such as hi or pt-BR (or hinglish); "" for auto or unknown."""
    return LANGUAGES.get((code or "").split("-")[0].lower(), "")


def reply_in(code: str) -> str:
    """How to finish "Reply in ..." for a language, with what the model tends to get wrong."""
    code = (code or "").split("-")[0].lower()
    if code == "mr":
        return "Marathi (मराठी), not Hindi"
    if code == HINGLISH:
        return ("Hinglish: Hindi mixed with English, written in Roman letters the way people text in India "
                '(e.g. "Boss, WhatsApp khol rahi hoon.")')
    return language_name(code)


# ---- Marathi or Hindi -----------------------------------------------------------
# Both are written in Devanagari and Whisper often labels Marathi as Hindi. These words and
# endings are common in one and rare in the other, which tells them apart in a short command.
_MARATHI_WORDS = set("""आहे आहेत आहात आणि आणी नाही नाहीत मला मी माझा माझी माझे माझ्या माझ्यासाठी तुला
 तुम्ही तुमचा तुमची तुमचे काय कसं कसा कशी कसे कुठे केव्हा उघड उघडा उघडून उघडं लाव लावा लावून सांग सांगा
 दाखव दाखवा बघ बघा पाठव पाठवा करा करून करायचं करायचे नवीन नको होय पण म्हणून आत्ता इथे तिथे हवामान
 वर ला द्या घे झालं झाले""".split())
_HINDI_WORDS = set("""है हैं था थी थे और नहीं मुझे मैं मेरा मेरी मेरे तुम आप आपका क्या कैसा कैसी कैसे कहाँ कब
 खोलो खोलिए खोल चलाओ चलाइए लगाओ लगाइए बनाओ बनाइए बताओ बताइए दिखाओ दिखाइए भेजो भेजिए करो करिए कीजिए
 नया नई लिए साथ अभी यहाँ वहाँ हाँ पर का की के को में से""".split())
_MARATHI_ENDINGS = ("ची", "चा", "चे", "च्या", "ांना", "ाला", "ाचं", "ायचं")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]+")


def marathi_or_hindi(text: str) -> str:
    """"mr" or "hi" for Devanagari text, by the words it uses; "" when it can't tell."""
    words = _DEVANAGARI.findall(text)
    if not words:
        return ""
    mr = sum(w in _MARATHI_WORDS or (len(w) > 3 and w.endswith(_MARATHI_ENDINGS)) for w in words)
    hi = sum(w in _HINDI_WORDS for w in words)
    return "mr" if mr > hi else "hi" if hi > mr else ""


# ---- Hinglish -----------------------------------------------------------------------
# Hindi words as people type them in Roman letters. Left out: words that are also common
# English or Spanish (the, do, to, me, main, is, par, de, se, so, na, ho, he, hi).
_HINGLISH_WORDS = set("""hai hain tha thi kya kyun kyon kaise kaisa kaisi kab kahan kaha kidhar kitna kitni kitne
 kaun mera meri mere mujhe mujhko mujhse tera teri tere tumhara aapka aapki aapke hamara humara apna apni apne
 kholo khol kholna karo karna karke kardo kar karte karti karta kijiye kariye batao bata batana bataiye dikhao
 dikha chalao chala lagao laga lagana lagado bhejo bhej bhejna banao bana banana likho likh padho sunao suna
 bajao chalu shuru aur nahi nahin haan acha accha achha theek thik yaar yar bhai abhi aaj kal parso subah
 shaam raat baje ek teen chaar paanch wala wali wale thoda jaldi zara sab kuch koi bhi toh hoon hun raha rahi
 rahe chahiye mein ko ka ki ke pe liye lie saath baad pehle phir fir dena dedo lena rakho rakh mat jao jana
 aao gaana gaane naya nayi naye""".split())
# Names and app names: English letters in any language, so they don't make a sentence Hinglish.
_NAMES = set("""friday jarvis notes safari youtube whatsapp chrome mail gmail google spotify finder messages
 calendar photos music maps settings instagram facebook slack zoom teams word excel""".split())
_LATIN = re.compile(r"[A-Za-z']+")


def is_hinglish(text: str) -> bool:
    """Hindi mixed with English: Roman-letter Hindi ("mera WhatsApp kholo"), or Devanagari with
    English words in it ("मेरा phone open करो"). App names and her name don't count."""
    latin = [w.lower() for w in _LATIN.findall(text or "")]
    if _DEVANAGARI.search(text or ""):
        if marathi_or_hindi(text) == "mr":
            return False
        return sum(w not in _NAMES and w not in _HINGLISH_WORDS for w in latin) >= 2
    hits = sum(w in _HINGLISH_WORDS for w in latin)
    return hits >= 2 and hits >= 0.2 * len(latin)


def heard_style(language: str, text: str) -> str:
    """The language to answer in, from what speech-to-text says you spoke and the words it
    wrote: Hindi or English speech that mixes the two is Hinglish."""
    if (language or "").split("-")[0].lower() in {"", "hi", "en", "ur", HINGLISH} and is_hinglish(text):
        return HINGLISH
    return language


def guess_language(text: str) -> str:
    """hinglish, mr, hi or en for one of FRIDAY's own sentences about this request.
    Devanagari that doesn't read as Marathi counts as Hindi; everything else gets English."""
    if is_hinglish(text):
        return HINGLISH
    if not _DEVANAGARI.search(text or ""):
        return "en"
    return marathi_or_hindi(text) or "hi"


# ---- FRIDAY's own sentences -------------------------------------------------------

PHRASES: dict[str, dict[str, str]] = {
    "consent": {
        "en": "To do this I send screenshots of your screen to {who}. Allow that from now on?",
        "hi": "यह करने के लिए मैं आपकी स्क्रीन के स्क्रीनशॉट {who} को भेजती हूँ। क्या आगे से इसकी अनुमति है?",
        "mr": "हे करण्यासाठी मी तुमच्या स्क्रीनचे स्क्रीनशॉट {who} ला पाठवते. यापुढे याची परवानगी आहे का?",
        "hinglish": "Iske liye main aapki screen ke screenshots {who} ko bhejti hoon. Kya aage se iski permission hai?",
    },
    "no_look": {
        "en": "Okay, I won't look at your screen.",
        "hi": "ठीक है, मैं आपकी स्क्रीन नहीं देखूँगी।",
        "mr": "ठीक आहे, मी तुमची स्क्रीन पाहणार नाही.",
        "hinglish": "Theek hai, main aapki screen nahi dekhungi.",
    },
    "user_busy": {
        "en": "You seem to be using the computer, so I'll stop. It's all yours.",
        "hi": "लगता है आप कंप्यूटर चला रहे हैं, इसलिए मैं रुक रही हूँ। अब सब आपके हाथ में है।",
        "mr": "तुम्ही कॉम्प्युटर वापरत आहात असं दिसतंय, म्हणून मी थांबते. आता सगळं तुमच्या हातात.",
        "hinglish": "Lagta hai aap computer use kar rahe ho, toh main ruk rahi hoon. Ab sab aapke haath mein hai.",
    },
    "step_limit": {
        "en": "I've used my {n} steps on this, so I'm stopping here.",
        "hi": "इस काम पर मेरे {n} कदम पूरे हो गए, इसलिए मैं यहीं रुक रही हूँ।",
        "mr": "या कामासाठी माझे {n} टप्पे संपले, म्हणून मी इथेच थांबते.",
        "hinglish": "Is kaam pe mere {n} steps khatam ho gaye, toh main yahin ruk rahi hoon.",
    },
    "lost_brain": {
        "en": "Sorry {title}, I lost my connection to my brain. {error}",
        "hi": "माफ़ कीजिए {title}, मेरा दिमाग़ से संपर्क टूट गया। {error}",
        "mr": "माफ करा {title}, माझ्या मेंदूशी संपर्क तुटला. {error}",
        "hinglish": "Sorry {title}, mere brain se connection toot gaya. {error}",
    },
    # her greeting when she starts: {hello} is one of the three below
    "hello_morning": {"en": "Good morning", "hi": "सुप्रभात", "mr": "सुप्रभात", "hinglish": "Good morning"},
    "hello_afternoon": {"en": "Good afternoon", "hi": "नमस्ते", "mr": "नमस्कार", "hinglish": "Good afternoon"},
    "hello_evening": {"en": "Good evening", "hi": "शुभ संध्या", "mr": "शुभ संध्याकाळ", "hinglish": "Good evening"},
    "greet_1": {
        "en": "{hello}, {title}. {name} online.",
        "hi": "{hello}, {title}। {name} ऑनलाइन है।",
        "mr": "{hello}, {title}. {name} ऑनलाइन आहे.",
        "hinglish": "{hello}, {title}. {name} online hai.",
    },
    "greet_2": {
        "en": "{name} here. What do you need, {title}?",
        "hi": "मैं {name}, हाज़िर हूँ। बताइए {title}, क्या करना है?",
        "mr": "मी {name}, हजर आहे. सांगा {title}, काय करायचं?",
        "hinglish": "{name} haazir hai. Batao {title}, kya karna hai?",
    },
    "greet_3": {
        "en": "{hello}, {title}. All systems ready.",
        "hi": "{hello}, {title}। सारे सिस्टम तैयार हैं।",
        "mr": "{hello}, {title}. सगळ्या सिस्टिम्स तयार आहेत.",
        "hinglish": "{hello}, {title}. Saare systems ready hain.",
    },
    "no_brain": {
        "en": "Sorry {title}, I can't reach my brain right now.",
        "hi": "माफ़ कीजिए {title}, अभी मेरा दिमाग़ से संपर्क नहीं हो पा रहा।",
        "mr": "माफ करा {title}, आत्ता माझ्या मेंदूशी संपर्क होत नाहीये.",
        "hinglish": "Sorry {title}, abhi mere brain se connection nahi ho pa raha.",
    },
    "stopped": {
        "en": "Stopped.",
        "hi": "रुक गई।",
        "mr": "थांबले.",
        "hinglish": "Ruk gayi.",
    },
    "stopped_yours": {
        "en": "Stopped{why}. It's all yours.",
        "hi": "रुक गई{why}। अब सब आपके हाथ में है।",
        "mr": "थांबले{why}. आता सगळं तुमच्या हातात.",
        "hinglish": "Ruk gayi{why}. Ab sab aapke haath mein hai.",
    },
    "you moved the mouse": {
        "en": "you moved the mouse",
        "hi": "आपने माउस हिलाया",
        "mr": "तुम्ही माउस हलवला",
        "hinglish": "aapne mouse hilaya",
    },
    "you typed": {
        "en": "you typed",
        "hi": "आपने टाइप किया",
        "mr": "तुम्ही टाइप केलं",
        "hinglish": "aapne type kiya",
    },
    "paused": {
        "en": "Go ahead. I'll carry on when you're done.",  # not "when you stop": that sounds like Stop
        "hi": "ठीक है, आप कर लीजिए। आपका काम हो जाए तो मैं आगे करूँगी।",  # no रुक or थांब, her stop words
        "mr": "ठीक आहे, तुम्ही करा. तुमचं झालं की मी पुढे करते.",
        "hinglish": "Theek hai, aap kar lo. Aapka ho jaaye toh main aage karungi.",
    },
    "carry_on": {
        "en": "Carrying on.",
        "hi": "आगे कर रही हूँ।",
        "mr": "पुढे करते.",
        "hinglish": "Aage kar rahi hoon.",
    },
    "you pressed Esc twice": {
        "en": "you pressed Esc twice",
        "hi": "आपने दो बार Esc दबाया",
        "mr": "तुम्ही दोनदा Esc दाबलं",
        "hinglish": "aapne do baar Esc dabaya",
    },
    "you said stop": {
        "en": "you said stop",
        "hi": "आपने रुकने को कहा",
        "mr": "तुम्ही थांबायला सांगितलं",
        "hinglish": "aapne rukne ko kaha",
    },
    "click_yes_to_pay": {
        "en": "To spend money, click Yes. Saying no works.",
        "hi": "पैसे ख़र्च करने के लिए Yes पर क्लिक कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "पैसे खर्च करण्यासाठी Yes वर क्लिक करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Paise kharch karne ke liye Yes pe click kijiye. \"Nahi\" bol sakte hain.",
    },
    "type_y_to_pay": {
        "en": "To spend money, type y. Saying no works.",
        "hi": "पैसे ख़र्च करने के लिए y टाइप कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "पैसे खर्च करण्यासाठी y टाइप करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Paise kharch karne ke liye y type kijiye. \"Nahi\" bol sakte hain.",
    },
    "click_risk": {
        "en": "Clicking {what} will {does}. Go ahead?",
        "hi": "{what} पर क्लिक करूँ? ({does})",
        "mr": "{what} वर क्लिक करू का? ({does})",
        "hinglish": "{what} pe click karun? ({does})",
    },
    "money": {
        "en": "This looks like it spends money: {what}. Go ahead?",
        "hi": "इसमें पैसे ख़र्च हो सकते हैं: {what}। आगे बढ़ूँ?",
        "mr": "यात पैसे खर्च होऊ शकतात: {what}. पुढे जाऊ का?",
        "hinglish": "Isme paise kharch ho sakte hain: {what}. Aage badhun?",
    },
    "pay_click": {
        "en": "Click \"{what}\"{amount}? It spends money.",
        "hi": "\"{what}\" पर क्लिक करूँ{amount}? इसमें पैसे ख़र्च होंगे।",
        "mr": "\"{what}\" वर क्लिक करू का{amount}? यात पैसे खर्च होतील.",
        "hinglish": "\"{what}\" pe click karun{amount}? Isme paise kharch honge.",
    },
    "clicks": {
        "en": "(This clicks \"{what}\".)",
        "hi": "(इससे \"{what}\" पर क्लिक होगा।)",
        "mr": "(यामुळे \"{what}\" वर क्लिक होईल.)",
        "hinglish": "(Isse \"{what}\" pe click hoga.)",
    },
    "clicks_money": {
        "en": "(This clicks \"{what}\", which spends money.)",
        "hi": "(इससे \"{what}\" पर क्लिक होगा, जिसमें पैसे ख़र्च होंगे।)",
        "mr": "(यामुळे \"{what}\" वर क्लिक होईल, यात पैसे खर्च होतील.)",
        "hinglish": "(Isse \"{what}\" pe click hoga, isme paise kharch honge.)",
    },
    "ready_to_submit": {
        "en": "It's ready for you to check and submit. I don't press \"{what}\" myself.",
        "hi": "सब तैयार है, आप देखकर ख़ुद सबमिट कीजिए। \"{what}\" मैं ख़ुद नहीं दबाती।",
        "mr": "सगळं तयार आहे, तुम्ही तपासून स्वतः सबमिट करा. \"{what}\" मी स्वतः दाबत नाही.",
        "hinglish": "Sab ready hai, aap check karke khud submit kijiye. \"{what}\" main khud nahi dabati.",
    },
    "added": {
        "en": "Added to what I'm doing: {text}",
        "hi": "काम में जोड़ लिया: {text}",
        "mr": "कामात जोडलं: {text}",
        "hinglish": "Kaam mein add kar liya: {text}",
    },
    "next": {
        "en": "Next, after this: {text}",
        "hi": "इसके बाद: {text}",
        "mr": "यानंतर: {text}",
        "hinglish": "Iske baad: {text}",
    },
    "opening": {
        "en": "Opening {app}.",
        "hi": "{app} खोल रही हूँ।",
        "mr": "{app} उघडत आहे.",
        "hinglish": "{app} khol rahi hoon.",
    },
    "guide_done": {
        "en": "That's it, you did it.",
        "hi": "बस, हो गया। आपने कर लिया।",
        "mr": "झालं, तुम्ही केलंत.",
        "hinglish": "Bas, ho gaya. Aapne kar liya.",
    },
    "guide_wait": {
        "en": "I'll stop showing you here. Ask me again when you're ready.",
        "hi": "मैं यहीं रुक रही हूँ। जब तैयार हों, फिर से पूछिए।",
        "mr": "मी इथेच थांबते. तयार झालात की पुन्हा विचारा.",
        "hinglish": "Main yahin ruk rahi hoon. Ready hon toh phir se poochiye.",
    },
    "wont": {
        "en": "Okay, I won't.",
        "hi": "ठीक है, नहीं करूँगी।",
        "mr": "ठीक आहे, करणार नाही.",
        "hinglish": "Theek hai, nahi karungi.",
    },
    "wont_type": {
        "en": "I won't type that, {why}. Please type it yourself.",
        "hi": "यह मैं टाइप नहीं करूँगी ({why})। कृपया इसे ख़ुद टाइप कीजिए।",
        "mr": "हे मी टाइप करणार नाही ({why}). कृपया हे तुम्हीच टाइप करा.",
        "hinglish": "Yeh main type nahi karungi ({why}). Please ise khud type kijiye.",
    },
}


# ---- yes, no and stop, spoken -------------------------------------------------------------

# Phrases that contain a "no" word but mean yes ("no problem", Marathi "no objection").
_FINE = ("no problem", "no worries", "not a problem", "koi baat nahi", "koi problem nahi", "harkat nahi",
         "कोई बात नहीं", "कोई दिक्कत नहीं", "हरकत नाही", "काही हरकत नाही", "प्रॉब्लेम नाही")
_YES = set("""yes yeah yep yup ya yah sure ok okay okey alright fine correct right confirm confirmed absolutely
definitely certainly go proceed please haan han haa ha hanji haanji ji bilkul thik theek chalo karo kardo
ho hoy hoi chalel nakki bara barr kar tk""".split()) | set("""हाँ हां हा जी हाँजी बिल्कुल बिलकुल ठीक चलो करो
कर हो होय चालेल नक्की बरं बर ओके यस श्योर ज़रूर जरूर ठीका""".split())
_YES_PHRASES = ("go ahead", "do it", "of course", "kar do", "kar dijiye", "kar dijie", "kar de", "theek hai",
                "thik hai", "theek aahe", "thik aahe", "kar na", "कर दो", "कर दीजिए", "कर दे", "ठीक है", "ठीक आहे",
                "कर ना", "हो कर")
_NO = set("""no nope nah not dont don't never cancel stop wait hold nahi nahin nahiin na mat ruko rukiye ruk
bas bus nako naka nahi thamb thamba thaamb thanb thaamba rahne rehne rahu""".split()) | set("""नहीं नही ना मत रुको
रुकिए रुक बस नाही नको नका थांब थांबा राहू रहने रहने कैंसल कॅन्सल स्टॉप नो""".split())
_STOP = set("""stop wait hold pause enough cancel ruko rukiye ruk bas bus thamb thamba thaamb thanb thaamba
abort quit""".split()) | set("""रुको रुकिए रुक बस थांब थांबा स्टॉप कैंसल कॅन्सल""".split())
_WORD = re.compile(r"[\w\u0900-\u0963\u0966-\u097f']+")  # Devanagari letters, not the danda (।)


def _words(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in _WORD.findall(text.replace("’", "'"))]


def yes_or_no(text: str) -> bool | None:
    """Your spoken answer to her question: True (yes), False (no), or None (not an answer).

    A "no" word anywhere wins ("don't do it", "haan, mat karo"), because saying no is always safe."""
    low = " ".join(_words(text))
    if not low:
        return None
    if any(f in low for f in _FINE):
        return True
    words = set(low.split())
    if words & _NO or any(w.startswith(("नही", "nahi", "nahee", "nahin")) for w in words):  # नहीन, naheen
        return False
    if words & _YES or any(p in low for p in _YES_PHRASES):
        return True
    return None


def is_stop(text: str) -> bool:
    """A short "stop" in any of the languages ("stop", "ruko", "bas", "थांब", "wait wait")."""
    words = _words(text)
    return 0 < len(words) <= 4 and any(w in _STOP for w in words)


def phrase(key: str, lang: str = "en", **values) -> str:
    """One of FRIDAY's own sentences in `lang` (en, hi, mr or hinglish; anything else gets English)."""
    texts = PHRASES[key]
    return texts.get((lang or "en").split("-")[0].lower(), texts["en"]).format(**values)
