from __future__ import annotations

import re

LOCALES = {
    "Hindi": "hi-IN", "English": "en-IN", "Tamil": "ta-IN", "Telugu": "te-IN", "Kannada": "kn-IN",
    "Malayalam": "ml-IN", "Marathi": "mr-IN", "Gujarati": "gu-IN", "Bengali": "bn-IN", "Odia": "or-IN",
    "Assamese": "as-IN",
}

_SCRIPTS = [
    ("Devanagari", 0x0900, 0x097F), ("Bengali", 0x0980, 0x09FF), ("Gurmukhi", 0x0A00, 0x0A7F),
    ("Gujarati", 0x0A80, 0x0AFF), ("Odia", 0x0B00, 0x0B7F), ("Tamil", 0x0B80, 0x0BFF),
    ("Telugu", 0x0C00, 0x0C7F), ("Kannada", 0x0C80, 0x0CFF), ("Malayalam", 0x0D00, 0x0D7F),
]
_SCRIPT_TO_LANG = {"Gujarati": "Gujarati", "Odia": "Odia", "Tamil": "Tamil", "Telugu": "Telugu",
                   "Kannada": "Kannada", "Malayalam": "Malayalam"}

ENGLISH_WORDS = set("""i we you he she it they me my our your the a an is are was were be been am do does did
have has had will would can could should please send give want need yes no okay ok fine sure thanks thank
order orders pieces piece bottles bottle of and or but for with this that these those to from in on at what
how many much stock price rate cost total confirm cancel change make it more less not don't dont call later
speak talk english hindi sorry hello hi good morning evening afternoon right now today tomorrow also only
just same last time instead about available whats what's let's lets go ahead put down take""".split())

HINGLISH_MARKERS = set("""haan han ha ji nahi nahin hai hain kar karo kardo kijiye dijiye de do dena bhej bhejo
bhejna bhejiye wala wali ka ke ki ko mein se aur bhi abhi theek thik accha acha achha kitna kitne kya kyun
pichhli pichli baar bas chahiye lena lelo rakh rakho dekh dekho bolo boliye sahi""".split())

AFFIRM = ["haan", "han", "haa", "ha ji", "haan ji", "ji haan", "ji", "yes", "yeah", "yep", "ok", "okay", "okey",
          "theek hai", "thik hai", "theek", "thik", "confirm", "confirmed", "kar do", "kardo", "kar dijiye",
          "bhej do", "bhej dijiye", "place", "done", "sure", "chalega", "sahi hai", "correct", "right", "go ahead",
          "हाँ", "हां", "जी", "ठीक", "कर दो", "कर दीजिए", "भेज दो", "चलेगा", "सही",
          "sari", "seri", "aamam", "aama", "ama", "சரி", "ஆமா", "ஆமாம்", "avunu", "sare", "సరే", "అవును",
          "houdu", "howdu", "ಹೌದು", "ಸರಿ", "hoy", "ho", "होय", "हो", "barobar", "ha", "હા", "બરાબર",
          "hya", "hyan", "thik ache", "হ্যাঁ", "ঠিক", "ହଁ", "ଠିକ", "হয়", "athe", "അതെ", "ശരി", "sheri"]
NEGATE = ["nahi", "nahin", "nai", "no", "not", "don't", "dont", "mat", "ruko", "ruk", "wait", "cancel", "change",
          "galat", "wrong", "nope", "abhi nahi", "नहीं", "मत", "रुको", "रुकिए", "गलत", "illa", "venda", "ಬೇಡ",
          "vaddu", "వద్దు", "nako", "नको", "ના", "না", "ନା", "വേണ്ട", "இல்லை", "வேண்டாம்"]


def script_of(text: str) -> str | None:
    counts: dict[str, int] = {}
    latin = 0
    for ch in text:
        o = ord(ch)
        if ch.isascii() and ch.isalpha():
            latin += 1
            continue
        for name, lo, hi in _SCRIPTS:
            if lo <= o <= hi:
                counts[name] = counts.get(name, 0) + 1
                break
    if counts:
        best = max(counts, key=counts.get)
        if counts[best] >= latin * 0.5:
            return best
    return "Latin" if latin else None


def detect_language(text: str, current: str, preferred: str) -> str:
    script = script_of(text)
    if script is None:
        return current
    if script == "Devanagari":
        return preferred if preferred in ("Hindi", "Marathi") else "Hindi"
    if script == "Bengali":
        return preferred if preferred in ("Bengali", "Assamese") else "Bengali"
    if script in _SCRIPT_TO_LANG:
        return _SCRIPT_TO_LANG[script]
    if script == "Latin":
        words = re.findall(r"[a-z']+", text.lower())
        if not words:
            return current
        eng = sum(w in ENGLISH_WORDS for w in words)
        hing = sum(w in HINGLISH_MARKERS for w in words)
        if len(words) >= 3 and eng / len(words) >= 0.5 and hing <= 1:
            return "English"
        if hing >= 2:
            return "Hindi"
        return current
    return current


def is_affirmative(text: str) -> bool | None:
    t = " " + re.sub(r"[^\w\s']", " ", text.lower()) + " "
    if any(f" {n} " in t or (not n.isascii() and n in text) for n in NEGATE):
        return False
    if any(ch.isdigit() for ch in text):
        return None
    if any(f" {a} " in t or (not a.isascii() and a in text) for a in AFFIRM):
        return True
    return None


FILLERS = {
    "Hindi": ["जी, एक सेकंड…", "जी, देख रही हूँ…", "एक मिनट जी…"],
    "English": ["One moment, please…", "Just a second…", "Let me check…"],
    "Tamil": ["ஒரு நிமிஷம்…"], "Telugu": ["ఒక్క నిమిషం…"], "Kannada": ["ಒಂದು ನಿಮಿಷ…"],
    "Malayalam": ["ഒരു നിമിഷം…"], "Marathi": ["एक मिनिट…"], "Gujarati": ["એક મિનિટ…"],
    "Bengali": ["এক মিনিট…"], "Odia": ["ଗୋଟିଏ ମିନିଟ୍…"], "Assamese": ["এক মিনিট…"],
}

TECH_FAILURE = {
    "Hindi": "माफ़ कीजिए, अभी तकनीकी दिक्कत आ रही है। हमारी टीम आपको थोड़ी देर में दोबारा कॉल करेगी। धन्यवाद!",
    "English": "Sorry, we are facing a technical issue. Our team will call you back shortly. Thank you!",
}


def filler(language: str, i: int) -> str:
    options = FILLERS.get(language, FILLERS["English"])
    return options[i % len(options)]


def tech_failure(language: str) -> str:
    return TECH_FAILURE.get(language, TECH_FAILURE["English"])
