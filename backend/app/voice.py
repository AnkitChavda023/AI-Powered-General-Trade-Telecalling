from __future__ import annotations

import re
from collections import OrderedDict

import edge_tts

VOICES = {
    "Hindi": "hi-IN-SwaraNeural",
    "English": "en-IN-NeerjaNeural",
    "Tamil": "ta-IN-PallaviNeural",
    "Telugu": "te-IN-ShrutiNeural",
    "Kannada": "kn-IN-SapnaNeural",
    "Malayalam": "ml-IN-SobhanaNeural",
    "Marathi": "mr-IN-AarohiNeural",
    "Gujarati": "gu-IN-DhwaniNeural",
    "Bengali": "bn-IN-TanishaaNeural",
}
FALLBACK_VOICE = VOICES["Hindi"]

RUPEE_WORD = {
    "Hindi": "रुपये",
    "English": "rupees",
    "Tamil": "ரூபாய்",
    "Telugu": "రూపాయలు",
    "Kannada": "ರೂಪಾಯಿ",
    "Malayalam": "രൂപ",
    "Marathi": "रुपये",
    "Gujarati": "રૂપિયા",
    "Bengali": "টাকা",
}

MAX_TEXT_CHARS = 600
CACHE_SIZE = 300
PACE_RATE = {"calm": 0, "natural": 10, "brisk": 22, "fast": 35}

UNIT_WORDS = {
    "Hindi": {"ml": "मिलीलीटर", "kg": "किलो", "g": "ग्राम", "l": "लीटर"},
    "Marathi": {"ml": "मिलीलीटर", "kg": "किलो", "g": "ग्राम", "l": "लिटर"},
    "English": {"ml": "millilitres", "kg": "kilos", "g": "grams", "l": "litre"},
}
UNIT_PATTERNS = {
    "ml": r"(?<=\d)\s*(?:ml|millilitres?)\b",
    "kg": r"(?<=\d)\s*(?:kg|kilos?)\b",
    "g": r"(?<=\d)\s*(?:g|gm|grams?)\b",
    "l": r"(?<=\d)\s*(?:l|ltr|litres?|liters?)\b",
}

_cache: OrderedDict[tuple[str, str, int], bytes] = OrderedDict()


def voice_for(language: str) -> str:
    return VOICES.get(language, FALLBACK_VOICE)


def prepare_text(text: str, language: str) -> str:
    spoken = re.sub(r"[*_#`>~|]", " ", text)
    spoken = re.sub(r"(\d),(\d{3})", r"\1\2", spoken)
    rupee = RUPEE_WORD.get(language, RUPEE_WORD["Hindi"])
    spoken = re.sub(r"₹\s*(\d+(?:\.\d+)?)", rf"\1 {rupee}", spoken)
    spoken = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", spoken)
    for unit, word in UNIT_WORDS.get(language, {}).items():
        spoken = re.sub(UNIT_PATTERNS[unit], f" {word}", spoken, flags=re.IGNORECASE)
    spoken = re.sub(r"\s+", " ", spoken)
    return spoken.strip()


async def synthesize(text: str, language: str, pace: str = "natural") -> bytes:
    spoken = prepare_text(text, language)[:MAX_TEXT_CHARS]
    if not spoken:
        return b""
    voice = voice_for(language)
    rate = PACE_RATE.get(pace, PACE_RATE["natural"])
    key = (voice, spoken, rate)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    audio = bytearray()
    async for chunk in edge_tts.Communicate(spoken, voice, rate=f"{rate:+d}%").stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    data = bytes(audio)
    if data:
        _cache[key] = data
        if len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return data
