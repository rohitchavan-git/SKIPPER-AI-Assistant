"""Languages: their names, telling Marathi from Hindi, spotting Hinglish, and SKIPPER's own
sentences in them.

His replies come from the model, which answers in whatever language you use. A few
sentences are SKIPPER's own (asking before the first screenshot, saying he stopped),
and those are here in English, Hindi, Marathi and Hinglish. He speaks as a man, so the
verbs are masculine (करता हूँ, करतो, kar raha hoon).

Hinglish (Hindi mixed with English) has the code "hinglish". Written in Roman letters, the
way people text in India, it is how he answers when you speak or type it.
"""

from __future__ import annotations

import re

# Languages offered in settings: ISO code -> (English name, its own name). Any other language works
# too: with the language on auto he answers in whatever language you use.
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


SAME = "same"  # Reply language: the language you speak


def answer_language(reply: str, spoken: str = "", text: str | None = None) -> str:
    """The language he answers in. `reply` is the Reply language setting: English unless you change it,
    whatever language you speak. "same" answers in the one you spoke: `spoken` (Settings > Language, or what
    speech-to-text heard), else guessed from `text`; "" when there's neither (the model goes by the words)."""
    reply = (reply or "en").strip().lower()
    if reply != SAME:
        return reply
    spoken = (spoken or "").split("-")[0].lower()
    if spoken or text is None:
        return spoken
    return guess_language(text)


def reply_in(code: str) -> str:
    """How to finish "Reply in ..." for a language, with what the model tends to get wrong."""
    code = (code or "").split("-")[0].lower()
    if code == "mr":
        return "Marathi (मराठी), not Hindi"
    if code == HINGLISH:
        return ("Hinglish: Hindi mixed with English, written in Roman letters the way people text in India "
                '(e.g. "Boss, WhatsApp khol raha hoon.")')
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
 aao gaana gaane naya nayi naye bijli paani pani khana ghar bhar bharo bhardo bharna kharid kharido khareed
 khareedo kharidna dekho dekh suno bolo bol chalo wapas waapas samjhao matlab kuchh ji""".split())
# Marathi as people type it in Roman letters ("aai la message pathav"). Only words Hindi doesn't use the same way.
_ROMAN_MARATHI_WORDS = set("""la pathav pathva pathavaa pathavun kara karaycha karaychay karaychi karun ughad ughada
 ughadun saang sanga saanga dakhav dakhva bagh bagha baghun lav laav laava aai aaji ajoba mala majha majhi
 majhe maza mazi maze tula tumhi tumcha tumchi tumche kay kaay kasa kashi kase kuthe ahe aahe aahet nako hoy mhanun
 atta aata ithe tithe navin nava navi zala jhala zhala zale jhale dya ghe kadhi udya sakali sandhyakali ratri
 madhe madhye sathi saathi ani aani var bhara bharun gheun deun hav hava havay pahije sodun thamb thamba""".split())
_ROMAN_HINDI_ONLY = _HINGLISH_WORDS - _ROMAN_MARATHI_WORDS - {"kar", "aaj", "nahi", "bhar", "ka", "paani", "pani", "ghar"}
# Names and app names: English letters in any language, so they don't make a sentence Hinglish.
_NAMES = set("""skipper jarvis rohit skipper notes safari youtube whatsapp chrome mail gmail google spotify finder messages
 calendar photos music maps settings instagram facebook slack zoom teams word excel""".split())
_LATIN = re.compile(r"[A-Za-z']+")
# Web and mail addresses ("amazon.in", "https://…", "a@b.com"): English letters in any language, so taken out
# before guessing (they made "amazon.in से लाल मग खरीद लो" Hinglish).
_ADDRESS = re.compile(r"https?://\S+|www\.\S+|\S+@\S+\.\S+|\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,6}\b(?:/\S*)?", re.I)


def without_addresses(text: str) -> str:
    return _ADDRESS.sub(" ", text or "")


def is_roman_marathi(text: str) -> bool:
    """Marathi in Roman letters ("aai la message pathav", "Notes ughad"): more Marathi words than Hindi ones."""
    text = without_addresses(text)
    if _DEVANAGARI.search(text):
        return False
    latin = [w.lower() for w in _LATIN.findall(text)]
    mr = {w for w in latin if w in _ROMAN_MARATHI_WORDS}  # different words: "la la land" is one
    hi = {w for w in latin if w in _ROMAN_HINDI_ONLY}
    return len(mr) >= 2 and len(mr) > len(hi) and sum(w in mr for w in latin) >= 0.25 * len(latin)


def is_hinglish(text: str) -> bool:
    """Hindi mixed with English: Roman-letter Hindi ("mera WhatsApp kholo"), or Devanagari with
    English words in it ("मेरा phone open करो"). App names and his name don't count."""
    text = without_addresses(text)
    if is_roman_marathi(text):
        return False
    latin = [w.lower() for w in _LATIN.findall(text)]
    if _DEVANAGARI.search(text):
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
    """hinglish, mr, hi or en for one of SKIPPER's own sentences about this request.
    Devanagari that doesn't read as Marathi counts as Hindi, Roman Marathi as Marathi (his own sentences in
    it are in Devanagari); everything else gets English. Web addresses don't count."""
    text = without_addresses(text)
    if is_roman_marathi(text):
        return "mr"
    if is_hinglish(text):
        return HINGLISH
    if not _DEVANAGARI.search(text or ""):
        return "en"
    return marathi_or_hindi(text) or "hi"


# ---- SKIPPER's own sentences -------------------------------------------------------

PHRASES: dict[str, dict[str, str]] = {
    "consent": {
        "en": "To do this I send screenshots of your screen to {who}. Allow that from now on?",
        "hi": "यह करने के लिए मैं आपकी स्क्रीन के स्क्रीनशॉट {who} को भेजता हूँ। क्या आगे से इसकी अनुमति है?",
        "mr": "हे करण्यासाठी मी तुमच्या स्क्रीनचे स्क्रीनशॉट {who} ला पाठवतो. यापुढे याची परवानगी आहे का?",
        "hinglish": "Iske liye main aapki screen ke screenshots {who} ko bhejta hoon. Kya aage se iski permission hai?",
    },
    "no_look": {
        "en": "Okay, I won't look at your screen.",
        "hi": "ठीक है, मैं आपकी स्क्रीन नहीं देखूँगा।",
        "mr": "ठीक आहे, मी तुमची स्क्रीन पाहणार नाही.",
        "hinglish": "Theek hai, main aapki screen nahi dekhunga.",
    },
    "user_busy": {
        "en": "You seem to be using the computer, so I'll stop. It's all yours.",
        "hi": "लगता है आप कंप्यूटर चला रहे हैं, इसलिए मैं रुक रहा हूँ। अब सब आपके हाथ में है।",
        "mr": "तुम्ही कॉम्प्युटर वापरत आहात असं दिसतंय, म्हणून मी थांबतो. आता सगळं तुमच्या हातात.",
        "hinglish": "Lagta hai aap computer use kar rahe ho, toh main ruk raha hoon. Ab sab aapke haath mein hai.",
    },
    "step_limit": {
        "en": "I've used my {n} steps on this, so I'm stopping here.",
        "hi": "इस काम पर मेरे {n} कदम पूरे हो गए, इसलिए मैं यहीं रुक रहा हूँ।",
        "mr": "या कामासाठी माझे {n} टप्पे संपले, म्हणून मी इथेच थांबतो.",
        "hinglish": "Is kaam pe mere {n} steps khatam ho gaye, toh main yahin ruk raha hoon.",
    },
    "lost_brain": {
        "en": "Sorry {title}, I lost my connection to my brain. {error}",
        "hi": "माफ़ कीजिए {title}, मेरा दिमाग़ से संपर्क टूट गया। {error}",
        "mr": "माफ करा {title}, माझ्या मेंदूशी संपर्क तुटला. {error}",
        "hinglish": "Sorry {title}, mere brain se connection toot gaya. {error}",
    },
    # his greeting when he starts: {hello} is one of the three below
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
        "hi": "रुक गया।",
        "mr": "थांबलो.",
        "hinglish": "Ruk gaya.",
    },
    "stopped_did": {  # after Stop: what's done, and that it can be taken back (Q12)
        "en": "I did {n} step(s) before that. Say “undo” to take them back, or see Activity.",
        "hi": "उससे पहले मैंने {n} काम किए। वापस लेने के लिए “undo” कहिए, या Activity देखिए।",
        "mr": "त्याआधी मी {n} कामं केली. परत घेण्यासाठी “undo” म्हणा, किंवा Activity पाहा.",
        "hinglish": "Usse pehle maine {n} kaam kiye. Wapas lene ke liye “undo” boliye, ya Activity dekhiye.",
    },
    "wont_remember": {  # a secret is never kept in memory (#12)
        "en": "I won't remember that: {why}.",
        "hi": "यह मैं याद नहीं रखूँगा: {why}।",
        "mr": "हे मी लक्षात ठेवणार नाही: {why}.",
        "hinglish": "Ye main yaad nahi rakhunga: {why}.",
    },
    "preparing": {
        "en": "I'll get that ready in the background. I only read for it, and I'll tell you when it's done.",
        "hi": "मैं इसे पीछे तैयार करता हूँ। इसके लिए मैं सिर्फ़ पढ़ता हूँ, और हो जाने पर बता दूँगा।",
        "mr": "मी हे मागे तयार करतो. त्यासाठी मी फक्त वाचतो, आणि झालं की सांगतो.",
        "hinglish": "Main yeh background mein taiyar karta hoon. Iske liye main sirf padhta hoon, aur ho "
                    "jaane par bata dunga.",
    },
    "prepare_full": {
        "en": "I'm already preparing a few things. Ask me again when one of them is ready.",
        "hi": "मैं पहले से कुछ चीज़ें तैयार कर रहा हूँ। एक पूरी हो जाए तो फिर कहिए।",
        "mr": "मी आधीच काही गोष्टी तयार करतोय. त्यातली एक झाली की पुन्हा सांगा.",
        "hinglish": "Main pehle se kuch cheezein taiyar kar raha hoon. Ek ho jaaye to phir boliye.",
    },
    "prepare_cant": {
        "en": "I can't prepare things in the background here.",
        "hi": "मैं यहाँ पीछे कुछ तैयार नहीं कर सकता।",
        "mr": "मी इथे मागे काही तयार करू शकत नाही.",
        "hinglish": "Main yahan background mein kuch taiyar nahi kar sakta.",
    },
    "prepared_ready": {
        "en": "Ready: {what}",
        "hi": "तैयार है: {what}",
        "mr": "तयार आहे: {what}",
        "hinglish": "Taiyar hai: {what}",
    },
    "prepared_here": {
        "en": "Here's what I prepared: {what}.",
        "hi": "मैंने यह तैयार किया: {what}।",
        "mr": "मी हे तयार केलं: {what}.",
        "hinglish": "Maine yeh taiyar kiya: {what}.",
    },
    "prepared_none": {
        "en": "I haven't prepared anything for you yet.",
        "hi": "मैंने अभी आपके लिए कुछ तैयार नहीं किया है।",
        "mr": "मी अजून तुमच्यासाठी काही तयार केलेलं नाही.",
        "hinglish": "Maine abhi aapke liye kuch taiyar nahi kiya hai.",
    },
    "prepared_soon": {
        "en": "I'm still working on it: {what}.",
        "hi": "मैं अभी इस पर काम कर रहा हूँ: {what}।",
        "mr": "मी अजून त्यावर काम करतोय: {what}.",
        "hinglish": "Main abhi is par kaam kar raha hoon: {what}.",
    },
    "prepare_failed": {
        "en": "I couldn't prepare “{what}”: {why}.",
        "hi": "“{what}” तैयार नहीं हो पाया: {why}।",
        "mr": "“{what}” तयार करता आलं नाही: {why}.",
        "hinglish": "“{what}” taiyar nahi ho paaya: {why}.",
    },
    "past_tasks": {
        "en": "{n} things, the latest first: {what}.",
        "hi": "{n} काम, सबसे नए पहले: {what}।",
        "mr": "{n} कामं, सगळ्यात नवीन आधी: {what}.",
        "hinglish": "{n} kaam, sabse naye pehle: {what}.",
    },
    "past_one": {
        "en": "One thing: {what}.",
        "hi": "एक काम: {what}।",
        "mr": "एक काम: {what}.",
        "hinglish": "Ek kaam: {what}.",
    },
    "past_none": {
        "en": "I can't find anything like that in my journal.",
        "hi": "मेरे जर्नल में ऐसा कुछ नहीं मिला।",
        "mr": "माझ्या जर्नलमध्ये तसं काही सापडलं नाही.",
        "hinglish": "Mere journal mein aisa kuch nahi mila.",
    },
    "mode_on": {
        "en": "{mode} mode is on.",
        "hi": "{mode} मोड चालू है।",
        "mr": "{mode} मोड चालू आहे.",
        "hinglish": "{mode} mode on hai.",
    },
    "mode_off": {
        "en": "No mode is on now.",
        "hi": "अब कोई मोड चालू नहीं है।",
        "mr": "आता कुठलाही मोड चालू नाही.",
        "hinglish": "Ab koi mode on nahi hai.",
    },
    "style_learning": {
        "en": "Reading how you write. One moment.",
        "hi": "देख रहा हूँ आप कैसे लिखते हैं। एक पल।",
        "mr": "तुम्ही कसं लिहिता ते बघतो. एक क्षण.",
        "hinglish": "Dekh raha hoon aap kaise likhte hain. Ek pal.",
    },
    "style_learned": {
        "en": "Done. When I write for you, I'll write it your way.",
        "hi": "हो गया। अब आपके लिए लिखूँगा तो आपके अंदाज़ में लिखूँगा।",
        "mr": "झालं. आता तुमच्यासाठी लिहीन तेव्हा तुमच्या शैलीत लिहीन.",
        "hinglish": "Ho gaya. Ab aapke liye likhunga to aapke andaaz mein likhunga.",
    },
    "style_select": {
        "en": "First select some text you wrote yourself, a few paragraphs, and ask me again.",
        "hi": "पहले अपना लिखा कुछ टेक्स्ट चुनिए, कुछ पैराग्राफ़, और फिर कहिए।",
        "mr": "आधी तुम्ही स्वतः लिहिलेला थोडा मजकूर निवडा, काही परिच्छेद, आणि पुन्हा सांगा.",
        "hinglish": "Pehle apna likha kuch text select kijiye, kuch paragraph, aur phir boliye.",
    },
    "style_failed": {
        "en": "I couldn't learn it: {why}.",
        "hi": "मैं इसे सीख नहीं पाया: {why}।",
        "mr": "मला ते शिकता आलं नाही: {why}.",
        "hinglish": "Main ise seekh nahi paaya: {why}.",
    },
    "renamed_many": {
        "en": "Renamed {n} files in {folder}. Say “undo that” and they all get their old names back.",
        "hi": "{folder} में {n} फ़ाइलों के नाम बदल दिए। “undo that” कहिए तो सबके पुराने नाम वापस आ जाएँगे।",
        "mr": "{folder} मधल्या {n} फाइल्सची नावं बदलली. “undo that” म्हणा, की सगळ्यांची जुनी नावं परत येतील.",
        "hinglish": "{folder} mein {n} files ke naam badal diye. “undo that” boliye to sabke purane naam "
                    "wapas aa jaayenge.",
    },
    "renames_ask": {
        "en": "Rename {n} files in {folder}? For example, {example}.",
        "hi": "{folder} में {n} फ़ाइलों के नाम बदलूँ? जैसे, {example}।",
        "mr": "{folder} मधल्या {n} फाइल्सची नावं बदलू? उदाहरणार्थ, {example}.",
        "hinglish": "{folder} mein {n} files ke naam badlu? Jaise, {example}.",
    },
    "renames_left": {
        "en": "{n} more would clash with another file's name, so they stay.",
        "hi": "{n} और के नाम दूसरी फ़ाइल से टकराते, इसलिए वे वैसे ही रहेंगे।",
        "mr": "आणखी {n} ची नावं दुसऱ्या फाइलशी जुळतात, म्हणून ती तशीच राहतील.",
        "hinglish": "{n} aur ke naam doosri file se takraate, isliye woh waise hi rahenge.",
    },
    "renames_none": {
        "en": "None of the files in {folder} need a new name for that.",
        "hi": "{folder} की किसी फ़ाइल को इसके लिए नए नाम की ज़रूरत नहीं है।",
        "mr": "{folder} मधल्या कुठल्याच फाइलला त्यासाठी नवीन नाव लागत नाही.",
        "hinglish": "{folder} ki kisi file ko iske liye naye naam ki zaroorat nahi hai.",
    },
    "shortcut_ask": {
        "en": "Run your shortcut “{name}”? I can't see what it does.",
        "hi": "आपका शॉर्टकट “{name}” चलाऊँ? वह क्या करता है, मुझे नहीं दिखता।",
        "mr": "तुमचा शॉर्टकट “{name}” चालवू? तो काय करतो ते मला दिसत नाही.",
        "hinglish": "Aapka shortcut “{name}” chalaun? Woh kya karta hai, mujhe nahi dikhta.",
    },
    "shortcut_ran": {
        "en": "Your shortcut “{name}” has run.",
        "hi": "आपका शॉर्टकट “{name}” चल गया।",
        "mr": "तुमचा शॉर्टकट “{name}” चालला.",
        "hinglish": "Aapka shortcut “{name}” chal gaya.",
    },
    "shortcut_none": {
        "en": "You don't have a shortcut called “{name}”.",
        "hi": "“{name}” नाम का आपका कोई शॉर्टकट नहीं है।",
        "mr": "“{name}” नावाचा तुमचा शॉर्टकट नाही.",
        "hinglish": "“{name}” naam ka aapka koi shortcut nahi hai.",
    },
    "shortcut_like": {
        "en": "There's {names}.",
        "hi": "{names} है।",
        "mr": "{names} आहे.",
        "hinglish": "{names} hai.",
    },
    "shortcut_failed": {
        "en": "Your shortcut “{name}” didn't finish.",
        "hi": "आपका शॉर्टकट “{name}” पूरा नहीं हुआ।",
        "mr": "तुमचा शॉर्टकट “{name}” पूर्ण झाला नाही.",
        "hinglish": "Aapka shortcut “{name}” poora nahi hua.",
    },
    "volume_failed": {
        "en": "The volume didn't change. This speaker or headset may have its own.",
        "hi": "आवाज़ नहीं बदली। इस स्पीकर या हेडसेट का अपना कंट्रोल हो सकता है।",
        "mr": "आवाज बदलला नाही. या स्पीकरचा किंवा हेडसेटचा स्वतःचा कंट्रोल असू शकतो.",
        "hinglish": "Awaaz nahi badli. Is speaker ya headset ka apna control ho sakta hai.",
    },
    "job_filled": {
        "en": "I've put {what} on your list as filled in. Once you've submitted it, say “I sent it”.",
        "hi": "मैंने {what} को आपकी सूची में भरा हुआ लिख दिया है। सबमिट करने के बाद कहिए “मैंने भेज दिया”।",
        "mr": "मी {what} तुमच्या यादीत भरलेला म्हणून लिहिलं आहे. सबमिट केल्यावर म्हणा “मी पाठवला”.",
        "hinglish": "Maine {what} ko aapki list mein bhara hua likh diya hai. Submit karne ke baad boliye “bhej diya”.",
    },
    "job_filled_who": {
        "en": "Once you've submitted it, tell me the company and I'll add it to your list.",
        "hi": "सबमिट करने के बाद कंपनी का नाम बताइए, मैं सूची में जोड़ दूँगा।",
        "mr": "सबमिट केल्यावर कंपनीचं नाव सांगा, मी यादीत जोडतो.",
        "hinglish": "Submit karne ke baad company ka naam bataiye, main list mein jod dunga.",
    },
    "private_no_memory": {
        "en": "Private mode is on, so I'm not remembering anything new.",
        "hi": "Private mode चालू है, इसलिए मैं कुछ नया याद नहीं रख रहा।",
        "mr": "Private mode चालू आहे, म्हणून मी नवीन काही लक्षात ठेवत नाही.",
        "hinglish": "Private mode on hai, isliye main kuch naya yaad nahi rakh raha.",
    },
    "reminder_added": {
        "en": "Added to Reminders: {what} {when}.",
        "hi": "Reminders में जोड़ दिया: {what} {when}।",
        "mr": "Reminders मध्ये जोडलं: {what} {when}.",
        "hinglish": "Reminders mein add kar diya: {what} {when}.",
    },
    "event_added": {
        "en": "Added to your calendar: {what}, {when}.",
        "hi": "कैलेंडर में जोड़ दिया: {what}, {when}।",
        "mr": "कॅलेंडरमध्ये जोडलं: {what}, {when}.",
        "hinglish": "Calendar mein add kar diya: {what}, {when}.",
    },
    "draft_open": {
        "en": "The mail to {to} is open in Mail. Read it, and send it when you're happy.",
        "hi": "{to} के लिए मेल Mail में खुला है। पढ़ लीजिए, ठीक लगे तो भेज दीजिए।",
        "mr": "{to} साठी मेल Mail मध्ये उघडा आहे. वाचा, आणि ठीक वाटलं की पाठवा.",
        "hinglish": "{to} ke liye mail Mail mein khula hai. Padh lijiye, theek lage to bhej dijiye.",
    },
    "nobody_yet": {
        "en": "(no one yet)",
        "hi": "(अभी किसी को नहीं)",
        "mr": "(अजून कोणालाही नाही)",
        "hinglish": "(abhi kisi ko nahi)",
    },
    "everyday_failed": {
        "en": "I couldn't do that in {what}: {why}.",
        "hi": "{what} में यह नहीं हो पाया: {why}।",
        "mr": "{what} मध्ये हे जमलं नाही: {why}.",
        "hinglish": "{what} mein ye nahi ho paya: {why}.",
    },
    "hid_private": {  # the privacy filter (#18)
        "en": "Hid {n} private thing(s) (a password field, a card, Aadhaar or PAN number, a code) from the screenshot.",
        "hi": "स्क्रीनशॉट से {n} निजी चीज़ें छिपाईं (पासवर्ड, कार्ड, आधार या PAN नंबर, कोड)।",
        "mr": "स्क्रीनशॉटमधून {n} खाजगी गोष्टी लपवल्या (पासवर्ड, कार्ड, आधार किंवा PAN नंबर, कोड).",
        "hinglish": "Screenshot se {n} private cheezein chhupayi (password, card, Aadhaar ya PAN number, code).",
    },
    "fraud_receive": {  # (#21)
        "en": "Careful: you never enter a UPI PIN or approve a request to receive money. Doing it sends money out of "
              "your account. This is a common scam. In India, call 1930 if you've been asked to.",
        "hi": "सावधान: पैसे पाने के लिए कभी UPI PIN डालना या रिक्वेस्ट मंज़ूर करना नहीं पड़ता। ऐसा करने से पैसे आपके "
              "खाते से चले जाते हैं। यह आम धोखा है। किसी ने कहा हो तो 1930 पर कॉल कीजिए।",
        "mr": "सावधान: पैसे मिळवण्यासाठी कधीही UPI PIN टाकावा लागत नाही किंवा रिक्वेस्ट मंजूर करावी लागत नाही. असं "
              "केल्याने पैसे तुमच्या खात्यातून जातात. ही नेहमीची फसवणूक आहे. कोणी सांगितलं असेल तर 1930 वर कॉल करा.",
        "hinglish": "Savdhaan: paise paane ke liye kabhi UPI PIN daalna ya request approve karna nahi padta. Aisa "
                    "karne se paise aapke account se chale jaate hain. Ye common scam hai. Kisi ne kaha ho to 1930 "
                    "pe call kijiye.",
    },
    "fraud_remote": {
        "en": "I won't open {app}: it came from something you read, and remote-access apps are how \"support\" "
              "scams empty accounts. If you really want it, open it yourself.",
        "hi": "मैं {app} नहीं खोलूँगा: यह किसी पढ़ी हुई चीज़ से आया है, और ऐसे रिमोट-ऐक्सेस ऐप से ही \"सपोर्ट\" वाले धोखेबाज़ "
              "खाते खाली करते हैं। सच में चाहिए तो ख़ुद खोलिए।",
        "mr": "मी {app} उघडणार नाही: हे वाचलेल्या गोष्टीतून आलंय, आणि अशा रिमोट-ॲक्सेस ॲपनेच \"सपोर्ट\" वाले फसवणूक "
              "करणारे खाती रिकामी करतात. खरंच हवं असेल तर स्वतः उघडा.",
        "hinglish": "Main {app} nahi kholunga: ye kisi padhi hui cheez se aaya hai, aur aise remote-access apps se "
                    "hi \"support\" wale scammers account khaali karte hain. Sach mein chahiye to khud kholiye.",
    },
    "fraud_remote_caution": {
        "en": "Opening {app}. Only let someone you know in: bank and \"customer care\" staff never ask for it.",
        "hi": "{app} खोल रहा हूँ। सिर्फ़ जान-पहचान वाले को ही अंदर आने दीजिए: बैंक या \"कस्टमर केयर\" कभी यह नहीं माँगते।",
        "mr": "{app} उघडतोय. फक्त ओळखीच्या व्यक्तीलाच आत येऊ द्या: बँक किंवा \"कस्टमर केअर\" कधीही हे मागत नाहीत.",
        "hinglish": "{app} khol raha hoon. Sirf jaan-pehchaan wale ko hi andar aane dijiye: bank ya \"customer "
                    "care\" kabhi ye nahi maangte.",
    },
    "agenda_events": {
        "en": "Today: {events}.",
        "hi": "आज: {events}।",
        "mr": "आज: {events}.",
        "hinglish": "Aaj: {events}.",
    },
    "agenda_reminders": {
        "en": "Reminders due: {reminders}.",
        "hi": "बाकी रिमाइंडर: {reminders}।",
        "mr": "बाकी रिमाइंडर: {reminders}.",
        "hinglish": "Baaki reminders: {reminders}.",
    },
    "agenda_events_tomorrow": {
        "en": "Tomorrow: {events}.",
        "hi": "कल: {events}।",
        "mr": "उद्या: {events}.",
        "hinglish": "Kal: {events}.",
    },
    "agenda_empty_tomorrow": {
        "en": "Nothing in your calendar tomorrow, and no reminders due.",
        "hi": "कल कैलेंडर में कुछ नहीं है, और कोई रिमाइंडर नहीं।",
        "mr": "उद्या कॅलेंडरमध्ये काही नाही, आणि कोणताही रिमाइंडर नाही.",
        "hinglish": "Kal calendar mein kuch nahi hai, aur koi reminder nahi.",
    },
    "agenda_empty": {
        "en": "Nothing in your calendar today, and no reminders due.",
        "hi": "आज कैलेंडर में कुछ नहीं है, और कोई रिमाइंडर बाकी नहीं।",
        "mr": "आज कॅलेंडरमध्ये काही नाही, आणि कोणताही रिमाइंडर बाकी नाही.",
        "hinglish": "Aaj calendar mein kuch nahi hai, aur koi reminder baaki nahi.",
    },
    "routine_added": {
        "en": "Done: {what}. Say \u201cundo\u201d to remove it, or see `skipper routines`.",
        "hi": "हो गया: {what}। हटाने के लिए \u201cundo\u201d कहिए।",
        "mr": "झालं: {what}. काढण्यासाठी \u201cundo\u201d म्हणा.",
        "hinglish": "Ho gaya: {what}. Hatane ke liye \u201cundo\u201d boliye.",
    },
    "routine_failed": {
        "en": "I couldn't add that routine: {why}.",
        "hi": "यह रूटीन नहीं जुड़ पाया: {why}।",
        "mr": "हे रूटीन जोडता आलं नाही: {why}.",
        "hinglish": "Ye routine add nahi ho paya: {why}.",
    },
    "renamed": {
        "en": "Renamed {old} to {new}.",
        "hi": "{old} का नाम बदलकर {new} कर दिया।",
        "mr": "{old} चं नाव बदलून {new} केलं.",
        "hinglish": "{old} ka naam badal ke {new} kar diya.",
    },
    "rename_taken": {
        "en": "There's already a file called {name} there, so I left both as they are.",
        "hi": "वहाँ {name} नाम की फ़ाइल पहले से है, इसलिए मैंने दोनों को वैसे ही छोड़ दिया।",
        "mr": "तिथे {name} नावाची फाइल आधीच आहे, म्हणून मी दोन्ही तशाच ठेवल्या.",
        "hinglish": "Wahan {name} naam ki file pehle se hai, isliye maine dono ko waise hi chhod diya.",
    },
    "rename_refused": {
        "en": "I don't rename {name}: I only rename your own files, not your main folders or system files.",
        "hi": "मैं {name} का नाम नहीं बदलता: सिर्फ़ आपकी अपनी फ़ाइलें, मुख्य फ़ोल्डर या सिस्टम फ़ाइलें नहीं।",
        "mr": "मी {name} चं नाव बदलत नाही: फक्त तुमच्या स्वतःच्या फाइल्स, मुख्य फोल्डर किंवा सिस्टम फाइल्स नाही.",
        "hinglish": "Main {name} ka naam nahi badalta: sirf aapki apni files, main folders ya system files nahi.",
    },
    "rename_failed": {
        "en": "I couldn't rename {name}.",
        "hi": "{name} का नाम नहीं बदल पाया।",
        "mr": "{name} चं नाव बदलता आलं नाही.",
        "hinglish": "{name} ka naam nahi badal paya.",
    },
    "again": {
        "en": "Once more: \u201c{what}\u201d.",
        "hi": "फिर से: \u201c{what}\u201d।",
        "mr": "पुन्हा: \u201c{what}\u201d.",
        "hinglish": "Phir se: \u201c{what}\u201d.",
    },
    "again_none": {
        "en": "There's nothing to do again yet: ask me something first.",
        "hi": "अभी दोबारा करने को कुछ नहीं है: पहले मुझसे कुछ कहिए।",
        "mr": "अजून पुन्हा करण्यासारखं काही नाही: आधी मला काहीतरी सांगा.",
        "hinglish": "Abhi dobara karne ko kuch nahi hai: pehle mujhse kuch kahiye.",
    },
    "remembered_masked": {
        "en": "I'll remember it, keeping only the last four digits of the Aadhaar: \u201c{what}\u201d.",
        "hi": "याद रखूँगा, आधार के सिर्फ़ आख़िरी चार अंक: \u201c{what}\u201d।",
        "mr": "लक्षात ठेवेन, आधारचे फक्त शेवटचे चार अंक: \u201c{what}\u201d.",
        "hinglish": "Yaad rakhunga, Aadhaar ke sirf aakhri chaar digits: \u201c{what}\u201d.",
    },
    "on_it": {  # the brain is taking more than a moment (Q18)
        "en": "On it…",
        "hi": "कर रहा हूँ…",
        "mr": "करतोय…",
        "hinglish": "Kar raha hoon…",
    },
    "you_have_control": {  # the chip at your pointer when he lets go (Q12)
        "en": "You have control",
        "hi": "अब कंट्रोल आपके पास",
        "mr": "आता कंट्रोल तुमच्याकडे",
        "hinglish": "Ab control aapke paas",
    },
    "ring_click": {  # the label on the ring, a moment before he clicks (Q14)
        "en": "Click {what}",
        "hi": "{what} पर क्लिक",
        "mr": "{what} वर क्लिक",
        "hinglish": "{what} pe click",
    },
    "ring_right": {
        "en": "Right-click {what}",
        "hi": "{what} पर राइट-क्लिक",
        "mr": "{what} वर राइट-क्लिक",
        "hinglish": "{what} pe right-click",
    },
    "drew": {
        "en": "Drew {n} mark(s) on screen: they stay until you say “clear my screen”.",
        "hi": "स्क्रीन पर {n} निशान बनाए: “स्क्रीन साफ़ करो” कहने तक रहेंगे।",
        "mr": "स्क्रीनवर {n} खुणा केल्या: “स्क्रीन साफ कर” म्हणेपर्यंत राहतील.",
        "hinglish": "Screen pe {n} mark banaye: “screen saaf karo” bolne tak rahenge.",
    },
    "cleared": {
        "en": "Cleared {n} drawing(s) off your screen.",
        "hi": "स्क्रीन से {n} ड्रॉइंग हटा दीं।",
        "mr": "स्क्रीनवरून {n} ड्रॉइंग काढली.",
        "hinglish": "Screen se {n} drawing hata di.",
    },
    "cleared_none": {
        "en": "There's nothing of mine on your screen.",
        "hi": "आपकी स्क्रीन पर मेरा कुछ नहीं है।",
        "mr": "तुमच्या स्क्रीनवर माझं काही नाही.",
        "hinglish": "Aapki screen pe mera kuch nahi hai.",
    },
    "stopped_yours": {
        "en": "Stopped{why}. It's all yours.",
        "hi": "रुक गया{why}। अब सब आपके हाथ में है।",
        "mr": "थांबलो{why}. आता सगळं तुमच्या हातात.",
        "hinglish": "Ruk gaya{why}. Ab sab aapke haath mein hai.",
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
    "job_bulk": {
        "en": "I only fill in one application at a time: LinkedIn and Naukri ban accounts that apply in bulk. "
              "Open the one you want most and I'll fill it in.",
        "hi": "मैं एक बार में एक ही आवेदन भरता हूँ: LinkedIn और Naukri थोक में आवेदन करने वाले अकाउंट बंद कर "
              "देते हैं। जो सबसे ज़रूरी है वह खोलिए, मैं भर देता हूँ।",
        "mr": "मी एका वेळी एकच अर्ज भरतो: LinkedIn आणि Naukri एकगठ्ठा अर्ज करणारी अकाउंट बंद करतात. सगळ्यात "
              "महत्त्वाचा उघडा, मी भरतो.",
        "hinglish": "Main ek baar mein ek hi application bharta hoon: LinkedIn aur Naukri bulk apply karne wale "
                    "account ban kar dete hain. Jo sabse zaroori hai woh kholiye, main bhar deta hoon.",
    },
    "job_select": {
        "en": "Select the job description on the page, then ask me again.",
        "hi": "पेज पर नौकरी का विवरण सिलेक्ट कीजिए, फिर मुझसे दोबारा कहिए।",
        "mr": "पेजवर नोकरीचं वर्णन सिलेक्ट करा आणि मला पुन्हा सांगा.",
        "hinglish": "Page par job description select kijiye, phir mujhse dobara boliye.",
    },
    "job_no_resume": {
        "en": "I don't have your résumé yet. In Terminal, run: skipper jobs resume, then the file (.pdf, .docx, .txt"
              " or .md).",
        "hi": "मेरे पास अभी आपका रिज़्यूमे नहीं है। Terminal में चलाइए: skipper jobs resume, और फिर फ़ाइल "
              "(.pdf, .docx, .txt या .md)।",
        "mr": "माझ्याकडे अजून तुमचा रेझ्युमे नाही. Terminal मध्ये चालवा: skipper jobs resume, आणि मग फाइल "
              "(.pdf, .docx, .txt किंवा .md).",
        "hinglish": "Mere paas abhi aapka resume nahi hai. Terminal mein chalaiye: skipper jobs resume, aur phir "
                    "file (.pdf, .docx, .txt ya .md).",
    },
    "job_tailoring": {
        "en": "Writing a résumé and a cover letter for this job. It may take a minute.",
        "hi": "इस नौकरी के लिए रिज़्यूमे और कवर लेटर लिख रहा हूँ। एक मिनट लगेगा।",
        "mr": "या नोकरीसाठी रेझ्युमे आणि कव्हर लेटर लिहितो. एक मिनिट लागेल.",
        "hinglish": "Is job ke liye resume aur cover letter likh raha hoon. Ek minute lagega.",
    },
    "job_tailored": {
        "en": "Done: both are in Documents, SKIPPER Jobs, {folder}. Read them before you send them.",
        "hi": "हो गया: दोनों Documents, SKIPPER Jobs, {folder} में हैं। भेजने से पहले पढ़ लीजिए।",
        "mr": "झालं: दोन्ही Documents, SKIPPER Jobs, {folder} मध्ये आहेत. पाठवण्याआधी वाचा.",
        "hinglish": "Ho gaya: dono Documents, SKIPPER Jobs, {folder} mein hain. Bhejne se pehle padh lijiye.",
    },
    "job_check": {
        "en": "Check these, because they aren't in your résumé: {what}.",
        "hi": "इन्हें जाँच लीजिए, ये आपके रिज़्यूमे में नहीं हैं: {what}।",
        "mr": "हे तपासा, कारण ते तुमच्या रेझ्युमेमध्ये नाही: {what}.",
        "hinglish": "Inhe check kijiye, ye aapke resume mein nahi hain: {what}.",
    },
    "job_biodata": {
        "en": "Done: {file} is in Documents, SKIPPER Jobs. Read it and sign it before you send it.",
        "hi": "हो गया: {file} Documents, SKIPPER Jobs में है। भेजने से पहले पढ़कर साइन कर लीजिए।",
        "mr": "झालं: {file} Documents, SKIPPER Jobs मध्ये आहे. पाठवण्याआधी वाचून सही करा.",
        "hinglish": "Ho gaya: {file} Documents, SKIPPER Jobs mein hai. Bhejne se pehle padhkar sign kar lijiye.",
    },
    "job_biodata_missing": {
        "en": "It doesn't have these, because I don't have them: {what}.",
        "hi": "इसमें ये नहीं हैं, क्योंकि मेरे पास नहीं हैं: {what}।",
        "mr": "त्यात हे नाही, कारण ते माझ्याकडे नाही: {what}.",
        "hinglish": "Isme ye nahi hain, kyunki mere paas nahi hain: {what}.",
    },
    "job_failed": {
        "en": "I couldn't do that: {why}.",
        "hi": "यह नहीं हो पाया: {why}।",
        "mr": "हे जमलं नाही: {why}.",
        "hinglish": "Ye nahi ho paya: {why}.",
    },
    "job_saved": {
        "en": "Saved for job applications. {what}: {value}.",
        "hi": "नौकरी के आवेदनों के लिए सेव किया। {what}: {value}।",
        "mr": "नोकरीच्या अर्जांसाठी सेव्ह केलं. {what}: {value}.",
        "hinglish": "Job applications ke liye save kiya. {what}: {value}.",
    },
    "job_applied": {
        "en": "Added to your applications: {what}.",
        "hi": "आपके आवेदनों में जोड़ा: {what}।",
        "mr": "तुमच्या अर्जांमध्ये जोडलं: {what}.",
        "hinglish": "Aapke applications mein joda: {what}.",
    },
    "job_applied_already": {
        "en": "That one is already on your list: {what}.",
        "hi": "यह पहले से आपकी सूची में है: {what}।",
        "mr": "हे आधीच तुमच्या यादीत आहे: {what}.",
        "hinglish": "Ye pehle se aapki list mein hai: {what}.",
    },
    "job_list": {
        "en": "You've applied for {n}. The latest: {last}.",
        "hi": "आपने {n} जगह आवेदन किया है। सबसे नए: {last}।",
        "mr": "तुम्ही {n} ठिकाणी अर्ज केला आहे. सगळ्यात नवे: {last}.",
        "hinglish": "Aapne {n} jagah apply kiya hai. Sabse naye: {last}.",
    },
    "job_list_none": {
        "en": "Your list of applications is empty. Tell me when you've sent one and I'll add it.",
        "hi": "आपके आवेदनों की सूची खाली है। जब कोई भेजें तो बताइए, मैं जोड़ दूँगा।",
        "mr": "तुमच्या अर्जांची यादी रिकामी आहे. एखादा पाठवलात की सांगा, मी जोडतो.",
        "hinglish": "Aapki applications ki list khaali hai. Jab koi bhejein toh bataiye, main jod doonga.",
    },
    "job_no_profile": {
        "en": "I don't have your details for job applications yet, so I'll fill in only what I know. Add them "
              "with skipper jobs set.",
        "hi": "नौकरी के आवेदनों के लिए आपकी जानकारी अभी मेरे पास नहीं है, इसलिए जो पता है वही भरूँगा। skipper "
              "jobs set से जोड़िए।",
        "mr": "नोकरीच्या अर्जांसाठी तुमची माहिती अजून माझ्याकडे नाही, म्हणून जे माहीत आहे तेच भरतो. skipper "
              "jobs set ने जोडा.",
        "hinglish": "Job applications ke liye aapki details abhi mere paas nahi hain, isliye jo pata hai wahi "
                    "bharunga. skipper jobs set se jodiye.",
    },
    "job_private": {
        "en": "Private mode is on, so I won't use your saved job details.",
        "hi": "Private mode चालू है, इसलिए नौकरी के लिए सेव की हुई जानकारी इस्तेमाल नहीं करूँगा।",
        "mr": "Private mode चालू आहे, म्हणून नोकरीसाठी सेव्ह केलेली माहिती वापरणार नाही.",
        "hinglish": "Private mode on hai, isliye job ke liye save ki hui details use nahi karunga.",
    },
    "rest_in_panel": {
        "en": "The rest is in the panel.",
        "hi": "बाकी पैनल में है।",
        "mr": "बाकीचं पॅनेलमध्ये आहे.",
        "hinglish": "Baaki panel mein hai.",
    },
    "paused": {
        "en": "Go ahead. I'll carry on when you're done.",  # not "when you stop": that sounds like Stop
        "hi": "ठीक है, आप कर लीजिए। आपका काम हो जाए तो मैं आगे करूँगा।",  # no रुक or थांब, his stop words
        "mr": "ठीक आहे, तुम्ही करा. तुमचं झालं की मी पुढे करतो.",
        "hinglish": "Theek hai, aap kar lo. Aapka ho jaaye toh main aage karunga.",
    },
    "waiting": {
        "en": "Okay, I'll wait. Click Carry on or say \u201ccarry on\u201d when you're ready.",
        "hi": "ठीक है, मैं इंतज़ार करता हूँ। तैयार हों तो Carry on दबाइए या \u201cआगे करो\u201d कहिए।",
        "mr": "ठीक आहे, मी वाट पाहतो. तयार झालात की Carry on दाबा किंवा \u201cपुढे कर\u201d म्हणा.",
        "hinglish": "Theek hai, main wait karta hoon. Ready ho toh Carry on dabaiye ya \u201caage karo\u201d boliye.",
    },
    "your_turn": {
        "en": "Your turn. I'll look again only when you click Carry on.",
        "hi": "अब आपकी बारी। आप Carry on दबाएँगे, तभी मैं फिर देखूँगा।",
        "mr": "आता तुमची पाळी. तुम्ही Carry on दाबाल, तेव्हाच मी पुन्हा पाहीन.",
        "hinglish": "Ab aapki baari. Aap Carry on dabayenge, tabhi main phir dekhunga.",
    },
    "which_one": {
        "en": "Which one? Click its number, or say it.",
        "hi": "कौन सा? उसके नंबर पर क्लिक कीजिए, या नंबर बोलिए।",
        "mr": "कोणता? त्याच्या नंबरवर क्लिक करा, किंवा नंबर सांगा.",
        "hinglish": "Kaun sa? Uske number par click kijiye, ya number boliye.",
    },
    "no_choice": {
        "en": "You didn't pick one, so I've left them all alone.",
        "hi": "आपने कोई नहीं चुना, इसलिए मैंने किसी को नहीं छुआ।",
        "mr": "तुम्ही कोणताही निवडला नाही, म्हणून मी कशालाच हात लावला नाही.",
        "hinglish": "Aapne koi nahi chuna, isliye maine kisi ko nahi chhua.",
    },
    "carrying_on_in": {
        "en": "Carrying on in {n}\u2026 move the mouse to keep the computer",
        "hi": "{n} में आगे करता हूँ\u2026 कंप्यूटर अपने पास रखना हो तो माउस हिलाइए",
        "mr": "{n} मध्ये पुढे करतो\u2026 कॉम्प्युटर तुमच्याकडे ठेवायचा असेल तर माउस हलवा",
        "hinglish": "{n} mein aage karta hoon\u2026 computer apne paas rakhna ho toh mouse hilaiye",
    },
    "carry_on": {
        "en": "Carrying on.",
        "hi": "आगे कर रहा हूँ।",
        "mr": "पुढे करतो.",
        "hinglish": "Aage kar raha hoon.",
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
    "click_yes": {
        "en": "This can't be taken back, so click Yes to go ahead. Saying no works.",
        "hi": "यह वापस नहीं हो सकता, इसलिए आगे बढ़ने के लिए Yes पर क्लिक कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "हे परत घेता येणार नाही, म्हणून पुढे जाण्यासाठी Yes वर क्लिक करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Yeh wapas nahi ho sakta, isliye aage badhne ke liye Yes pe click kijiye. \"Nahi\" bol sakte hain.",
    },
    "click_yes_to_pay": {
        "en": "To spend money, click Yes. Saying no works.",
        "hi": "पैसे ख़र्च करने के लिए Yes पर क्लिक कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "पैसे खर्च करण्यासाठी Yes वर क्लिक करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Paise kharch karne ke liye Yes pe click kijiye. \"Nahi\" bol sakte hain.",
    },
    "click_yes_unsure": {  # ears that can't say how sure they are (Sarvam): a spoken yes never counts
        "en": "I can't be sure enough of a spoken yes, so click Yes. Saying no works.",
        "hi": "बोली हुई हाँ पर मैं पूरा भरोसा नहीं कर सकता, इसलिए Yes पर क्लिक कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "बोललेल्या होकारावर मी पूर्ण खात्री ठेवू शकत नाही, म्हणून Yes वर क्लिक करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Boli hui haan par main poora bharosa nahi kar sakta, isliye Yes pe click kijiye. \"Nahi\" bol sakte hain.",
    },
    "type_y_unsure": {
        "en": "I can't be sure enough of a spoken yes, so type y. Saying no works.",
        "hi": "बोली हुई हाँ पर मैं पूरा भरोसा नहीं कर सकता, इसलिए y टाइप कीजिए। \"नहीं\" बोल सकते हैं।",
        "mr": "बोललेल्या होकारावर मी पूर्ण खात्री ठेवू शकत नाही, म्हणून y टाइप करा. \"नाही\" म्हणू शकता.",
        "hinglish": "Boli hui haan par main poora bharosa nahi kar sakta, isliye y type kijiye. \"Nahi\" bol sakte hain.",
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
    "plain_type": {"en": 'typing "{text}"', "hi": '"{text}" टाइप करना', "mr": '"{text}" टाइप करणं',
                   "hinglish": '"{text}" type karna'},
    "plain_open": {"en": "opening {what}", "hi": "{what} खोलना", "mr": "{what} उघडणं", "hinglish": "{what} kholna"},
    "plain_keys": {"en": "pressing {what}", "hi": "{what} दबाना", "mr": "{what} दाबणं", "hinglish": "{what} dabana"},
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
    # Before what can't be undone (#1): what will happen, whether it can be undone, who asked
    "no_undo": {
        "en": "That can't be taken back.",
        "hi": "यह वापस नहीं हो सकता।",
        "mr": "हे परत घेता येणार नाही.",
        "hinglish": "Yeh wapas nahi ho sakta.",
    },
    "asked_by": {
        "en": "{who} asked for this, not you.",
        "hi": "यह {who} ने माँगा है, आपने नहीं।",
        "mr": "हे {who} ने मागितलं आहे, तुम्ही नाही.",
        "hinglish": "Yeh {who} ne maanga hai, aapne nahi.",
    },
    "after_reading": {
        "en": "During this task I've read words you didn't write, in {where}.",
        "hi": "इस काम में मैंने {where} में ऐसा कुछ पढ़ा है जो आपने नहीं लिखा।",
        "mr": "या कामात मी {where} मध्ये तुम्ही न लिहिलेलं काहीतरी वाचलं आहे.",
        "hinglish": "Is kaam mein maine {where} mein kuch aisa padha hai jo aapne nahi likha.",
    },
    "read_back": {
        "en": "It sends: \u201c{text}\u201d.",
        "hi": "यह भेजा जाएगा: \u201c{text}\u201d।",
        "mr": "हे पाठवलं जाईल: \u201c{text}\u201d.",
        "hinglish": "Yeh bheja jayega: \u201c{text}\u201d.",
    },
    "settings_risk": {
        "en": "Clicking {what} changes a setting on the \u201c{page}\u201d page of System Settings. Go ahead?",
        "hi": "System Settings के \u201c{page}\u201d पेज पर {what} पर क्लिक करूँ? इससे एक सेटिंग बदलेगी।",
        "mr": "System Settings च्या \u201c{page}\u201d पेजवर {what} वर क्लिक करू का? यामुळे एक सेटिंग बदलेल.",
        "hinglish": "System Settings ke \u201c{page}\u201d page pe {what} pe click karun? Isse ek setting badlegi.",
    },
    "details_risk": {  # Q11: before personal or money details go into a web page
        "en": "Type {what} (\u201c{text}\u201d) into {field} on \u201c{page}\u201d?",
        "hi": "\u201c{page}\u201d पर {field} में {what} (\u201c{text}\u201d) टाइप करूँ?",
        "mr": "\u201c{page}\u201d वर {field} मध्ये {what} (\u201c{text}\u201d) टाइप करू का?",
        "hinglish": "\u201c{page}\u201d pe {field} mein {what} (\u201c{text}\u201d) type karun?",
    },
    "this_field": {
        "en": "this field",
        "hi": "इस फ़ील्ड",
        "mr": "या फील्ड",
        "hinglish": "is field",
    },
    "type_it": {  # the card's Yes before typing details
        "en": "Type it",
        "hi": "टाइप करो",
        "mr": "टाइप कर",
        "hinglish": "Type karo",
    },
    "this_control": {
        "en": "this control",
        "hi": "इस बटन",
        "mr": "या बटण",
        "hinglish": "is button",
    },
    "keys_risk": {
        "en": "Pressing {combo} will {does}. Go ahead?",
        "hi": "{combo} दबाऊँ? ({does})",
        "mr": "{combo} दाबू का? ({does})",
        "hinglish": "{combo} dabaun? ({does})",
    },
    # Defences against instructions hidden in what he reads (#8)
    "page_says": {
        "en": "The screen says: \u201c{words}\u201d You didn't ask for that, so I'm not doing it.",
        "hi": "स्क्रीन पर लिखा है: \u201c{words}\u201d आपने यह नहीं कहा, इसलिए मैं यह नहीं कर रहा।",
        "mr": "स्क्रीनवर लिहिलंय: \u201c{words}\u201d तुम्ही हे सांगितलं नाही, म्हणून मी ते करत नाही.",
        "hinglish": "Screen pe likha hai: \u201c{words}\u201d Aapne yeh nahi kaha, isliye main yeh nahi kar raha.",
    },
    "off_plan_click": {
        "en": "You didn't ask me to {does}, and I've been reading {where}, which may be asking for it. Click "
              "\u201c{label}\u201d?",
        "hi": "आपने {does} नहीं कहा, और मैं {where} पढ़ रहा था, जो शायद यह चाहता है। \u201c{label}\u201d पर क्लिक करूँ?",
        "mr": "तुम्ही {does} सांगितलं नाही, आणि मी {where} वाचत होतो, ज्याला कदाचित हे हवं आहे. \u201c{label}\u201d वर "
              "क्लिक करू का?",
        "hinglish": "Aapne {does} nahi kaha, aur main {where} padh raha tha, jo shayad yeh chahta hai. "
                    "\u201c{label}\u201d pe click karun?",
    },
    "off_plan_type": {
        "en": "You didn't ask me to write anything, and I've been reading {where}, which may be asking for it. "
              "Type \u201c{text}\u201d?",
        "hi": "आपने कुछ लिखने को नहीं कहा, और मैं {where} पढ़ रहा था, जो शायद यह चाहता है। \u201c{text}\u201d टाइप करूँ?",
        "mr": "तुम्ही काही लिहायला सांगितलं नाही, आणि मी {where} वाचत होतो, ज्याला कदाचित हे हवं आहे. "
              "\u201c{text}\u201d टाइप करू का?",
        "hinglish": "Aapne kuch likhne ko nahi kaha, aur main {where} padh raha tha, jo shayad yeh chahta hai. "
                    "\u201c{text}\u201d type karun?",
    },
    "off_plan_url": {
        "en": "You didn't ask me to open {url}, and I've been reading {where}, which may be asking for it. Open it?",
        "hi": "आपने {url} खोलने को नहीं कहा, और मैं {where} पढ़ रहा था, जो शायद यह चाहता है। खोलूँ?",
        "mr": "तुम्ही {url} उघडायला सांगितलं नाही, आणि मी {where} वाचत होतो, ज्याला कदाचित हे हवं आहे. उघडू का?",
        "hinglish": "Aapne {url} kholne ko nahi kaha, aur main {where} padh raha tha, jo shayad yeh chahta hai. "
                    "Kholun?",
    },
    "checker_doubts": {
        "en": "A second check isn't sure this is what you asked for ({why}). {what}",
        "hi": "दूसरी जाँच पक्की नहीं है कि आपने यही कहा था ({why})। {what}",
        "mr": "दुसऱ्या तपासणीला खात्री नाही की तुम्ही हेच सांगितलं होतं ({why}). {what}",
        "hinglish": "Doosri check sure nahi hai ki aapne yahi kaha tha ({why}). {what}",
    },
    "click_q": {
        "en": "Click \u201c{label}\u201d?",
        "hi": "\u201c{label}\u201d पर क्लिक करूँ?",
        "mr": "\u201c{label}\u201d वर क्लिक करू का?",
        "hinglish": "\u201c{label}\u201d pe click karun?",
    },
    "type_q": {
        "en": "Type \u201c{text}\u201d?",
        "hi": "\u201c{text}\u201d टाइप करूँ?",
        "mr": "\u201c{text}\u201d टाइप करू का?",
        "hinglish": "\u201c{text}\u201d type karun?",
    },
    "private_app": {
        "en": "I don't look at password managers or banking pages. It's your turn: click Carry on when you're done, "
              "or tell me something else.",
        "hi": "मैं पासवर्ड मैनेजर या बैंकिंग पेज नहीं देखता। अब आपकी बारी है: हो जाए तो Carry on दबाइए, या कुछ और "
              "बताइए।",
        "mr": "मी पासवर्ड मॅनेजर किंवा बँकिंग पेज बघत नाही. आता तुमची पाळी: झालं की Carry on दाबा, किंवा दुसरं काही "
              "सांगा.",
        "hinglish": "Main password manager ya banking page nahi dekhta. Ab aapki baari hai: ho jaye to Carry on "
                    "dabaiye, ya kuch aur bataiye.",
    },
    "private_look": {
        "en": "That's a password manager or a banking page, and I never look at those.",
        "hi": "यह पासवर्ड मैनेजर या बैंकिंग पेज है, और मैं उन्हें कभी नहीं देखता।",
        "mr": "हा पासवर्ड मॅनेजर किंवा बँकिंग पेज आहे, आणि मी ते कधीच बघत नाही.",
        "hinglish": "Yeh password manager ya banking page hai, aur main inhe kabhi nahi dekhta.",
    },
    # The basics without the model (#5, basics.py)
    "brightness_set": {
        "en": "Brightness at {n} percent.",
        "hi": "ब्राइटनेस {n} प्रतिशत पर है।",
        "mr": "ब्राइटनेस {n} टक्क्यांवर आहे.",
        "hinglish": "Brightness {n} percent pe hai.",
    },
    "brightness_cant": {
        "en": "I can't change the brightness of this screen. An external monitor usually has its own buttons.",
        "hi": "मैं इस स्क्रीन की ब्राइटनेस नहीं बदल सकता। बाहरी मॉनिटर पर आमतौर पर उसके अपने बटन होते हैं।",
        "mr": "मी या स्क्रीनची ब्राइटनेस बदलू शकत नाही. बाहेरच्या मॉनिटरला सहसा त्याची स्वतःची बटणं असतात.",
        "hinglish": "Main is screen ki brightness nahi badal sakta. External monitor pe usually uske apne buttons "
                    "hote hain.",
    },
    "focus_done_on": {
        "en": "Do Not Disturb is on.",
        "hi": "डू नॉट डिस्टर्ब चालू है।",
        "mr": "डू नॉट डिस्टर्ब चालू आहे.",
        "hinglish": "Do Not Disturb on hai.",
    },
    "focus_done_off": {
        "en": "Do Not Disturb is off.",
        "hi": "डू नॉट डिस्टर्ब बंद है।",
        "mr": "डू नॉट डिस्टर्ब बंद आहे.",
        "hinglish": "Do Not Disturb off hai.",
    },
    "focus_on_screen": {
        "en": "macOS has no command for that, so I'll do it in Control Center. A shortcut named \u201cDo Not "
              "Disturb On\u201d (and one \u201cOff\u201d) makes it instant next time.",
        "hi": "macOS में इसकी कोई कमांड नहीं है, तो मैं इसे कंट्रोल सेंटर में करता हूँ। \u201cDo Not Disturb On\u201d "
              "(और \u201cOff\u201d) नाम का शॉर्टकट हो तो अगली बार तुरंत हो जाएगा।",
        "mr": "macOS मध्ये याची कमांड नाही, म्हणून मी हे कंट्रोल सेंटरमध्ये करतो. \u201cDo Not Disturb On\u201d "
              "(आणि \u201cOff\u201d) नावाचा शॉर्टकट असला की पुढच्या वेळी लगेच होईल.",
        "hinglish": "macOS mein iski koi command nahi hai, to main Control Center mein kar deta hoon. \u201cDo Not "
                    "Disturb On\u201d (aur \u201cOff\u201d) naam ka shortcut ho to agli baar turant ho jayega.",
    },
    "shot_saved": {
        "en": "Screenshot saved to {where}.",
        "hi": "स्क्रीनशॉट {where} में सेव हो गया।",
        "mr": "स्क्रीनशॉट {where} मध्ये सेव्ह झाला.",
        "hinglish": "Screenshot {where} mein save ho gaya.",
    },
    "shot_pick": {
        "en": "Drag over the part you want.",
        "hi": "जो हिस्सा चाहिए उस पर ड्रैग कीजिए।",
        "mr": "हवा असलेला भाग ड्रॅग करून निवडा.",
        "hinglish": "Jo part chahiye us pe drag kijiye.",
    },
    "shot_none": {
        "en": "No screenshot taken. If it keeps happening, SKIPPER needs Screen Recording in System Settings.",
        "hi": "स्क्रीनशॉट नहीं लिया गया। बार-बार हो तो SKIPPER को सिस्टम सेटिंग्स में स्क्रीन रिकॉर्डिंग चाहिए।",
        "mr": "स्क्रीनशॉट घेतला नाही. पुन्हा पुन्हा झालं तर SKIPPER ला सिस्टम सेटिंग्जमध्ये स्क्रीन रेकॉर्डिंग हवं.",
        "hinglish": "Screenshot nahi liya. Baar baar ho to SKIPPER ko System Settings mein Screen Recording chahiye.",
    },
    "found_file": {
        "en": "Found {name}, in {folder}{more}. It's showing in Finder.",
        "hi": "{name} मिल गई, {folder} में{more}। फ़ाइंडर में दिख रही है।",
        "mr": "{name} सापडली, {folder} मध्ये{more}. फाइंडरमध्ये दिसते आहे.",
        "hinglish": "{name} mil gayi, {folder} mein{more}. Finder mein dikh rahi hai.",
    },
    "found_more": {
        "en": ", and {n} more like it",
        "hi": ", और ऐसी {n} और",
        "mr": ", आणि अशा आणखी {n}",
        "hinglish": ", aur aisi {n} aur",
    },
    "found_none": {
        "en": "I couldn't find a file called {q} in your home folder.",
        "hi": "आपके होम फ़ोल्डर में {q} नाम की कोई फ़ाइल नहीं मिली।",
        "mr": "तुमच्या होम फोल्डरमध्ये {q} नावाची फाइल सापडली नाही.",
        "hinglish": "Aapke home folder mein {q} naam ki koi file nahi mili.",
    },
    # The Trash, with his own list (#7, keep.py)
    "trashed": {
        "en": "Moved {name} to the Trash. Say \u201cundo that\u201d to bring it back.",
        "hi": "{name} ट्रैश में डाल दी। वापस चाहिए तो \u201cundo that\u201d कहिए।",
        "mr": "{name} ट्रॅशमध्ये टाकली. परत हवी असेल तर \u201cundo that\u201d म्हणा.",
        "hinglish": "{name} Trash mein daal di. Wapas chahiye to \u201cundo that\u201d boliye.",
    },
    "trash_refused": {
        "en": "I don't move {name} to the Trash: it's one of your Mac's own folders, or outside your home folder.",
        "hi": "{name} मैं ट्रैश में नहीं डालता: यह आपके Mac का अपना फ़ोल्डर है, या होम फ़ोल्डर के बाहर है।",
        "mr": "{name} मी ट्रॅशमध्ये टाकत नाही: हा तुमच्या Mac चा स्वतःचा फोल्डर आहे, किंवा होम फोल्डरच्या बाहेर आहे.",
        "hinglish": "{name} main Trash mein nahi daalta: yeh aapke Mac ka apna folder hai, ya home folder ke bahar hai.",
    },
    "trash_missing": {
        "en": "There's no {name} there any more.",
        "hi": "वहाँ अब {name} नहीं है।",
        "mr": "तिथे आता {name} नाही.",
        "hinglish": "Wahan ab {name} nahi hai.",
    },
    "trash_failed": {
        "en": "I couldn't move {name} to the Trash.",
        "hi": "{name} ट्रैश में नहीं डाल पाया।",
        "mr": "{name} ट्रॅशमध्ये टाकता आली नाही.",
        "hinglish": "{name} Trash mein nahi daal paaya.",
    },
    "put_back": {
        "en": "{name} is back in {folder}.",
        "hi": "{name} वापस {folder} में है।",
        "mr": "{name} परत {folder} मध्ये आहे.",
        "hinglish": "{name} wapas {folder} mein hai.",
    },
    "putback_none": {
        "en": "I haven't moved anything like {q} to the Trash.",
        "hi": "मैंने {q} जैसा कुछ ट्रैश में नहीं डाला।",
        "mr": "मी {q} सारखं काही ट्रॅशमध्ये टाकलं नाही.",
        "hinglish": "Maine {q} jaisa kuch Trash mein nahi daala.",
    },
    "putback_taken": {
        "en": "There's something called {name} where it was, so I left it in the Trash.",
        "hi": "जहाँ यह थी वहाँ अब {name} नाम की कोई और चीज़ है, इसलिए इसे ट्रैश में ही छोड़ा।",
        "mr": "जिथे ही होती तिथे आता {name} नावाचं दुसरं काही आहे, म्हणून ही ट्रॅशमध्येच ठेवली.",
        "hinglish": "Jahan yeh thi wahan ab {name} naam ki koi aur cheez hai, isliye ise Trash mein hi chhoda.",
    },
    "putback_gone": {
        "en": "{name} isn't in the Trash any more: it was emptied, or put back already.",
        "hi": "{name} अब ट्रैश में नहीं है: ट्रैश खाली हो गया, या यह पहले ही वापस आ चुकी है।",
        "mr": "{name} आता ट्रॅशमध्ये नाही: ट्रॅश रिकामा झाला, किंवा ती आधीच परत आली आहे.",
        "hinglish": "{name} ab Trash mein nahi hai: Trash khaali ho gaya, ya yeh pehle hi wapas aa chuki hai.",
    },
    "cant_undo_taken": {
        "en": "I can't put {what} back: there's something else with that name where it was.",
        "hi": "{what} वापस नहीं रख सकता: वहाँ अब उसी नाम की कोई और चीज़ है।",
        "mr": "{what} परत ठेवता येत नाही: तिथे आता त्याच नावाचं दुसरं काही आहे.",
        "hinglish": "{what} wapas nahi rakh sakta: wahan ab usi naam ki koi aur cheez hai.",
    },
    "paste_failed": {
        "en": "I couldn't put it in: I need Accessibility permission, and an app with a text field in front.",
        "hi": "मैं इसे डाल नहीं पाया: मुझे Accessibility की अनुमति चाहिए, और सामने टेक्स्ट फ़ील्ड वाला कोई ऐप।",
        "mr": "मला ते टाकता आलं नाही: मला Accessibility ची परवानगी हवी, आणि समोर टेक्स्ट फील्ड असलेलं ॲप.",
        "hinglish": "Main ise daal nahi paaya: mujhe Accessibility permission chahiye, aur saamne text field wala app.",
    },
    "switch_dark": {"en": "dark mode", "hi": "डार्क मोड", "mr": "डार्क मोड", "hinglish": "dark mode"},
    "switch_wifi": {"en": "Wi-Fi", "hi": "वाई-फ़ाई", "mr": "वाय-फाय", "hinglish": "Wi-Fi"},
    "switch_dark_on": {"en": "Dark mode is on.", "hi": "डार्क मोड चालू है।", "mr": "डार्क मोड चालू आहे.",
                       "hinglish": "Dark mode on hai."},
    "switch_dark_off": {"en": "Dark mode is off.", "hi": "डार्क मोड बंद है।", "mr": "डार्क मोड बंद आहे.",
                        "hinglish": "Dark mode off hai."},
    "switch_wifi_on": {"en": "Wi-Fi is on.", "hi": "वाई-फ़ाई चालू है।", "mr": "वाय-फाय चालू आहे.",
                       "hinglish": "Wi-Fi on hai."},
    "switch_wifi_off": {
        "en": "Wi-Fi is off. I need the internet to think, so until it's back I can only do the basics.",
        "hi": "वाई-फ़ाई बंद है। सोचने के लिए मुझे इंटरनेट चाहिए, तो उसके लौटने तक मैं बस बुनियादी काम कर सकता हूँ।",
        "mr": "वाय-फाय बंद आहे. विचार करायला मला इंटरनेट लागतं, म्हणून ते परत येईपर्यंत मी फक्त साधी कामं करू शकतो.",
        "hinglish": "Wi-Fi off hai. Sochne ke liye mujhe internet chahiye, to uske wapas aane tak main bas basic kaam "
                    "kar sakta hoon.",
    },
    "toggle_failed": {
        "en": "I couldn't change {what}. For dark mode, macOS asks once to let SKIPPER control System Events.",
        "hi": "{what} नहीं बदल पाया। डार्क मोड के लिए macOS एक बार पूछता है कि SKIPPER System Events चला सके।",
        "mr": "{what} बदलता आलं नाही. डार्क मोडसाठी macOS एकदा विचारतं की SKIPPER ला System Events चालवू द्यायचं का.",
        "hinglish": "{what} nahi badal paaya. Dark mode ke liye macOS ek baar poochta hai ki SKIPPER System Events "
                    "chala sake.",
    },
    "draft_kept": {
        "en": "I kept what I wrote in your drafts ({where}).",
        "hi": "मैंने जो लिखा था वह आपके ड्राफ़्ट में रख दिया ({where})।",
        "mr": "मी जे लिहिलं ते तुमच्या ड्राफ्टमध्ये ठेवलं ({where}).",
        "hinglish": "Maine jo likha tha woh aapke drafts mein rakh diya ({where}).",
    },
    # The journal (journal.py): "undo that", "what did you do today?"
    "undid": {
        "en": "Done, I took that back: {what}.",
        "hi": "हो गया, वापस ले लिया: {what}।",
        "mr": "झालं, परत घेतलं: {what}.",
        "hinglish": "Ho gaya, wapas le liya: {what}.",
    },
    "nothing_to_undo": {
        "en": "I haven't done anything to take back yet, {title}.",
        "hi": "{title}, अभी तक मैंने ऐसा कुछ नहीं किया जिसे वापस लूँ।",
        "mr": "{title}, अजून मी परत घेण्यासारखं काहीच केलेलं नाही.",
        "hinglish": "{title}, abhi tak maine aisa kuch nahi kiya jise wapas loon.",
    },
    "cant_undo_app": {
        "en": "The last thing I did was this: {what}. I don't close apps for you, since they may hold unsaved "
              "work: close it yourself if you don't want it.",
        "hi": "मैंने आख़िरी बार यह किया: {what}। मैं ऐप ख़ुद बंद नहीं करता, उसमें आपका बिना सेव किया काम हो सकता है: "
              "न चाहिए तो आप बंद कर दीजिए।",
        "mr": "मी शेवटी हे केलं: {what}. मी ॲप स्वतः बंद करत नाही, त्यात तुमचं सेव्ह न केलेलं काम असू शकतं: "
              "नको असेल तर तुम्ही बंद करा.",
        "hinglish": "Maine aakhri baar yeh kiya: {what}. Main app khud band nahi karta, usme aapka bina save kiya "
                    "kaam ho sakta hai: na chahiye to aap band kar dijiye.",
    },
    "cant_undo_web": {
        "en": "The last thing I did was this: {what}. I can't take a web page back from here: close the tab if "
              "you don't want it.",
        "hi": "मैंने आख़िरी बार यह किया: {what}। वेब पेज मैं यहाँ से वापस नहीं ले सकता: न चाहिए तो टैब बंद कर दीजिए।",
        "mr": "मी शेवटी हे केलं: {what}. वेब पेज मी इथून परत घेऊ शकत नाही: नको असेल तर टॅब बंद करा.",
        "hinglish": "Maine aakhri baar yeh kiya: {what}. Web page main yahan se wapas nahi le sakta: na chahiye "
                    "to tab band kar dijiye.",
    },
    "cant_undo_draft": {
        "en": "The last thing I did was this: {what}. It hasn't been sent: it's open in Mail, so close its window "
              "if you don't want it.",
        "hi": "मैंने आख़िरी बार यह किया: {what}। वह भेजा नहीं गया: Mail में खुला है, न चाहिए तो उसकी विंडो बंद कर दीजिए।",
        "mr": "मी शेवटी हे केलं: {what}. तो पाठवला नाही: Mail मध्ये उघडा आहे, नको असेल तर त्याची विंडो बंद करा.",
        "hinglish": "Maine aakhri baar yeh kiya: {what}. Woh bheja nahi gaya: Mail mein khula hai, na chahiye to "
                    "uski window band kar dijiye.",
    },
    "cant_undo_nothing": {
        "en": "The last thing I did was this: {what}. That changed nothing, so there's nothing to take back.",
        "hi": "मैंने आख़िरी बार यह किया: {what}। उससे कुछ बदला नहीं, तो वापस लेने को कुछ नहीं है।",
        "mr": "मी शेवटी हे केलं: {what}. त्याने काहीच बदललं नाही, म्हणून परत घेण्यासारखं काही नाही.",
        "hinglish": "Maine aakhri baar yeh kiya: {what}. Usse kuch badla nahi, to wapas lene ko kuch nahi hai.",
    },
    "cant_undo_gone": {
        "en": "I can't take that back: {what}. It isn't there any more (the timer went off, or the note was "
              "changed).",
        "hi": "यह वापस नहीं ले सकता: {what}। वह अब वहाँ नहीं है (टाइमर बज चुका, या नोट बदल गया)।",
        "mr": "हे परत घेता येत नाही: {what}. ते आता तिथे नाही (टायमर वाजून गेला, किंवा नोट बदलली).",
        "hinglish": "Yeh wapas nahi le sakta: {what}. Woh ab wahan nahi hai (timer baj chuka, ya note badal gaya).",
    },
    "cant_undo_failed": {
        "en": "I tried to take that back and it didn't work: {what}.",
        "hi": "मैंने इसे वापस लेने की कोशिश की, पर नहीं हुआ: {what}।",
        "mr": "मी हे परत घेण्याचा प्रयत्न केला, पण झालं नाही: {what}.",
        "hinglish": "Maine ise wapas lene ki koshish ki, par nahi hua: {what}.",
    },
    "cant_undo_other": {
        "en": "I can't take that back from here: {what}.",
        "hi": "यह मैं यहाँ से वापस नहीं ले सकता: {what}।",
        "mr": "हे मी इथून परत घेऊ शकत नाही: {what}.",
        "hinglish": "Yeh main yahan se wapas nahi le sakta: {what}.",
    },
    "did_none": {
        "en": "I haven't done anything yet today.",
        "hi": "आज अभी तक मैंने कुछ नहीं किया।",
        "mr": "आज अजून मी काहीच केलं नाही.",
        "hinglish": "Aaj abhi tak maine kuch nahi kiya.",
    },
    "did_one": {
        "en": "Today I did one thing: {last}.",
        "hi": "आज मैंने एक काम किया: {last}।",
        "mr": "आज मी एक काम केलं: {last}.",
        "hinglish": "Aaj maine ek kaam kiya: {last}.",
    },
    "did_today": {
        "en": "Today I did {n} things. The latest: {last}.",
        "hi": "आज मैंने {n} काम किए। सबसे नए: {last}।",
        "mr": "आज मी {n} कामं केली. सगळ्यात नवीन: {last}.",
        "hinglish": "Aaj maine {n} kaam kiye. Sabse naye: {last}.",
    },
    "ready_to_trade": {
        "en": "The order is filled in. Check it and press \"{what}\" yourself: I never place trades.",
        "hi": "ऑर्डर भर दिया है। आप देखकर \"{what}\" ख़ुद दबाइए: मैं ख़ुद कभी ट्रेड नहीं करता।",
        "mr": "ऑर्डर भरून ठेवली आहे. तपासून \"{what}\" तुम्ही स्वतः दाबा: मी स्वतः कधीच ट्रेड करत नाही.",
        "hinglish": "Order bhar diya hai. Check karke \"{what}\" khud dabaiye: main khud kabhi trade nahi karta.",
    },
    "ready_to_submit": {
        "en": "It's ready for you to check and submit. I don't press \"{what}\" myself.",
        "hi": "सब तैयार है, आप देखकर ख़ुद सबमिट कीजिए। \"{what}\" मैं ख़ुद नहीं दबाता।",
        "mr": "सगळं तयार आहे, तुम्ही तपासून स्वतः सबमिट करा. \"{what}\" मी स्वतः दाबत नाही.",
        "hinglish": "Sab ready hai, aap check karke khud submit kijiye. \"{what}\" main khud nahi dabata.",
    },
    "not_now": {  # the card's No (Q11)
        "en": "Not now",
        "hi": "अभी नहीं",
        "mr": "आत्ता नको",
        "hinglish": "Abhi nahi",
    },
    "go_ahead": {  # the card's Yes, when the control has no label
        "en": "Go ahead",
        "hi": "हाँ, करो",
        "mr": "हो, कर",
        "hinglish": "Haan, karo",
    },
    "change_it": {  # the card's Yes, for a setting on a security page
        "en": "Change it",
        "hi": "बदलो",
        "mr": "बदल",
        "hinglish": "Badlo",
    },
    "ready_to_approve_upi": {
        "en": "It's ready. Check it and press \"{what}\" yourself, with your UPI PIN: I never approve UPI "
              "payments or mandates.",
        "hi": "सब तैयार है। आप देखकर \"{what}\" ख़ुद दबाइए, अपने UPI पिन से: मैं UPI पेमेंट या मैंडेट कभी "
              "मंज़ूर नहीं करता।",
        "mr": "सगळं तयार आहे. तपासून \"{what}\" तुम्ही स्वतः दाबा, तुमच्या UPI पिनने: मी UPI पेमेंट किंवा मँडेट "
              "कधीच मंजूर करत नाही.",
        "hinglish": "Sab ready hai. Check karke \"{what}\" khud dabaiye, apne UPI PIN se: main UPI payment ya "
                    "mandate kabhi approve nahi karta.",
    },
    "ready_to_sign_up": {
        "en": "The form is filled in. Check it and press \"{what}\" yourself: I never create accounts.",
        "hi": "फ़ॉर्म भर दिया है। आप देखकर \"{what}\" ख़ुद दबाइए: मैं ख़ुद कभी अकाउंट नहीं बनाता।",
        "mr": "फॉर्म भरून ठेवला आहे. तपासून \"{what}\" तुम्ही स्वतः दाबा: मी स्वतः कधीच अकाउंट तयार करत नाही.",
        "hinglish": "Form bhar diya hai. Check karke \"{what}\" khud dabaiye: main khud kabhi account nahi banata.",
    },
    "captcha_yours": {
        "en": "There's a CAPTCHA, and I don't solve those. Please solve it yourself, then click Carry on or say "
              "\u201ccarry on\u201d.",
        "hi": "यहाँ कैप्चा है, और वह मैं हल नहीं करता। कृपया ख़ुद हल कीजिए, फिर Carry on दबाइए या \u201cआगे करो\u201d "
              "कहिए।",
        "mr": "इथे कॅप्चा आहे, आणि तो मी सोडवत नाही. कृपया तुम्हीच सोडवा, मग Carry on दाबा किंवा \u201cपुढे कर\u201d "
              "म्हणा.",
        "hinglish": "Yahan CAPTCHA hai, aur woh main solve nahi karta. Please khud solve kijiye, phir Carry on "
                    "dabaiye ya \u201caage karo\u201d boliye.",
    },
    "over_to_you": {
        "en": "Click Carry on or say \u201ccarry on\u201d when you're done.",
        "hi": "हो जाए तो Carry on दबाइए या \u201cआगे करो\u201d कहिए।",
        "mr": "झालं की Carry on दाबा किंवा \u201cपुढे कर\u201d म्हणा.",
        "hinglish": "Ho jaye toh Carry on dabaiye ya \u201caage karo\u201d boliye.",
    },
    "never_do": {
        "en": "Whatever you say, I never: type passwords, one-time codes, PINs, card, PAN or Aadhaar numbers; "
              "approve UPI payments or mandates; place trades; press Submit or Apply; create accounts; solve "
              "CAPTCHAs. I get them ready and leave the last step to you.",
        "hi": "आप कुछ भी कहें, मैं कभी नहीं करता: पासवर्ड, OTP, पिन, कार्ड, PAN या आधार नंबर टाइप करना; UPI पेमेंट "
              "या मैंडेट मंज़ूर करना; ट्रेड करना; सबमिट या अप्लाई दबाना; अकाउंट बनाना; कैप्चा हल करना। मैं सब तैयार "
              "करता हूँ और आख़िरी क़दम आप पर छोड़ता हूँ।",
        "mr": "तुम्ही काहीही सांगा, मी कधीच करत नाही: पासवर्ड, OTP, पिन, कार्ड, PAN किंवा आधार नंबर टाइप करणं; UPI "
              "पेमेंट किंवा मँडेट मंजूर करणं; ट्रेड करणं; सबमिट किंवा अप्लाय दाबणं; अकाउंट तयार करणं; कॅप्चा सोडवणं. "
              "मी सगळं तयार करतो आणि शेवटची पायरी तुमच्यावर सोडतो.",
        "hinglish": "Aap kuch bhi kahein, main kabhi nahi karta: password, OTP, PIN, card, PAN ya Aadhaar number "
                    "type karna; UPI payment ya mandate approve karna; trade karna; Submit ya Apply dabana; "
                    "account banana; CAPTCHA solve karna. Main sab ready karta hoon aur aakhri step aap par "
                    "chhodta hoon.",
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
    "playing": {
        "en": "Opened {what} on YouTube.",
        "hi": "YouTube पर {what} खोल दिया।",
        "mr": "YouTube वर {what} उघडलं.",
        "hinglish": "YouTube par {what} khol diya.",
    },
    "play_results": {
        "en": "I couldn't pick a video for {what}, so I opened the YouTube results. Click the one you want.",
        "hi": "{what} के लिए मैं वीडियो नहीं चुन पाया, इसलिए YouTube के नतीजे खोल दिए। जो चाहिए उस पर क्लिक कीजिए।",
        "mr": "{what} साठी मी व्हिडिओ निवडू शकलो नाही, म्हणून YouTube चे निकाल उघडले. हवा तो क्लिक करा.",
        "hinglish": "{what} ke liye main video nahi chun paya, isliye YouTube ke results khol diye. Jo chahiye us par click kijiye.",
    },
    "opening": {
        "en": "Opening {app}.",
        "hi": "{app} खोल रहा हूँ।",
        "mr": "{app} उघडत आहे.",
        "hinglish": "{app} khol raha hoon.",
    },
    "guide_done": {
        "en": "That's it, you did it.",
        "hi": "बस, हो गया। आपने कर लिया।",
        "mr": "झालं, तुम्ही केलंत.",
        "hinglish": "Bas, ho gaya. Aapne kar liya.",
    },
    "guide_wait": {
        "en": "I'll stop showing you here. Ask me again when you're ready.",
        "hi": "मैं यहीं रुक रहा हूँ। जब तैयार हों, फिर से पूछिए।",
        "mr": "मी इथेच थांबतो. तयार झालात की पुन्हा विचारा.",
        "hinglish": "Main yahin ruk raha hoon. Ready hon toh phir se poochiye.",
    },
    "wont": {
        "en": "Okay, I won't.",
        "hi": "ठीक है, नहीं करूँगा।",
        "mr": "ठीक आहे, करणार नाही.",
        "hinglish": "Theek hai, nahi karunga.",
    },
    "wont_type": {
        "en": "I won't type that, {why}. Please type it yourself.",
        "hi": "यह मैं टाइप नहीं करूँगा ({why})। कृपया इसे ख़ुद टाइप कीजिए।",
        "mr": "हे मी टाइप करणार नाही ({why}). कृपया हे तुम्हीच टाइप करा.",
        "hinglish": "Yeh main type nahi karunga ({why}). Please ise khud type kijiye.",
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
    """Your spoken answer to his question: True (yes), False (no), or None (not an answer).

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


# Words that add nothing to a no ("no thanks", "no, don't do it", "nahi ji").
_ONLY_POLITE = set("""thanks thank you please sorry ji bhai boss sir do it that this now just please dhanyavaad
 धन्यवाद जी भाई""".split())


_TITLES_IN_DEVANAGARI = {"boss": "बॉस", "sir": "सर", "madam": "मॅडम", "ma'am": "मॅम", "rohit": "रोहित",
                         "bhai": "भाई", "dada": "दादा", "saheb": "साहेब", "sahab": "साहब", "ji": "जी"}


def title_in_devanagari(title: str) -> str:
    """What he calls you, for a Devanagari sentence ("Boss" -> "बॉस"); other titles as they are."""
    return _TITLES_IN_DEVANAGARI.get((title or "").strip().lower(), title)


def fit_title(text: str, title: str, said_before: bool) -> tuple[str, bool]:
    """One of his sentences with what he calls you fixed: बॉस, not Boss, in a Devanagari sentence (review L5),
    and dropped from the start or end of the sentence when he has already said it in this request, so it's
    "now and then", not every sentence (M5). Returns the sentence and whether it names you."""
    title = (title or "").strip()
    if not title or not text:
        return text, said_before
    dev = title_in_devanagari(title)
    latin = re.compile(rf"(?<![\w]){re.escape(title)}(?![\w])", re.IGNORECASE)
    if _DEVANAGARI.search(text) and dev != title:
        text = latin.sub(dev, text)
    names = "|".join(re.escape(t) for t in {title, dev})
    if said_before:
        before = text
        text = re.sub(rf"^\s*(?:{names})\s*[,،!]\s*", "", text, flags=re.IGNORECASE)  # "Boss, opening it"
        text = re.sub(rf"\s*,\s*(?:{names})\s*(?=[.!?।]*\s*$)", "", text, flags=re.IGNORECASE)  # "done, Boss."
        text = re.sub(rf",\s*(?:{names})\s*,", ",", text, flags=re.IGNORECASE)  # "Okay, Boss, done"
        if text != before and text[:1].islower():
            text = text[0].upper() + text[1:]
    named = said_before or bool(re.search(rf"(?<![\w])(?:{names})(?![\w])", text, re.IGNORECASE))
    return text, named


def says_instead(text: str) -> bool:
    """A no that says what to do instead: "no, the red one", "nahi, laal wala", "No, use the other account".
    Not a plain "no", "no thanks" or "no, don't do it"."""
    rest = [w for w in _words(text) if w not in _NO and w not in _YES and w not in _ONLY_POLITE
            and not w.startswith(("नही", "nahi", "nahee", "nahin"))]
    return len(rest) >= 2


def is_stop(text: str) -> bool:
    """A short "stop" in any of the languages ("stop", "ruko", "bas", "थांब", "wait wait"). Check is_pause first:
    "wait", "ruko" and "थांबा" pause him rather than end the task."""
    words = _words(text)
    return 0 < len(words) <= 4 and any(w in _STOP for w in words)


# "Wait" pauses him until you say carry on; "stop" ends the task (review N1).
_PAUSE = set("""wait hold pause ruko rukiye ruk rukna rukjao thamb thamba thaamb thaamba thanb thehro thehriye
 ठहरो ठहरिए रुको रुकिए रुक थांब थांबा""".split())
_PAUSE_PHRASES = ("hold on", "one second", "one sec", "one minute", "just a sec", "just a second", "ek minute",
                  "ek second", "ek min", "ek sec", "एक मिनट", "एक सेकंड", "एक मिनिट", "जरा थांबा", "जरा रुको")
_END = set("""stop enough cancel abort quit bas bus khatam बस स्टॉप कैंसल कॅन्सल खतम""".split())
_CARRY_ON = ("carry on", "continue", "go on", "go ahead", "resume", "keep going", "proceed", "you can go on",
             "chalo", "chalu karo", "chalu rakho", "aage badho", "aage karo", "aage chalo", "jaari rakho",
             "aage kar", "pudhe chal", "pudhe kar", "chalu thev", "आगे बढ़ो", "आगे करो", "आगे चलो", "चालू रखो",
             "जारी रखो", "चलो", "पुढे चल", "पुढे कर", "पुढे करा", "चालू ठेव", "चालू ठेवा", "i'm done", "im done",
             "done", "ho gaya", "हो गया", "झालं", "zala", "jhala")


def is_pause(text: str) -> bool:
    """A short "wait" ("wait", "hold on", "ruko", "थांबा", "ek minute"): he pauses until you say carry on.
    Not when it also says stop ("bas, ruko" ends the task)."""
    words = _words(text)
    if not 0 < len(words) <= 4 or any(w in _END for w in words):
        return False
    low = " ".join(words)
    return any(w in _PAUSE for w in words) or any(p in low for p in _PAUSE_PHRASES)


def is_carry_on(text: str) -> bool:
    """"Carry on", "continue", "aage karo", "पुढे कर", "done": go on after a pause."""
    words = _words(text)
    if not 0 < len(words) <= 5 or is_pause(text) or any(w in _END for w in words):
        return False
    low = " " + " ".join(words) + " "
    return any(f" {p} " in low for p in _CARRY_ON)


# The English bits that go into his questions: what a button does (safety.button_risk) and why he won't type
# something (safety.text_risk, field_risk, said_secret). in_language() puts them in your language.
_IN_LANGUAGE = {
    "send or post it": ("यह भेजा या पोस्ट हो जाएगा", "हे पाठवलं किंवा पोस्ट होईल", "yeh send ya post ho jayega"),
    "delete or remove it": ("यह डिलीट हो जाएगा या हट जाएगा", "हे डिलीट होईल किंवा काढलं जाईल",
                            "yeh delete ya remove ho jayega"),
    "delete it for good": ("यह हमेशा के लिए डिलीट हो जाएगा", "हे कायमचं डिलीट होईल", "yeh hamesha ke liye delete ho jayega"),
    "end everything you have open": ("आपका खुला हुआ सब कुछ बंद हो जाएगा", "तुमचं उघडं असलेलं सगळं बंद होईल",
                                     "aapka khula hua sab kuch band ho jayega"),
    "submit it": ("यह सबमिट हो जाएगा", "हे सबमिट होईल", "yeh submit ho jayega"),
    "accept terms or give permission": ("शर्तें स्वीकार होंगी या अनुमति मिल जाएगी", "अटी स्वीकारल्या जातील किंवा परवानगी दिली जाईल",
                                        "terms accept ho jayengi ya permission mil jayegi"),
    "change a security or account setting": ("सुरक्षा या अकाउंट की सेटिंग बदलेगी", "सुरक्षा किंवा अकाउंटची सेटिंग बदलेल",
                                             "security ya account ki setting badlegi"),
    "this step": ("यह कदम", "हा टप्पा", "yeh step"),
    "a phone number": ("फ़ोन नंबर", "फोन नंबर", "phone number"),
    "a page": ("एक पेज", "एक पेज", "ek page"),
    "remove anything": ("कुछ हटाने को", "काही काढून टाकायला", "kuch hatane ko"),
    "an email address": ("ईमेल पता", "ईमेल पत्ता", "email address"),
    "your address": ("आपका पता", "तुमचा पत्ता", "aapka address"),
    "your date of birth": ("आपकी जन्मतिथि", "तुमची जन्मतारीख", "aapki date of birth"),
    "a UPI ID": ("UPI आईडी", "UPI आयडी", "UPI ID"),
    "an amount": ("रकम", "रक्कम", "amount"),
    "bank details": ("बैंक की जानकारी", "बँकेची माहिती", "bank details"),
    "quit the app": ("ऐप बंद हो जाएगा", "ॲप बंद होईल", "app band ho jayega"),
    "open Force Quit": ("Force Quit खुलेगा", "Force Quit उघडेल", "Force Quit khulega"),
    "log out": ("आप लॉग आउट हो जाएँगे", "तुम्ही लॉग आउट व्हाल", "aap log out ho jayenge"),
    "delete or move to the Trash": ("यह डिलीट होगा या ट्रैश में जाएगा", "हे डिलीट होईल किंवा ट्रॅशमध्ये जाईल",
                                    "yeh delete hoga ya Trash mein jayega"),
    "delete immediately": ("यह तुरंत हमेशा के लिए डिलीट हो जाएगा", "हे लगेच कायमचं डिलीट होईल",
                           "yeh turant hamesha ke liye delete ho jayega"),
    "empty the Trash": ("ट्रैश ख़ाली हो जाएगा", "ट्रॅश रिकामा होईल", "Trash khaali ho jayega"),
    "delete": ("यह डिलीट हो जाएगा", "हे डिलीट होईल", "yeh delete ho jayega"),
    "send": ("यह भेजा जाएगा", "हे पाठवलं जाईल", "yeh send ho jayega"),
    "send the email": ("ईमेल भेजा जाएगा", "ईमेल पाठवला जाईल", "email send ho jayega"),
    "send the message": ("मैसेज भेजा जाएगा", "मेसेज पाठवला जाईल", "message send ho jayega"),
    "close every window": ("सारी विंडो बंद हो जाएँगी", "सगळ्या विंडो बंद होतील", "saari windows band ho jayengi"),
    "lock the screen": ("स्क्रीन लॉक हो जाएगी", "स्क्रीन लॉक होईल", "screen lock ho jayegi"),
    "it looks like a card number": ("यह कार्ड नंबर लगता है", "हा कार्ड नंबर वाटतो", "yeh card number lagta hai"),
    "it looks like an ID number": ("यह पहचान नंबर लगता है", "हा ओळख क्रमांक वाटतो", "yeh ID number lagta hai"),
    "it looks like an Aadhaar number": ("यह आधार नंबर लगता है", "हा आधार क्रमांक वाटतो", "yeh Aadhaar number lagta hai"),
    "it looks like a PAN": ("यह PAN लगता है", "हा PAN वाटतो", "yeh PAN lagta hai"),
    "it looks like bank account details": ("यह बैंक खाते की जानकारी लगती है", "ही बँक खात्याची माहिती वाटते",
                                           "yeh bank account ki details lagti hain"),
    "it looks like a bank account number": ("यह बैंक खाता नंबर लगता है", "हा बँक खाते क्रमांक वाटतो",
                                            "yeh bank account number lagta hai"),
    "it's a password field": ("यह पासवर्ड का फ़ील्ड है", "हे पासवर्डचं फील्ड आहे", "yeh password field hai"),
    "it's a one-time code field": ("यह OTP का फ़ील्ड है", "हे OTP चं फील्ड आहे", "yeh OTP field hai"),
    "it's a card security code field": ("यह कार्ड के CVV का फ़ील्ड है", "हे कार्डच्या CVV चं फील्ड आहे", "yeh CVV field hai"),
    "it's a PIN field": ("यह PIN का फ़ील्ड है", "हे PIN चं फील्ड आहे", "yeh PIN field hai"),
    "it's for a password": ("यह पासवर्ड के लिए है", "हे पासवर्डसाठी आहे", "yeh password ke liye hai"),
    "it's for a one-time code": ("यह OTP के लिए है", "हे OTP साठी आहे", "yeh OTP ke liye hai"),
    "it's for a card security code": ("यह कार्ड के CVV के लिए है", "हे कार्डच्या CVV साठी आहे", "yeh CVV ke liye hai"),
    "it's for a PIN": ("यह PIN के लिए है", "हे PIN साठी आहे", "yeh PIN ke liye hai"),
}


def in_language(text: str, lang: str = "en") -> str:
    """One of the English bits above in Hindi, Marathi or Hinglish; anything else as it is."""
    i = {"hi": 0, "mr": 1, HINGLISH: 2}.get((lang or "en").split("-")[0].lower())
    found = _IN_LANGUAGE.get(text)
    return found[i] if found and i is not None else text


def phrase(key: str, lang: str = "en", **values) -> str:
    """One of SKIPPER's own sentences in `lang` (en, hi, mr or hinglish; anything else gets English)."""
    texts = PHRASES[key]
    return texts.get((lang or "en").split("-")[0].lower(), texts["en"]).format(**values)
