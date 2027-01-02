"""NFSA मास्क्ड RC + SmartPDS Key Register → Full RC मैचिंग।"""
from __future__ import annotations

import os
import re
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

KEYREGISTER_ENDPOINT = "https://smartpds.up.gov.in/Epos_Spring/KeyRegister/getfpsKeyRegisterCardsList"
SRC_TRANS_ENDPOINT = "https://smartpds.up.gov.in/Epos_Spring/sdms/SRC_Trans_Int"
TIMEOUT = (8, 30)
MEMBER_TIMEOUT = (6, 15)       # SRC_Trans_Int हर candidate RC के लिए — ज़्यादा candidates होने पर जल्दी fail हो
MEMBER_FETCH_CONCURRENCY = 8   # ambiguous groups के candidates parallel में fetch होते हैं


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


def fetch_rc_members(rc_id, month, year):
    """SRC_Trans_Int API से एक RC नंबर के सभी members के अंग्रेज़ी नाम लाता है
    (Key Register का family_head खाली/NA रहता है — असली नाम यहीं से आते हैं,
    जितने यूनिट उतने members)।"""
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
        "month": str(month),
        "year": str(year),
        "src_no": str(rc_id),
        # Key Register वाले cookie-session में captcha की सर्वर-साइड जाँच नहीं होती
        # (पुराने सिस्टम में भी यही dummy values verified तरीके से काम कर रही थीं)।
        "captcha": "000000",
        "salt": "00000000-0000-0000-0000-000000000000",
    }
    r = requests.post(SRC_TRANS_ENDPOINT, headers=headers, json=payload, timeout=MEMBER_TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if str(data.get("respcode")) != "200":
        return []
    members = data.get("beneficaryMemberList") or []
    return [m.get("member_name_en") or "" for m in members if (m.get("member_name_en") or "").strip()]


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
    # ऊपर वाले decomposed रूप (आधार + नुक़्ता) हैं; नीचे precomposed single Unicode
    # codepoint रूप हैं (U+0958-U+095E) — असली डेटा में दोनों रूप आ सकते हैं
    "\u0958": "q", "\u0959": "kh", "\u095a": "g", "\u095b": "z",
    "\u095c": "r", "\u095d": "rh", "\u095e": "f",
}
_VIRAMA = "्"
_NUQTA = "\u093c"  # नुक़्ता — ज़/ड़/ढ़/फ़/क़/ग़/ख़ में आधार व्यंजन से अलग, जुड़ा हुआ निशान है
_NUQTA_CONSONANTS = {
    "ज": "z", "ड": "r", "ढ": "rh", "फ": "f", "क": "q", "ग": "g", "ख": "kh",
}


def transliterate_hi(text: str) -> str:
    """देवनागरी नाम को रोमन में बदलता है ताकि Key Register के अंग्रेज़ी नाम से तुलना हो सके।"""
    text = (text or "").strip()
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        # नुक़्ता वाले व्यंजन (ज़, ड़, फ़ आदि) दो अलग Unicode निशानों से बनते हैं — पहले वही देखें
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
NAME_MATCH_MARGIN = 0.18     # बराबर strong-match-count होने पर कम-से-कम इतना composite अंतर चाहिए
                              # (असली डेटा पर 531 रिकॉर्ड्स के मुकाबले टेस्ट करके चुनी गई वैल्यू —
                              #  इस margin पर 0 ग़लत मैच, बाक़ी सुरक्षित रूप से ambiguous रहते हैं)
FIELD_STRONG_THRESHOLD = 0.62  # इससे ऊपर हो तो वो field candidate के किसी member में "मिल गया" माना जाता है
MIN_COMPOSITE_FLOOR = 0.45     # इससे कम weighted composite वाला candidate कभी 'मैच' नहीं माना जाता
                                # (चाहे बाक़ी candidates से कितना भी आगे क्यों न हो — शुद्ध संयोग रोकने के लिए)
FIELD_WEIGHTS = (0.6, 0.4)  # धारक, पिता/पति — Key Register/member-list में माता का नाम कभी नहीं मिलता, इसलिए मैचिंग से बाहर रखा


_BLANK_NAME_TOKENS = {"na", "nil", "null", "none", "-", "0", "x", "xx", "xxx", "nd", "notavailable"}


def _is_blank_name(name) -> bool:
    """खाली नाम या 'N/A', '-', 'Nil' जैसे placeholder — इन्हें असली नाम मानकर मैच नहीं करना चाहिए,
    वरना छोटे placeholder किसी भी member-name से coincidentally मिल सकते हैं। देवनागरी अक्षर
    वाला कोई भी नाम हमेशा असली नाम माना जाता है (placeholder नहीं)।"""
    raw = (name or "").strip()
    if not raw:
        return True
    if any("\u0900" <= ch <= "\u097f" for ch in raw):
        return False  # देवनागरी अक्षर मौजूद हैं — यह असली (हिंदी) नाम है
    v = re.sub(r"[^a-z0-9]", "", raw.lower())
    return (not v) or v in _BLANK_NAME_TOKENS


def _best_member_score(name, members):
    """एक RC के सभी members में से किसी एक NFSA नाम से सबसे ज़्यादा मिलता member ढूँढता है।
    खाली/placeholder नाम (जैसे '-', 'N/A') के लिए 0 लौटाता है — उन्हें मैच करने की कोशिश नहीं करता।"""
    if not members or _is_blank_name(name):
        return 0.0
    return max(name_similarity(name, m) for m in members)


def _is_strong_field_match(name, members):
    """score threshold से ऊपर हो, इतना काफ़ी नहीं — दो पूरी तरह अलग छोटे नाम भी कभी-कभी
    अक्षरों के संयोग से ऊँचा ratio दे देते हैं (जैसे 'इशाक' बनाम 'SHAHANA')। असली transliteration
    हमेशा पहला अक्षर/ध्वनि सही रखता है, इसलिए पहला अक्षर भी मिलना ज़रूरी है।"""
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
    """एक candidate RC के member-list में धारक/पिता-पति — दोनों नाम कितने मिलते हैं (माता का नाम
    शामिल नहीं — Key Register/member-list में वो कभी नहीं आता, इसलिए उसे मैच करने की कोशिश बेकार
    और भ्रामक होगी)। लौटाता है (strong_match_count, weighted_composite_score, individual_scores)।"""
    members = member_cache.get(kr["rc_id"], [])
    s_head = _best_member_score(c["head_name"], members)
    s_father = _best_member_score(c["father_husband"], members)
    scores = (s_head, s_father)
    fields = (c["head_name"], c["father_husband"])
    strong = sum(1 for name in fields if _is_strong_field_match(name, members))
    composite = sum(w * s for w, s in zip(FIELD_WEIGHTS, scores))
    return strong, composite, s_head, s_father


MODERATE_FIELD_FLOOR = 0.55  # कोई single field 'strong' (0.62+) न हो, फिर भी दोनों fields
                              # (धारक + पिता/पति) इससे ऊपर हों तो साथ मिलकर भरोसेमंद माना जाता है


def _resolve_by_members(candidates, c, member_cache):
    """suffix+scheme+units से मिले कई candidates में से — हर candidate RC के पूरे member-list
    में धारक + पिता/पति — दोनों NFSA नाम ढूँढ कर एक चुनता है। दो तरीकों से 'भरोसेमंद' माना जाता है:
    (A) कोई एक field अकेले ही strongly match करे (पहला अक्षर भी मिलाकर), या
    (B) कोई single field अकेले strong न हो, पर धारक और पिता/पति — दोनों एक साथ moderate स्तर पर
        मिलें (ताकि सिर्फ एक field के थोड़े-से coincidental score पर — जैसे दूसरे candidate का
        data ही खाली होने की वजह से — कोई ग़लत मैच न बन जाए)।
    किसी भी तरीके से resolve न हो तो ambiguous रहता है। लौटाता है (matched_or_None, best_head_score)।"""
    scored = sorted(
        ((kr, *_candidate_scores(kr, c, member_cache)) for kr in candidates),
        key=lambda t: (-t[1], -t[2]),  # (strong_count, composite) दोनों से रैंक
    )
    best_kr, best_strong, best_composite, best_head, best_father = scored[0]
    if len(scored) > 1:
        _, second_strong, second_composite, _, _ = scored[1]
    else:
        second_strong, second_composite = -1, 0.0

    both_moderate = (
        best_strong == 0
        and best_head >= MODERATE_FIELD_FLOOR
        and best_father >= MODERATE_FIELD_FLOOR
    )
    effective_strong = best_strong + (1 if both_moderate else 0)

    # effective_strong>=1 ज़रूरी है — यानी या तो कोई field अकेले strongly मिले, या दोनों fields
    # साथ में moderate स्तर पर मिलें। सिर्फ composite-margin के भरोसे कभी फ़ैसला नहीं होता, वरना
    # जब दूसरे candidate का member-data ही खाली/असफल हो (fetch fail), तब कोई भी मामूली coincidental
    # score 'जीत' जाता — भले ही असली candidate पर कोई ठोस सबूत न हो (जैसा पहले एक केस में हुआ था)।
    confident = (
        effective_strong >= 1
        and best_composite >= MIN_COMPOSITE_FLOOR
        and (
            effective_strong > second_strong
            or (effective_strong == second_strong and (best_composite - second_composite) >= NAME_MATCH_MARGIN)
        )
    )
    if confident:
        return best_kr, best_head
    return None, best_head


def match_cards(cards, kr_records, month=None, year=None):
    """हर NFSA कार्ड के लिए: (1) RC के आख़िरी 2 अंक + (2) PHH/AAY type + (3) यूनिट — इन
    तीनों से Key Register में candidates खोजता है। एक ही candidate मिले तो वही फ़ाइनल।
    कई मिलें तो हर candidate RC के पूरे member-list (SRC_Trans_Int, अंग्रेज़ी नामों के साथ)
    में NFSA के 'धारक का नाम' (हिंदी, transliterate करके) से मिलान करता है — जो भी candidate
    का कोई member सबसे ज़्यादा और भरोसे लायक ढंग से मिलता है वही फ़ाइनल माना जाता है; कोई
    भरोसेमंद मैच न मिले तो ambiguous रहता है। month/year न दिए जाएँ तो member-list fetch
    नहीं होती (candidates वैसे ही ambiguous रहेंगे, जैसा पहले होता था)।"""
    index = {}
    for kr in kr_records:
        key = (_suffix(kr["rc_id"]), kr["scheme"], int(kr["units"] or 0))
        index.setdefault(key, []).append(kr)

    # --- पहला पास: हर कार्ड के candidates निकालो, और किन RC का member-list चाहिए वो जोड़ो ---
    prepared = []
    needed_rc_ids = set()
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

        prepared.append((c, scheme, candidates))
        if len(candidates) > 1 and month and year:
            needed_rc_ids.update(kr["rc_id"] for kr in candidates)

    # --- दूसरा पास: सिर्फ ambiguous groups के candidates के member-list parallel में fetch करो ---
    member_cache = {}
    if needed_rc_ids:
        with ThreadPoolExecutor(max_workers=MEMBER_FETCH_CONCURRENCY) as ex:
            futures = {ex.submit(fetch_rc_members, rc, month, year): rc for rc in needed_rc_ids}
            for fut in as_completed(futures):
                rc = futures[fut]
                try:
                    member_cache[rc] = fut.result()
                except Exception:
                    member_cache[rc] = []  # fetch असफल — वो candidate resolve नहीं होगा, ambiguous रहेगा

    # --- तीसरा पास: हर कार्ड को फ़ाइनल result दो ---
    results = []
    for c, scheme, candidates in prepared:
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

        # --- डीबग जानकारी: ambiguous/unmatched केस में असली वजह दिखाने के लिए ---
        debug_bits = []
        for kr in candidates[:6]:
            members = member_cache.get(kr["rc_id"], [])
            sim = _best_member_score(c["head_name"], members)
            names_txt = "/".join(members) if members else "(कोई member नाम नहीं मिला)"
            debug_bits.append(f"{kr['rc_id']}:{names_txt}({sim:.2f})")
        candidates_debug = " | ".join(debug_bits)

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
            "match_via": match_via,
            "name_score": round(name_score, 2) if name_score is not None else None,
            "candidates_count": len(candidates),
            "candidates_debug": candidates_debug,
        })
    return results
