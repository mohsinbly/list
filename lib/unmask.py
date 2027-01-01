"""NFSA मास्क्ड RC + SmartPDS Key Register → Full RC मैचिंग (नाम स्कोर सहित)।"""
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
    """SmartPDS Key Register से पूरी फुल-RC सूची + सदस्य नाम लाता है।"""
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
            # यदि API में member नाम की सूची मिले (जैसे members field) तो जोड़ें
            "members": row.get("members") or [],
        })
    return {"header": data.get("heading") or data.get("header") or "", "records": records}


# ---------- हिंदी ↔ अंग्रेज़ी नाम मिलान ----------

# देवनागरी → लैटिन का सरल फ़ोनेटिक मैपिंग
_DEV_MAP = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ं": "n", "ँ": "n",
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e",
    "ै": "ai", "ो": "o", "ौ": "au", "्": "",
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "q",
    "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh",
    "फ़": "f", "य़": "y", "क्": "k",
}


def _to_latin(text: str) -> str:
    """देवनागरी नाम को सरल लैटिन में बदलता है (फ़ोनेटिक तुलना के लिए)।"""
    out = []
    for ch in text or "":
        if ch in _DEV_MAP:
            out.append(_DEV_MAP[ch])
        elif "\u0900" <= ch <= "\u097F":
            out.append("")  # अज्ञात देवनागरी अक्षर छोड़ें
        else:
            out.append(ch.lower())
    s = "".join(out)
    s = re.sub(r"[^a-z]", "", s)
    return s


def _normalize_name(text: str) -> str:
    """नाम को सामान्यीकृत करता है — हिंदी हो तो लैटिन में बदलता है।"""
    t = (text or "").strip()
    if any("\u0900" <= c <= "\u097F" for c in t):
        t = _to_latin(t)
    else:
        t = t.lower()
    t = re.sub(r"[^a-z]", "", t)
    return t


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def _name_score(a: str, b: str) -> float:
    """0..1 स्कोर — नामों की समानता।"""
    na, nb = _normalize_name(a), _normalize_name(b)
    if not na or not nb:
        return 0.0
    dist = _levenshtein(na, nb)
    return max(0.0, 1.0 - dist / max(len(na), len(nb)))


# ---------- मैचिंग ----------

def _prefix(masked: str) -> str:
    return (masked or "").strip()[:4]


def _suffix(rc: str) -> str:
    return (rc or "").strip()[-2:]


def match_cards(cards, kr_records):
    """हर NFSA कार्ड के लिए suffix + scheme + units (+ नाम) से Key Register RC खोजता है।"""
    # इंडेक्स: scheme | suffix | units -> [kr]
    index = {}
    for kr in kr_records:
        key = (kr["scheme"], _suffix(kr["rc_id"]), int(kr["units"] or 0))
        index.setdefault(key, []).append(kr)

    results = []
    for c in cards:
        masked = c["ration_card_no"]
        suffix = masked[-2:] if len(masked) >= 2 else masked
        units = int(re.sub(r"\D", "", c.get("units") or "0") or 0)
        scheme = normalize_scheme(c.get("card_type") or "")
        nfsa_name = c.get("head_name") or ""

        candidates = index.get((scheme, suffix, units), [])
        if not candidates:
            # scheme न मिले तो किसी भी scheme में देखें
            loose = []
            for (sc, sf, un), lst in index.items():
                if sf == suffix and un == units:
                    loose.extend(lst)
            candidates = loose

        matched = None
        ambiguous = False
        method = ""
        best_score = 0.0
        debug = []

        if len(candidates) == 1:
            matched = candidates[0]
            method = "direct"
        elif len(candidates) > 1:
            # नाम स्कोर से सुलझाएँ
            scored = []
            for kr in candidates:
                # Family Head + members में से कोई भी नाम मिले
                kr_names = [kr.get("family_head") or ""]
                for m in (kr.get("members") or []):
                    if isinstance(m, dict):
                        kr_names.append(m.get("name") or m.get("member_name_en") or "")
                    else:
                        kr_names.append(str(m))
                kr_names = [n for n in kr_names if n]
                score = max((_name_score(nfsa_name, n) for n in kr_names), default=0.0)
                scored.append((score, kr))
                debug.append(f"{kr['rc_id']}:{'/'.join(kr_names) or '(कोई नाम नहीं)'}({score:.2f})")

            scored.sort(key=lambda x: x[0], reverse=True)
            best_score, best = scored[0]
            second_score = scored[1][0] if len(scored) > 1 else 0.0

            if best_score >= 0.65 and best_score > second_score + 0.05:
                matched = best
                method = "member_name"
            else:
                ambiguous = True
                method = ""
        else:
            # suffix+units मिले ही नहीं
            pass

        results.append({
            "cr": c["cr"],
            "masked_rc": masked,
            "full_rc": matched["rc_id"] if matched else "",
            "head_name": nfsa_name,
            "father_husband": c["father_husband"],
            "mother_name": c["mother_name"],
            "units": c["units"],
            "issue_date": c["issue_date"],
            "card_type": scheme or c.get("card_type"),
            "matched": bool(matched),
            "ambiguous": ambiguous,
            "match_method": method,
            "name_score": round(best_score, 2),
            "debug_candidates": debug,
        })
    return results
