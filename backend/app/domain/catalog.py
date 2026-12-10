from __future__ import annotations

import re
from typing import Any

from .. import repository
from . import inventory

BRAND_ALIASES = {
    "Parachute": ["parachute", "parashoot", "parachoot", "pairachute", "parachut", "पैराशूट", "पेराशूट"],
    "Saffola": ["saffola", "safola", "saffolla", "safolla", "सैफोला", "सफोला", "सफ़ोला"],
    "Livon": ["livon", "lyvon", "livan", "लिवोन"],
    "Set Wet": ["set wet", "setwet", "set-wet", "सेट वेट", "सेटवेट"],
    "Nihar": ["nihar", "nihaar", "निहार"],
}
DEVANAGARI_UNITS = [("लीटर", "litre"), ("लिटर", "litre"), ("मिलीलीटर", "ml"), ("मिली", "ml"), ("किलो", "kg"),
                    ("ग्राम", "g")]
INDIC_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

SKU_ALIASES: dict[str, list[str]] = {
    "P001": ["coconut oil", "nariyal", "tel", "oil", "bottle", "blue bottle"],
    "P002": ["coconut oil", "nariyal", "tel", "oil", "bottle", "blue bottle"],
    "P003": ["coconut oil", "nariyal", "tel", "oil", "bottle", "blue bottle"],
    "P004": ["jasmine", "chameli", "advansed", "advanced", "hair oil", "oil", "bottle"],
    "P005": ["aloe", "aloe vera", "aloevera", "advansed", "advanced", "hair oil", "oil", "bottle"],
    "P006": ["gold", "refined", "cooking oil", "edible oil", "oil", "pouch", "pack"],
    "P007": ["gold", "refined", "cooking oil", "edible oil", "oil", "can", "jar", "tin"],
    "P008": ["active", "cooking oil", "edible oil", "oil", "pouch"],
    "P009": ["oats", "plain oats", "packet", "dabba"],
    "P010": ["oats", "plain oats", "packet", "dabba"],
    "P011": ["masala oats", "masala", "oats", "sachet", "packet"],
    "P012": ["serum", "hair serum"],
    "P013": ["serum", "hair serum"],
    "P014": ["gel", "hair gel"],
    "P015": ["deo", "deodorant", "spray", "body spray"],
    "P016": ["hair cream", "cream"],
    "P017": ["coconut oil", "naturals", "nariyal", "tel", "oil", "bottle"],
    "P018": ["coconut oil", "naturals", "nariyal", "tel", "oil", "bottle"],
    "P019": ["honey", "shahad", "shehad", "madhu"],
    "P020": ["peanut butter", "butter"],
}
GENERIC_ALIASES = {"oil", "tel", "bottle", "pack", "packet", "pouch", "can", "jar", "tin", "dabba", "sachet"}
BASE_VARIANTS = {"P001", "P002", "P003", "P009", "P010", "P017", "P018"}
VARIANT_WORDS = {"jasmine", "chameli", "aloe", "masala", "active", "gold", "advansed", "advanced"}
SMALL_WORDS = {"small", "chhota", "chota", "chhoti", "choti", "chhote", "chote", "smaller", "mini", "chinna",
               "छोटा", "छोटी", "छोटे"}
LARGE_WORDS = {"big", "bada", "badi", "bade", "large", "bigger", "periya", "बड़ा", "बड़ी", "बड़े"}

_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|millilitre|l|ltr|litre|liter|lit|kg|kilo|g|gm|gram|grams)\b")


def parse_pack(pack: str) -> tuple[str, float] | None:
    m = _SIZE_RE.search(_norm(pack))
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2)
    if unit in ("l", "ltr", "litre", "liter", "lit"):
        return ("ml", value * 1000)
    if unit in ("ml", "millilitre"):
        return ("ml", value)
    if unit in ("kg", "kilo"):
        return ("g", value * 1000)
    return ("g", value)


def _norm(text: str) -> str:
    t = text.lower().translate(INDIC_DIGITS).replace("-", " ")
    for hindi, english in DEVANAGARI_UNITS:
        t = t.replace(hindi, f" {english} ")
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)
    t = re.sub(r"\b(half|aadha|adha)\s+(litre|liter|ltr|l)\b", "500 ml", t)
    t = re.sub(r"\b(half|aadha|adha)\s+(kilo|kg)\b", "500 g", t)
    t = re.sub(r"\b(ek|one)\s+(litre|liter|ltr)\b", "1 litre", t)
    t = re.sub(r"\b(ek|one)\s+(kilo|kg)\b", "1 kg", t)
    t = re.sub(r"\b(paanch|panch|five)\s+(litre|liter|ltr)\b", "5 litre", t)
    return re.sub(r"\s+", " ", t).strip()


def _has(q: str, phrase: str) -> bool:
    if phrase.isascii():
        return re.search(rf"\b{re.escape(phrase)}\b", q) is not None
    return phrase in q


def _variant_words(p: dict[str, Any]) -> set[str]:
    text = " ".join([p["Product_Name"].lower(), *SKU_ALIASES.get(p["SKU_ID"], [])])
    return {w for w in VARIANT_WORDS if _has(text, w)}


def candidate_view(sku_id: str, distributor_id: str | None, hist: dict[str, dict] | None) -> dict[str, Any]:
    p = repository.product(sku_id) or {}
    view = {
        "sku_id": sku_id, "brand": p.get("Brand"), "product": p.get("Product_Name"), "pack_size": p.get("Pack_Size"),
        "selling_unit": p.get("Selling_Unit"), "billing_price_inr": p.get("Distributor_Billing_Price_INR"),
        "mrp_inr": p.get("MRP_INR"), "moq_units": p.get("MOQ_Units"),
    }
    if distributor_id:
        s = inventory.stock(distributor_id, sku_id)
        view.update(available_units=s["available_units"], stock_status=s["status"])
    if hist is not None:
        h = hist.get(sku_id)
        view["in_purchase_history"] = h is not None
        if h:
            view["last_order_qty"] = h["Last_Order_Quantity_Units"]
            view["avg_monthly_qty"] = h["Average_Monthly_Quantity_Units"]
    return view


def resolve(query: str, retailer_id: str | None = None, distributor_id: str | None = None) -> dict[str, Any]:
    q = _norm(query)
    prods = repository.products()
    hist = repository.history_by_sku(retailer_id) if retailer_id else {}

    brands = {b for b, aliases in BRAND_ALIASES.items() if any(_has(q, a) for a in aliases)}
    size = parse_pack(q)
    wants_small = any(_has(q, w) for w in SMALL_WORDS)
    wants_large = any(_has(q, w) for w in LARGE_WORDS)
    named_variants = {w for w in VARIANT_WORDS if _has(q, w)}
    names_variant = bool(named_variants)

    pool = [p for p in prods.values() if not brands or p["Brand"] in brands]
    if named_variants:
        pool = [p for p in pool if named_variants & _variant_words(p)]
    line_sizes: dict[str, list[float]] = {}
    for p in pool:
        ps = parse_pack(p["Pack_Size"])
        if ps:
            line_sizes.setdefault(f"{p['Brand']}|{p['Category']}", []).append(ps[1])
    max_avg = max((h["Average_Monthly_Quantity_Units"] for h in hist.values()), default=1) or 1

    scored: list[tuple[float, str]] = []
    size_mismatch: list[str] = []
    for p in pool:
        sku = p["SKU_ID"]
        identity = 1.0 if brands else 0.0
        aliases = SKU_ALIASES.get(sku, [])
        kw = sum(2.0 for a in aliases if _has(q, a))
        specific = sum(1 for a in aliases if a not in GENERIC_ALIASES and _has(q, a))
        if _has(q, p["Product_Name"].lower()):
            kw += 2.0
            specific += 1
        if identity == 0 and specific == 0:
            continue
        score = identity + kw
        ps = parse_pack(p["Pack_Size"])
        if size:
            if ps and ps[0] == size[0] and abs(ps[1] - size[1]) < 1e-6:
                score += 4.0
            else:
                size_mismatch.append(sku)
                continue
        sizes = line_sizes.get(f"{p['Brand']}|{p['Category']}", [])
        if ps and sizes and len(set(sizes)) > 1:
            if wants_small and ps[1] == min(sizes):
                score += 2.0
            if wants_large and ps[1] == max(sizes):
                score += 2.0
        if sku in BASE_VARIANTS and not names_variant:
            score += 1.0
        if sku in hist:
            score += 1.5 + 0.5 * hist[sku]["Average_Monthly_Quantity_Units"] / max_avg
        scored.append((score, sku))

    scored.sort(key=lambda x: (-x[0], x[1]))
    if not scored and size_mismatch:
        sizes_avail = sorted({prods[s]["Pack_Size"] for s in size_mismatch})
        note = (f"No pack of exactly that size exists. Available packs: {', '.join(sizes_avail)}. If the number was a "
                "quantity (e.g. '10 litre'), ask which pack they want, then use normalise_quantity.")
        ranked = sorted(size_mismatch, key=lambda sku: (sku not in hist, sku))
        likely = ranked[0] if ranked[0] in hist else None
        return {"status": "ambiguous", "query": query, "note": note, "likely_from_history": likely,
                "candidates": [candidate_view(s, distributor_id, hist) for s in ranked[:4]]}
    if not scored:
        return {"status": "not_found", "query": query, "note": "No matching Marico product in the catalogue.",
                "candidates": []}

    top_score = scored[0][0]
    close = [sku for s, sku in scored if top_score - s < 2.0][:4]
    if len(close) == 1:
        return {"status": "match", "query": query, "match": candidate_view(close[0], distributor_id, hist)}
    likely = close[0] if close[0] in hist else None
    return {
        "status": "ambiguous", "query": query,
        "note": "Several SKUs fit. Ask the retailer which pack size / variant they mean. Do not pick one yourself.",
        "likely_from_history": likely,
        "candidates": [candidate_view(s, distributor_id, hist) for s in close],
    }
