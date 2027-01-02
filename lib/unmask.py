
from __future__ import annotations

import os
import re
import time
import unicodedata
import difflib
import requests

from concurrent.futures import ThreadPoolExecutor, as_completed


# ============================================================
# CONFIGURATION
# ============================================================

KEYREGISTER_ENDPOINT = (
    "https://smartpds.up.gov.in/Epos_Spring/KeyRegister/"
    "getfpsKeyRegisterCardsList"
)

SRC_TRANS_ENDPOINT = (
    "https://smartpds.up.gov.in/Epos_Spring/sdms/SRC_Trans_Int"
)

TIMEOUT = (8, 30)
MEMBER_TIMEOUT = (8, 20)
MEMBER_FETCH_CONCURRENCY = 8
API_RETRIES = 2

NAME_MATCH_THRESHOLD = 0.78
NAME_MATCH_MARGIN = 0.12

FIELD_WEIGHTS = (0.60, 0.40)

BLANK_NAMES = {
    "", "na", "n/a", "nil", "null", "none",
    "-", "0", "x", "xx", "xxx", "nd",
    "notavailable"
}


# ============================================================
# 1. SCHEME NORMALIZATION
# ============================================================

def normalize_scheme(value):

    v = str(value or "").strip().upper()

    if any(x in v for x in (
        "AAY", "ANTYODAYA", "अन्त", "अंत"
    )):
        return "AAY"

    if "PHH" in v or "पात्र" in v:
        return "PHH"

    return ""


# ============================================================
# 2. UNIT NORMALIZATION
# ============================================================

def normalize_units(value):

    if value is None:
        return 0

    if isinstance(value, (int, float)):
        return int(value)

    value = str(value).strip()

    # Examples: 1+1 = 2, 2+2 = 4
    if re.search(r"[+,]", value):
        parts = re.findall(r"\d+", value)
        return sum(int(x) for x in parts)

    digits = re.sub(r"\D", "", value)

    return int(digits) if digits else 0


# ============================================================
# 3. FETCH SMARTPDS KEY REGISTER
# ============================================================

def fetch_key_register(
    fps_id,
    month,
    year,
    dist_code,
    afso_code
):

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

    last_error = None

    for attempt in range(API_RETRIES + 1):

        try:

            response = requests.post(
                KEYREGISTER_ENDPOINT,
                headers=headers,
                json=payload,
                timeout=TIMEOUT
            )

            response.raise_for_status()

            data = response.json()

            if str(data.get("rep_code")) != "200":
                raise RuntimeError(
                    data.get("rep_message")
                    or "Key Register API failed"
                )

            if not isinstance(data.get("data"), list):
                raise RuntimeError("Invalid Key Register response")

            records = []

            for row in data["data"]:

                rc_id = str(row.get("rc_id") or "").strip()

                if not rc_id:
                    continue

                scheme_name = row.get("scheme_name_en") or ""

                records.append({
                    "rc_id": rc_id,
                    "units": normalize_units(row.get("units")),
                    "family_head": row.get("family_head") or "",
                    "scheme_name_en": scheme_name,
                    "scheme": normalize_scheme(scheme_name),
                })

            # Remove duplicate RC records
            unique = {}

            for record in records:
                unique[record["rc_id"]] = record

            return {
                "header": data.get("heading") or data.get("header") or "",
                "records": list(unique.values())
            }

        except Exception as exc:

            last_error = exc

            if attempt < API_RETRIES:
                time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(
        f"Key Register API Error: {last_error}"
    )


# ============================================================
# 4. FETCH RC MEMBER NAMES
# ============================================================

def fetch_rc_members(rc_id, month, year):

    cookie = os.environ.get("SMARTPDS_COOKIE")
    captcha = os.environ.get("SMARTPDS_CAPTCHA")
    salt = os.environ.get("SMARTPDS_SALT")

    if not cookie:
        raise RuntimeError("SMARTPDS_COOKIE missing")

    if not captcha or not salt:
        raise RuntimeError(
            "Valid authorized CAPTCHA/SALT required"
        )

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": "https://smartpds.up.gov.in",
        "Referer": "https://smartpds.up.gov.in/src_trans_int",
        "Cookie": cookie,
    }

    payload = {
        "month": str(month),
        "year": str(year),
        "src_no": str(rc_id),
        "captcha": captcha,
        "salt": salt,
    }

    last_error = None

    for attempt in range(API_RETRIES + 1):

        try:

            response = requests.post(
                SRC_TRANS_ENDPOINT,
                headers=headers,
                json=payload,
                timeout=MEMBER_TIMEOUT
            )

            response.raise_for_status()

            data = response.json()

            if str(data.get("respcode")) != "200":
                raise RuntimeError(
                    data.get("respmsg")
                    or "SRC member API failed"
                )

            members = data.get("beneficaryMemberList")

            if not isinstance(members, list):
                raise RuntimeError("Invalid member response")

            names = []

            for member in members:

                name = str(
                    member.get("member_name_en") or ""
                ).strip()

                if name and not _is_blank_name(name):
                    names.append(name)

            return list(dict.fromkeys(names))

        except Exception as exc:

            last_error = exc

            if attempt < API_RETRIES:
                time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(
        f"SRC API Error for RC: {last_error}"
    )


# ============================================================
# 5. HINDI TO ROMAN TRANSLITERATION
# ============================================================

VOWELS = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i",
    "उ": "u", "ऊ": "u", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}

MATRAS = {
    "ा": "a", "ि": "i", "ी": "i",
    "ु": "u", "ू": "u", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o",
    "ौ": "au", "ं": "n", "ँ": "n",
    "ः": "h",
}

CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh",
    "ङ": "ng", "च": "ch", "छ": "chh",
    "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh",
    "ण": "n", "त": "t", "थ": "th",
    "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
    "म": "m", "य": "y", "र": "r",
    "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ळ": "l",
}

NUQTA_MAP = {
    "क": "q",
    "ख": "kh",
    "ग": "g",
    "ज": "z",
    "ड": "r",
    "ढ": "rh",
    "फ": "f",
}

VIRAMA = "्"
NUQTA = "\u093c"


def transliterate_hi(text):

    text = unicodedata.normalize("NFC", str(text or ""))

    out = []
    i = 0

    while i < len(text):

        ch = text[i]

        if (
            ch in NUQTA_MAP
            and i + 1 < len(text)
            and text[i + 1] == NUQTA
        ):

            out.append(NUQTA_MAP[ch])
            i += 2

            if i < len(text) and text[i] == VIRAMA:
                i += 1
                continue

            if i < len(text) and text[i] in MATRAS:
                out.append(MATRAS[text[i]])
                i += 1
                continue

            out.append("a")
            continue

        if ch in CONSONANTS:

            out.append(CONSONANTS[ch])
            i += 1

            if i < len(text) and text[i] == VIRAMA:
                i += 1
                continue

            if i < len(text) and text[i] in MATRAS:
                out.append(MATRAS[text[i]])
                i += 1
                continue

            out.append("a")
            continue

        if ch in VOWELS:
            out.append(VOWELS[ch])

        elif ch in MATRAS:
            out.append(MATRAS[ch])

        elif ch.isalnum():
            out.append(ch.lower())

        elif ch.isspace():
            out.append(" ")

        i += 1

    return "".join(out)


# ============================================================
# 6. NAME NORMALIZATION
# ============================================================

def _norm_name(text):

    text = str(text or "").lower().strip()

    text = unicodedata.normalize("NFKD", text)

    text = "".join(
        ch for ch in text
        if not unicodedata.combining(ch)
    )

    text = re.sub(r"[^a-z0-9 ]", " ", text)

    text = re.sub(r"\s+", " ", text).strip()

    return text


def _is_blank_name(name):

    raw = str(name or "").strip()

    if not raw:
        return True

    if any("\u0900" <= ch <= "\u097f" for ch in raw):
        return False

    normalized = re.sub(
        r"[^a-z0-9]",
        "",
        raw.lower()
    )

    return normalized in BLANK_NAMES


def _normalized_for_matching(name):

    name = str(name or "").strip()

    if _is_blank_name(name):
        return ""

    if any("\u0900" <= ch <= "\u097f" for ch in name):
        name = transliterate_hi(name)

    return _norm_name(name)


# ============================================================
# 7. IMPROVED NAME SIMILARITY
# ============================================================

def name_similarity(hindi_name, english_name):

    a = _normalized_for_matching(hindi_name)
    b = _normalized_for_matching(english_name)

    if not a or not b:
        return 0.0

    if a == b:
        return 1.0

    full = difflib.SequenceMatcher(
        None, a, b
    ).ratio()

    # Compare individual name tokens.
    tokens_a = a.split()
    tokens_b = b.split()

    token_scores = []

    for token_a in tokens_a:

        best = max(
            (
                difflib.SequenceMatcher(
                    None, token_a, token_b
                ).ratio()
                for token_b in tokens_b
            ),
            default=0.0
        )

        token_scores.append(best)

    token_score = (
        sum(token_scores) / len(token_scores)
        if token_scores else 0.0
    )

    return max(full, token_score)


# ============================================================
# 8. STRONG NAME MATCH
# ============================================================

def _best_member_score(name, members):

    if _is_blank_name(name) or not members:
        return 0.0

    return max(
        name_similarity(name, member)
        for member in members
    )


def _is_strong_field_match(name, members):

    if _is_blank_name(name) or not members:
        return False

    normalized_name = _normalized_for_matching(name)

    if not normalized_name:
        return False

    best_member = max(
        members,
        key=lambda member: name_similarity(name, member)
    )

    normalized_member = _normalized_for_matching(best_member)

    if not normalized_member:
        return False

    score = name_similarity(name, best_member)

    if score < NAME_MATCH_THRESHOLD:
        return False

    # First-letter protection
    if normalized_name[0] != normalized_member[0]:
        return False

    return True


# ============================================================
# 9. CANDIDATE SCORING
# ============================================================

def _candidate_scores(kr, card, member_cache):

    members = member_cache.get(kr["rc_id"])

    if members is None:
        return None

    head_name = card.get("head_name") or ""
    father_name = card.get("father_husband") or ""

    head_available = not _is_blank_name(head_name)
    father_available = not _is_blank_name(father_name)

    if not head_available or not father_available:
        return None

    head_score = _best_member_score(head_name, members)

    father_score = _best_member_score(father_name, members)

    head_strong = _is_strong_field_match(
        head_name, members
    )

    father_strong = _is_strong_field_match(
        father_name, members
    )

    strong_count = int(head_strong) + int(father_strong)

    composite = (
        FIELD_WEIGHTS[0] * head_score
        + FIELD_WEIGHTS[1] * father_score
    )

    return {
        "strong_count": strong_count,
        "composite": composite,
        "head_score": head_score,
        "father_score": father_score,
        "head_strong": head_strong,
        "father_strong": father_strong,
        "both_strong": head_strong and father_strong,
    }


# ============================================================
# 10. FINAL CANDIDATE RESOLUTION
# ============================================================

def _resolve_by_members(candidates, card, member_cache):

    scored = []

    for kr in candidates:

        scores = _candidate_scores(
            kr, card, member_cache
        )

        if scores is not None:

            scored.append((kr, scores))

    if not scored:
        return None, None

    scored.sort(
        key=lambda item: (
            -item[1]["strong_count"],
            -item[1]["composite"]
        )
    )

    best_kr, best = scored[0]

    # Both available fields must match.
    if not best["both_strong"]:
        return None, best

    if len(scored) == 1:
        return best_kr, best

    second_kr, second = scored[1]

    # If another candidate also matches both names,
    # do not automatically select one without a safe margin.
    if second["both_strong"]:

        difference = (
            best["composite"] - second["composite"]
        )

        if difference < NAME_MATCH_MARGIN:
            return None, best

    return best_kr, best


# ============================================================
# 11. MAIN MATCHING ENGINE
# ============================================================

def match_cards(cards, kr_records, month=None, year=None):

    index = {}

    # Build Key Register index
    for kr in kr_records:

        suffix = str(kr["rc_id"]).strip()[-2:]

        scheme = normalize_scheme(kr.get("scheme"))

        units = normalize_units(kr.get("units"))

        key = (suffix, scheme, units)

        index.setdefault(key, []).append(kr)

    prepared = []

    needed_rc_ids = set()

    # --------------------------------------------------------
    # PASS 1: Candidate Selection
    # --------------------------------------------------------

    for card in cards:

        masked = str(
            card.get("ration_card_no") or ""
        ).strip()

        suffix = masked[-2:] if len(masked) >= 2 else masked

        units = normalize_units(card.get("units"))

        scheme = normalize_scheme(
            card.get("card_type")
        )

        candidates = index.get(
            (suffix, scheme, units),
            []
        )

        prepared.append((card, scheme, candidates))

        # Verify every candidate, including single candidate.
        for kr in candidates:
            needed_rc_ids.add(kr["rc_id"])

    # --------------------------------------------------------
    # PASS 2: Fetch Member Names
    # --------------------------------------------------------

    member_cache = {}
    api_errors = {}

    if needed_rc_ids:

        if not month or not year:

            for rc in needed_rc_ids:
                api_errors[rc] = "Month/year missing"

        else:

            with ThreadPoolExecutor(
                max_workers=MEMBER_FETCH_CONCURRENCY
            ) as executor:

                futures = {
                    executor.submit(
                        fetch_rc_members,
                        rc,
                        month,
                        year
                    ): rc

                    for rc in needed_rc_ids
                }

                for future in as_completed(futures):

                    rc = futures[future]

                    try:

                        member_cache[rc] = future.result()

                    except Exception as exc:

                        api_errors[rc] = str(exc)

    # --------------------------------------------------------
    # PASS 3: Final Verification
    # --------------------------------------------------------

    results = []

    for card, scheme, candidates in prepared:

        matched = None
        ambiguous = False

        name_score = None
        father_score = None

        match_via = ""

        if not candidates:

            status = "UNMATCHED"

            reason = "No candidate found"

        elif any(
            kr["rc_id"] in api_errors
            for kr in candidates
        ):

            status = "API_ERROR"

            reason = "One or more candidate APIs failed"

        elif (
            _is_blank_name(card.get("head_name"))
            or _is_blank_name(card.get("father_husband"))
        ):

            status = "PENDING_VERIFICATION"

            reason = "Head/Father name missing"

        else:

            matched, scores = _resolve_by_members(
                candidates,
                card,
                member_cache
            )

            if matched:

                status = "VERIFIED_MATCH"

                reason = "Head and Father/Husband both matched"

                match_via = "member_name"

                name_score = round(
                    scores["head_score"], 3
                )

                father_score = round(
                    scores["father_score"], 3
                )

            elif len(candidates) > 1:

                status = "AMBIGUOUS"

                ambiguous = True

                reason = "No uniquely verified candidate"

                if scores:

                    name_score = round(
                        scores["head_score"], 3
                    )

                    father_score = round(
                        scores["father_score"], 3
                    )

            else:

                status = "PENDING_VERIFICATION"

                reason = "Single candidate failed name verification"

                if scores:

                    name_score = round(
                        scores["head_score"], 3
                    )

                    father_score = round(
                        scores["father_score"], 3
                    )

        results.append({

            "cr": card.get("cr"),

            "masked_rc": card.get("ration_card_no"),

            "full_rc": (
                matched["rc_id"] if matched else ""
            ),

            "head_name": card.get("head_name"),

            "father_husband": card.get("father_husband"),

            # Mother name intentionally excluded from matching.

            "units": card.get("units"),

            "issue_date": card.get("issue_date"),

            "card_type": scheme,

            "matched": bool(matched),

            "ambiguous": ambiguous,

            "status": status,

            "reason": reason,

            "match_via": match_via,

            "name_score": name_score,

            "father_score": father_score,

            "candidates_count": len(candidates),

        })

    return results
