from __future__ import annotations

import re
from typing import Any

from .. import config, repository
from .catalog import parse_pack

_INDIC_DIGITS = str.maketrans(
    "०१२३४५६७८९" "০১২৩৪৫৬৭৮৯" "૦૧૨૩૪૫૬૭૮૯" "୦୧୨୩୪୫୬୭୮୯" "௦௧௨௩௪௫௬௭௮௯" "౦౧౨౩౪౫౬౭౮౯" "೦೧೨೩೪೫೬೭೮೯" "൦൧൨൩൪൫൬൭൮൯",
    "0123456789" * 8,
)

NUMBER_WORDS: dict[str, float] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "twenty five": 25, "thirty": 30,
    "forty": 40, "fifty": 50, "hundred": 100, "a": 1, "an": 1,
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6,
    "chah": 6, "chhay": 6, "saat": 7, "sat": 7, "aath": 8, "ath": 8, "nau": 9, "das": 10, "dus": 10,
    "gyarah": 11, "gyara": 11, "barah": 12, "bara": 12, "terah": 13, "tera": 13, "chaudah": 14, "chauda": 14,
    "pandrah": 15, "pandra": 15, "solah": 16, "sola": 16, "satrah": 17, "satra": 17, "atharah": 18,
    "athara": 18, "unnis": 19, "bees": 20, "bis": 20, "ikkees": 21, "baais": 22, "teis": 23, "chaubees": 24,
    "pachees": 25, "pachis": 25, "chhabbees": 26, "sattaees": 27, "atthaees": 28, "untees": 29, "tees": 30,
    "chalees": 40, "chalis": 40, "pachaas": 50, "pachas": 50, "saath": 60, "sattar": 70, "assi": 80,
    "nabbe": 90, "sau": 100,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16,
    "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50,
    "सौ": 100, "दोन": 2, "पाच": 5, "सहा": 6, "दहा": 10,
    "don": 2, "paach": 5, "saha": 6, "daha": 10, "be": 2, "tran": 3, "chha": 6, "nav": 9,
    "dui": 2, "chhoy": 6, "aat": 8, "noy": 9, "dosh": 10, "dasa": 10,
    "onnu": 1, "ondru": 1, "rendu": 2, "irandu": 2, "moonu": 3, "naalu": 4, "anju": 5, "aaru": 6, "ezhu": 7,
    "ettu": 8, "onbathu": 9, "pathu": 10, "okati": 1, "moodu": 3, "naalugu": 4, "aidu": 5, "edu": 7,
    "enimidi": 8, "tommidi": 9, "padi": 10, "ondu": 1, "eradu": 2, "mooru": 3, "naalku": 4, "elu": 7,
    "entu": 8, "ombattu": 9, "hattu": 10, "randu": 2, "moonnu": 3, "anchu": 5, "onpathu": 9,
}
FRACTION_PREFIX = {"dedh": 1.5, "dedh sau": 150, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5, "डेढ़": 1.5, "ढाई": 2.5}
FRACTION_MODIFIER = {"sawa": 0.25, "saadhe": 0.5, "sade": 0.5, "paune": -0.25, "सवा": 0.25, "साढ़े": 0.5, "पौने": -0.25}

UNIT_WORDS: dict[str, list[str]] = {
    "dozen": ["dozen", "darjan", "darzan", "दर्जन", "dajan"],
    "half_dozen": ["half dozen", "aadha darjan", "adha darjan", "आधा दर्जन"],
    "box": ["box", "boxes", "dabba", "dabbe", "dibba", "case", "cases", "carton", "cartons", "peti", "petti",
            "pethi", "crate", "bundle", "strip", "bori", "डब्बा", "डिब्बा", "पेटी", "बॉक्स", "कार्टन"],
    "litre": ["litre", "litres", "liter", "liters", "ltr", "l", "lit", "लीटर", "लिटर"],
    "ml": ["ml", "millilitre"],
    "kg": ["kg", "kilo", "kilos", "किलो"],
    "gram": ["g", "gm", "gram", "grams", "ग्राम"],
    "piece": ["piece", "pieces", "pcs", "pc", "peace", "nag", "pack", "packs", "packet", "packets", "bottle",
              "bottles", "sachet", "sachets", "pouch", "pouches", "unit", "units", "jar", "can", "tin",
              "पीस", "नग", "बोतल", "पैकेट"],
}
VAGUE_WORDS = ["thoda", "thodi", "thode", "kuch", "few", "some", "zyada", "jyada", "jada", "more", "kam",
               "less", "around", "approx", "lagbhag", "takreeban", "aap dekh lo", "you decide", "jitna theek",
               "थोड़ा", "थोड़ी", "कुछ", "ज्यादा", "ज़्यादा"]
SAME_AS_LAST = ["same as last", "same as before", "last time jitna", "pichhli baar jitna", "pichli baar jitna",
                "pichhle baar jitna", "utna hi", "utne hi", "wahi", "same quantity", "same", "पिछली बार जितना",
                "उतना ही"]


def _norm(text: str) -> str:
    t = text.lower().translate(_INDIC_DIGITS).replace(",", "")
    t = re.sub(r"(\d)([a-zऀ-ॿ])", r"\1 \2", t)
    return re.sub(r"\s+", " ", t).strip()


def _has(t: str, w: str) -> bool:
    if re.match(r"^[a-z ]+$", w):
        return re.search(rf"\b{re.escape(w)}\b", t) is not None
    return w in t


VERBS_BEFORE_DO = {"kar", "karo", "de", "dena", "bhej", "bhejo", "bhejna", "dijiye", "daal", "dal", "rakh", "rakho",
                   "le", "lo", "bhijwa", "bhijwao", "भेज", "कर", "दे", "डाल", "रख", "ले"}
GIVE_WORDS = {"do", "दो"}


def detect_unit(text: str) -> str | None:
    t = _norm(text)
    for unit in ("half_dozen", "dozen", "box", "litre", "ml", "kg", "gram", "piece"):
        if any(_has(t, w) for w in UNIT_WORDS[unit]):
            return unit
    return None


def parse_number(text: str) -> float | None:
    t = _norm(text)
    m = re.search(r"\d+(?:\.\d+)?", t)
    if m:
        return float(m.group(0))
    for phrase, val in sorted(FRACTION_PREFIX.items(), key=lambda kv: -len(kv[0])):
        if _has(t, phrase):
            rest = t.split(phrase, 1)[1]
            if val < 100 and (_has(rest, "sau") or "सौ" in rest):
                return val * 100
            return val
    tokens = t.split()
    total: float | None = None
    modifier = 0.0
    for i, tok in enumerate(tokens):
        if tok in FRACTION_MODIFIER:
            modifier = FRACTION_MODIFIER[tok]
            continue
        if tok in GIVE_WORDS and i > 0 and tokens[i - 1] in VERBS_BEFORE_DO:
            continue
        two = " ".join(tokens[i:i + 2])
        val = NUMBER_WORDS.get(two) or NUMBER_WORDS.get(tok)
        if val is None or tok in ("a", "an") and total is not None:
            continue
        if val == 100 and total:
            total *= 100
        elif total is None:
            total = float(val)
        else:
            break
    if total is None:
        return None
    if modifier:
        total = total + modifier if total < 100 else total * (1 + modifier)
    return total


def normalise(spoken_quantity: str, sku_id: str, retailer_id: str | None = None,
              llm_number: float | None = None, llm_unit: str | None = None) -> dict[str, Any]:
    text = _norm(spoken_quantity or "")
    product = repository.product(sku_id)
    if not product:
        return _clarify("UNKNOWN_SKU", f"Unknown SKU {sku_id}.")
    selling_unit = product["Selling_Unit"]
    last = None
    if retailer_id:
        h = repository.history_by_sku(retailer_id).get(sku_id)
        last = h["Last_Order_Quantity_Units"] if h else None

    if any(_has(text, w) for w in SAME_AS_LAST) and parse_number(text) is None:
        if last is None:
            return _clarify("NO_HISTORY", "Retailer has not bought this SKU before; ask for a number.")
        return _ok(int(last), f"'same as last time' = last order of {last} {selling_unit}(s)", "history",
                   confirm=True)

    unit = detect_unit(text)
    llm_unit = (llm_unit or "").lower() or None
    if llm_unit in ("unknown", "none", ""):
        llm_unit = None
    if unit is None and llm_unit:
        unit = llm_unit
    if unit == "box" or llm_unit == "box":
        return _clarify("UNIT_NOT_CONVERTIBLE",
                        "No box/case/carton conversion exists for this SKU. Ask how many pieces they want "
                        "(or how many pieces are in one box). Do not guess.")

    number = parse_number(text)
    if number is None and any(_has(text, w) for w in VAGUE_WORDS):
        return _clarify("VAGUE_QUANTITY", "Quantity is vague. Ask for an exact number"
                        + (f" (last time it was {last})." if last else "."))
    if number is not None and any(_has(text, w) for w in VAGUE_WORDS) and not unit:
        return _clarify("RELATIVE_QUANTITY", "Quantity is relative/vague. Confirm the exact number"
                        + (f" (last time it was {last})." if last else "."))
    if number is None and unit in ("dozen", "half_dozen"):
        number = 1.0

    has_llm_number = llm_number is not None and llm_number >= 0
    source = "parser"
    if number is None:
        if not has_llm_number:
            return _clarify("NO_NUMBER", "Could not find a number. Ask the retailer to say the quantity again.")
        number = float(llm_number)
        source = "llm"
    elif has_llm_number and unit not in ("dozen", "half_dozen"):
        if abs(float(llm_number) - number) > 1e-6:
            return _clarify("READING_MISMATCH",
                            f"Heard '{spoken_quantity}' as {number:g} but you read {llm_number:g}. "
                            "Confirm the number.")

    qty: float
    note: str
    confirm = source == "llm"
    if unit in (None, "piece"):
        qty, note = number, f"{number:g} {selling_unit}(s)"
    elif unit == "dozen":
        qty, note = number * 12, f"{number:g} dozen = {number * 12:g} {selling_unit}(s)"
    elif unit == "half_dozen":
        qty, note = 6 * max(number, 1.0), "half dozen = 6 pieces"
    else:
        pack = parse_pack(product["Pack_Size"])
        amount = {"litre": ("ml", number * 1000), "ml": ("ml", number),
                  "kg": ("g", number * 1000), "gram": ("g", number)}[unit]
        if not pack or pack[0] != amount[0]:
            return _clarify("UNIT_MISMATCH", f"{product['Product_Name']} {product['Pack_Size']} is sold per "
                            f"{selling_unit}; ask how many {selling_unit}s.")
        units = amount[1] / pack[1]
        if abs(units - round(units)) > 1e-6:
            return _clarify("UNIT_NOT_WHOLE", f"{spoken_quantity} is not a whole number of {product['Pack_Size']} "
                            f"packs. Ask how many packs.")
        qty, confirm = units, True
        note = f"{spoken_quantity} = {int(units)} x {product['Pack_Size']} {selling_unit}(s); say this back to confirm"

    if abs(qty - round(qty)) > 1e-6:
        return _clarify("NOT_WHOLE_NUMBER", f"{qty:g} is not a whole number of {selling_unit}s. Ask again.")
    qty_i = int(round(qty))
    if qty_i <= 0:
        return _clarify("NOT_POSITIVE", "Quantity must be at least 1.")
    if qty_i > config.MAX_SANE_QTY:
        return _clarify("IMPLAUSIBLE", f"{qty_i} looks too large; confirm the number with the retailer.")
    return _ok(qty_i, note, source, confirm=confirm)


def _ok(qty: int, note: str, source: str, confirm: bool = False) -> dict[str, Any]:
    return {"status": "ok", "qty_units": qty, "interpretation": note, "source": source,
            "say_back_to_confirm": confirm}


def _clarify(reason: str, ask: str) -> dict[str, Any]:
    return {"status": "needs_clarification", "qty_units": None, "reason": reason, "ask": ask}
