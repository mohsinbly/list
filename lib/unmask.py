"""NFSA मास्क्ड RC + SmartPDS Key Register → Full RC मैचिंग (3-दौर fallback सहित)।"""
from __future__ import annotations

import os
import re
import time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

from lib.en2hi import convert_name as en_to_hi_convert

KEYREGISTER_ENDPOINT = "https://smartpds.up.gov.in/Epos_Spring/KeyRegister/getfpsKeyRegisterCardsList"
SRC_TRANS_ENDPOINT = "https://smartpds.up.gov.in/Epos_Spring/sdms/SRC_Trans_Int"

TIMEOUT = (8, 30)
MEMBER_TIMEOUT = (15, 30)
MEMBER_FETCH_CONCURRENCY = 8
MEMBER_FETCH_RETRIES = 2


def normalize_scheme(value: str) -> str:
    v = (value or "").strip().upper()
    if "AAY" in v or "अन्त" in v or "अंत" in v or "ANTYODAYA" in v:
        return "AAY"
    if "PHH" in v or "पात्र" in v:
        return "PHH"
    return v


def fetch_key_register(fps_id, month, year, dist_code, afso_code):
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
        "month": str(month), "year": str(year),
        "dist_code": str(dist_code), "afso_code": str(afso_code),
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


def fetch_rc_members(rc_id, month, year, retries=MEMBER_FETCH_RETRIES):
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://smartpds.up.gov.in",
        "Referer": "https://smartpds.up.gov.in/src_trans_int",
    }
    cookie = os.environ.get("SMARTPDS_COOKIE")
    if cookie:
        headers["Cookie"] = cookie

    payload = {
        "month": str(month), "year": str(year), "src_no": str(rc_id),
        "captcha": "000000",
        "salt": "00000000-0000-0000-0000-000000000000",
    }

    for attempt in range(retries + 1):
        try:
            r = requests.post(SRC_TRANS_ENDPOINT, headers=headers, json=payload, timeout=MEMBER_TIMEOUT)
            r.raise_for_status()
            data = r.json()
            if str(data.get("respcode")) != "200":
                return []
            members = data.get("beneficaryMemberList") or []
            return [m.get("member_name_en") or "" for m in members if (m.get("member_name_en") or "").strip()]
        except Exception:
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise


def _suffix(rc: str) -> str:
    return (rc or "").strip()[-2:]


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
    "\u0958": "q", "\u0959": "kh", "\u095a": "g", "\u095b": "z",
    "\u095c": "r", "\u095d": "rh", "\u095e": "f",
}
_VIRAMA = "्"
_NUQTA = "\u093c"
_NUQTA_CONSONANTS = {
    "ज": "z", "ड": "r", "ढ": "rh", "फ": "f", "क": "q", "ग": "g", "ख": "kh",
}


def transliterate_hi(text: str) -> str:
    text = (text or "").strip()
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in _NUQTA_CONSONANTS and i + 1 < n and text[i + 1] == _NUQTA:
            out.append(_NUQTA_CONSONANTS[ch])
            nxt = text[i + 2] if i + 2 < n else ""
            if nxt == _VIRAMA:
                i += 3
                continue
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 3
                continue
            out.append("a")
            i += 2
            continue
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
            out.append("a")
            i += 1
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
            continue
        if ch in _MATRAS:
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
    import difflib
    if not a or not b:
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    best = 0.0
    step = max(1, len(longer) - len(shorter) + 1)
    for i in range(step):
        window = longer[i:i + len(shorter)]
        ratio = difflib.SequenceMatcher(None, shorter, window).ratio()
        if ratio > best:
            best = ratio
    return best


def name_similarity(hindi_name: str, english_name: str) -> float:
    import difflib
    a = _norm_name(transliterate_hi(hindi_name))
    b = _norm_name(english_name)
    if not a or not b:
        return 0.0
    full = difflib.SequenceMatcher(None, a, b).ratio()
    partial = _partial_ratio(a, b)
    return max(full, partial)


# ---------- थ्रेशोल्ड ----------

NAME_MATCH_THRESHOLD = 0.62
NAME_MATCH_MARGIN = 0.10
FIELD_STRONG_THRESHOLD = 0.62
MIN_COMPOSITE_FLOOR = 0.45
MODERATE_FIELD_FLOOR = 0.45
FIELD_WEIGHTS = (0.6, 0.4)

_BLANK_NAME_TOKENS = {"na", "nil", "null", "none", "-", "0", "x", "xx", "xxx", "nd", "notavailable"}


def _is_blank_name(name) -> bool:
    raw = (name or "").strip()
    if not raw:
        return True
    if any("\u0900" <= ch <= "\u097f" for ch in raw):
        return False
    v = re.sub(r"[^a-z0-9]", "", raw.lower())
    return (not v) or v in _BLANK_NAME_TOKENS


def _best_member_score(name, members):
    if not members or _is_blank_name(name):
        return 0.0
    return max(name_similarity(name, m) for m in members)


def _is_strong_field_match(name, members):
    if _is_blank_name(name) or not members:
        return False
    norm_name = _norm_name(transliterate_hi(name))
    if not norm_name:
        return False
    best_score, best_member = 0.0, ""
    for m in members:
        s = name_similarity(name, m)
        if s > best_score:
            best_score, best_member = s, m
    if best_score < FIELD_STRONG_THRESHOLD:
        return False
    norm_member = _norm_name(best_member)
    return bool(norm_member) and norm_member[0] == norm_name[0]


def _candidate_scores(kr, c, member_cache):
    members = member_cache.get(kr["rc_id"], [])
    s_head = _best_member_score(c["head_name"], members)
    s_father = _best_member_score(c["father_husband"], members)
    fields = (c["head_name"], c["father_husband"])
    strong = sum(1 for name in fields if _is_strong_field_match(name, members))
    composite = sum(w * s for w, s in zip(FIELD_WEIGHTS, (s_head, s_father)))
    return strong, composite, s_head, s_father


def _resolve_by_members(candidates, c, member_cache):
    """
    पहला दौर — सख्त शर्तों से resolve करो:
    - दोनों fields का संतुलन (एक strong, दूसरा moderate)
    - और margin जाँचो
    """
    scored = sorted(
        ((kr, *_candidate_scores(kr, c, member_cache)) for kr in candidates),
        key=lambda t: (-t[2], -t[1]),
    )
    best_kr, best_strong, best_composite, best_head, best_father = scored[0]

    head_ok = best_head >= MODERATE_FIELD_FLOOR
    father_ok = best_father >= MODERATE_FIELD_FLOOR
    at_least_one_strong = best_head >= FIELD_STRONG_THRESHOLD or best_father >= FIELD_STRONG_THRESHOLD
    both_fields_balanced = head_ok and father_ok and at_least_one_strong

    if not both_fields_balanced:
        return None, best_head

    if len(scored) > 1:
        _, second_strong, second_composite, _, _ = scored[1]
        if best_composite - second_composite < NAME_MATCH_MARGIN:
            return None, best_head

    return best_kr, best_head


def _resolve_highest(candidates, c, member_cache):
    """
    तीसरा दौर — fallback:
    - जो बच गए (ambiguous), उनमें से सबसे ऊँचा composite score वाला चुन लो
    - चाहे शर्तें पूरी न हों — कोई candidate तो देना ही है
    """
    scored = sorted(
        ((kr, *_candidate_scores(kr, c, member_cache)) for kr in candidates),
        key=lambda t: (-t[2], -t[1]),
    )
    best_kr, best_strong, best_composite, best_head, best_father = scored[0]

    # यदि सभी candidates के scores 0 हैं (member नाम नहीं मिला) तो भी पहला चुन लो
    return best_kr, best_head


def match_cards(cards, kr_records, month=None, year=None):
    index = {}
    for kr in kr_records:
        key = (_suffix(kr["rc_id"]), kr["scheme"], int(kr["units"] or 0))
        index.setdefault(key, []).append(kr)

    prepared = []
    needed_rc_ids = set()
    for c in cards:
        masked = c["ration_card_no"]
        suffix = masked[-2:] if len(masked) >= 2 else masked
        units = int(re.sub(r"\D", "", c.get("units") or "0") or 0)
        scheme = normalize_scheme(c.get("card_type") or "")

        candidates = index.get((suffix, scheme, units), [])
        if not candidates:
            loose = []
            for (sf, sc, un), lst in index.items():
                if sf == suffix and un == units:
                    loose.extend(lst)
            candidates = loose

        prepared.append((c, scheme, candidates))
        if len(candidates) > 1 and month and year:
            needed_rc_ids.update(kr["rc_id"] for kr in candidates)

    member_cache = {}
    if needed_rc_ids:
        with ThreadPoolExecutor(max_workers=MEMBER_FETCH_CONCURRENCY) as ex:
            futures = {ex.submit(fetch_rc_members, rc, month, year): rc for rc in needed_rc_ids}
            for fut in as_completed(futures):
                rc = futures[fut]
                try:
                    member_cache[rc] = fut.result()
                except Exception:
                    member_cache[rc] = []

    results = []
    ambiguous_indices = []

    # पहला दौर — सामान्य मैचिंग
    for idx, (c, scheme, candidates) in enumerate(prepared):
        masked = c["ration_card_no"]
        matched = None
        ambiguous = False
        name_score = None
        match_via = ""
        if len(candidates) == 1:
            matched = candidates[0]
            match_via = "direct"
        elif len(candidates) > 1:
            matched, name_score = _resolve_by_members(candidates, c, member_cache)
            if matched:
                match_via = "member_name"
            else:
                ambiguous = True
                ambiguous_indices.append(idx)

        debug_bits = []
        for kr in candidates[:6]:
            members = member_cache.get(kr["rc_id"], [])
            sim = _best_member_score(c["head_name"], members)
            names_txt = "/".join(members) if members else "(कोई member नाम नहीं मिला)"
            debug_bits.append(f"{kr['rc_id']}:{names_txt}({sim:.2f})")
        candidates_debug = " | ".join(debug_bits)

        hi_head = en_to_hi_convert(c.get("head_name") or "")
        hi_father = en_to_hi_convert(c.get("father_husband") or "")

        results.append({
            "cr": c["cr"],
            "masked_rc": masked,
            "full_rc": matched["rc_id"] if matched else "",
            "head_name": c["head_name"],
            "head_name_hi": (hi_head.get("candidates") or [{}])[0].get("hindi", "") if hi_head.get("candidates") else "",
            "head_name_hi_status": hi_head.get("status", ""),
            "father_husband": c["father_husband"],
            "father_husband_hi": (hi_father.get("candidates") or [{}])[0].get("hindi", "") if hi_father.get("candidates") else "",
            "father_husband_hi_status": hi_father.get("status", ""),
            "mother_name": c["mother_name"],
            "units": c["units"],
            "issue_date": c["issue_date"],
            "card_type": scheme or c.get("card_type"),
            "matched": bool(matched),
            "ambiguous": ambiguous,
            "match_via": match_via,
            "name_score": round(name_score, 2) if name_score is not None else None,
            "candidates_count": len(candidates),
            "candidates_debug": candidates_debug,
        })

    # तीसरा दौर — जो ambiguous बचे, उनमें सबसे ऊँचा composite score वाला चुन लो
    for idx in ambiguous_indices:
        c, scheme, candidates = prepared[idx]
        if not candidates:
            continue
        matched, name_score = _resolve_highest(candidates, c, member_cache)
        if matched:
            results[idx]["full_rc"] = matched["rc_id"]
            results[idx]["matched"] = True
            results[idx]["ambiguous"] = False
            results[idx]["match_via"] = "fallback_highest"
            results[idx]["name_score"] = round(name_score, 2) if name_score is not None else None

    return results
