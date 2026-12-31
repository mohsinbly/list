"""NFSA मास्क्ड RC + SmartPDS Key Register → Full RC मैचिंग।"""
from __future__ import annotations

import os
import re
import requests

KEYREGISTER_ENDPOINT = "https://smartpds.up.gov.in/Epos_Spring/KeyRegister/getfpsKeyRegisterCardsList"
TIMEOUT = (8, 30)


def normalize_scheme(value: str) -> str:
    v = (value or "").strip().upper()
    if "AAY" in v or "अन्त" in v or "अंत" in v or "ANTYODAYA" in v:
        return "AAY"
    if "PHH" in v or "पात्र" in v:
        return "PHH"
    return v


def fetch_key_register(fps_id, month, year, dist_code, afso_code):
    """SmartPDS Key Register से पूरी फुल-RC सूची लाता है।"""
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://smartpds.up.gov.in",
        "Referer": "https://smartpds.up.gov.in/Epos_Spring/",
    }
    cookie = os.environ.get("SMARTPDS_COOKIE")
    if cookie:
        headers["Cookie"] = cookie

    payload = {
        "month": str(month),
        "year": str(year),
        "dist_code": str(dist_code),
        "afso_code": str(afso_code),
        "fps_id": str(fps_id),
    }
    r = requests.post(KEYREGISTER_ENDPOINT, headers=headers, json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()

    if str(data.get("rep_code")) != "200" or not isinstance(data.get("data"), list):
        raise RuntimeError(data.get("rep_message") or "SmartPDS Key Register असफल")

    records = []
    for row in data["data"]:
        records.append({
            "rc_id": str(row.get("rc_id") or "").strip(),
            "units": int(row.get("units") or 0),
            "family_head": row.get("family_head") or "",
            "scheme_name_en": row.get("scheme_name_en") or "",
            "scheme": normalize_scheme(row.get("scheme_name_en") or ""),
        })
    return {"header": data.get("heading") or data.get("header") or "", "records": records}


def _suffix(rc: str) -> str:
    return (rc or "").strip()[-2:]


# --- देवनागरी → रोमन लिप्यंतरण (name fuzzy-matching के लिए, linguistically सटीक
# होना ज़रूरी नहीं — सिर्फ तुलना के लिए काफ़ी पास होना चाहिए) ---------------------
_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "an", "अः": "ah",
}
_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ं": "n", "ः": "h", "ँ": "n",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "ड़": "r", "ढ़": "rh", "फ़": "f", "ज़": "z", "क़": "q", "ग़": "g", "ख़": "kh",
}
_VIRAMA = "्"


def transliterate_hi(text: str) -> str:
    """देवनागरी नाम को रोमन में बदलता है ताकि Key Register के अंग्रेज़ी नाम से तुलना हो सके।"""
    text = (text or "").strip()
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == _VIRAMA:
                i += 2
                continue
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 2
                continue
            out.append("a")  # default/schwa vowel
            i += 1
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
            continue
        if ch in _MATRAS:
            # orphan matra (should normally follow a consonant) — skip safely
            i += 1
            continue
        if ch.isalnum():
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
        i += 1
    return "".join(out)


def _norm_name(text: str) -> str:
    return re.sub(r"[^a-z ]", "", (text or "").lower()).strip()
    

def _partial_ratio(a: str, b: str) -> float:
    """rapidfuzz जैसा partial-ratio: छोटे string को बड़े string के हर window से मिलाता है।"""
    import difflib
    if not a or not b:
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) > len(longer):
        return 0.0
    best = 0.0
    step = max(1, len(longer) - len(shorter) + 1)
    for i in range(step):
        window = longer[i:i + len(shorter)]
        ratio = difflib.SequenceMatcher(None, shorter, window).ratio()
        if ratio > best:
            best = ratio
    return best


def name_similarity(hindi_name: str, english_name: str) -> float:
    """NFSA का हिंदी 'धारक का नाम' और Key Register का अंग्रेज़ी family_head कितना मिलते हैं (0–1)।"""
    import difflib
    a = _norm_name(transliterate_hi(hindi_name))
    b = _norm_name(english_name)
    if not a or not b:
        return 0.0
    full = difflib.SequenceMatcher(None, a, b).ratio()
    partial = _partial_ratio(a, b)
    return max(full, partial)


NAME_MATCH_THRESHOLD = 0.62  # इससे कम similarity वाला candidate नाम-मैच नहीं माना जाता
NAME_MATCH_MARGIN = 0.10     # सबसे अच्छे और दूसरे-सबसे-अच्छे candidate के बीच कम-से-कम इतना अंतर चाहिए


def _resolve_by_name(candidates, head_name):
    """suffix+scheme+units से मिले कई candidates में से नाम देखकर एक चुनता है।
    लौटाता है (matched_or_None, best_similarity_score)।"""
    scored = sorted(
        ((kr, name_similarity(head_name, kr["family_head"])) for kr in candidates),
        key=lambda t: -t[1],
    )
    best_kr, best_score = scored[0]
    second_score = scored[1][1] if len(scored) > 1 else 0.0
    if best_score >= NAME_MATCH_THRESHOLD and (best_score - second_score) >= NAME_MATCH_MARGIN:
        return best_kr, best_score
    return None, best_score


def match_cards(cards, kr_records):
    """हर NFSA कार्ड के लिए: (1) RC के आख़िरी 2 अंक + (2) PHH/AAY type + (3) यूनिट — इन
    तीनों से Key Register में candidates खोजता है। एक ही candidate मिले तो वही फ़ाइनल।
    कई मिलें तो 'धारक का नाम' (हिंदी, transliterate करके) बनाम Key Register के family_head
    (अंग्रेज़ी) की fuzzy-matching से एक को चुनता है; कोई नाम भरोसे लायक ढंग से न मिले तो
    ambiguous रहता है।"""
    index = {}
    for kr in kr_records:
        key = (_suffix(kr["rc_id"]), kr["scheme"], int(kr["units"] or 0))
        index.setdefault(key, []).append(kr)

    results = []
    for c in cards:
        masked = c["ration_card_no"]
        suffix = masked[-2:] if len(masked) >= 2 else masked
        units = int(re.sub(r"\D", "", c.get("units") or "0") or 0)
        scheme = normalize_scheme(c.get("card_type") or "")

        candidates = index.get((suffix, scheme, units), [])
        if not candidates:
            # scheme सही न मिले तो सिर्फ suffix + units से भी देख लें
            loose = []
            for (sf, sc, un), lst in index.items():
                if sf == suffix and un == units:
                    loose.extend(lst)
            candidates = loose

        matched = None
        ambiguous = False
        name_score = None
        if len(candidates) == 1:
            matched = candidates[0]
        elif len(candidates) > 1:
            matched, name_score = _resolve_by_name(candidates, c["head_name"])
            if not matched:
                ambiguous = True

        results.append({
            "cr": c["cr"],
            "masked_rc": masked,
            "full_rc": matched["rc_id"] if matched else "",
            "head_name": c["head_name"],
            "father_husband": c["father_husband"],
            "mother_name": c["mother_name"],
            "units": c["units"],
            "issue_date": c["issue_date"],
            "card_type": scheme or c.get("card_type"),
            "matched": bool(matched),
            "ambiguous": ambiguous,
            "match_via": "name" if (matched and name_score is not None) else ("direct" if matched else ""),
            "name_score": round(name_score, 2) if name_score is not None else None,
        })
    return results
