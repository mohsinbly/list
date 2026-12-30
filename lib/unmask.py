"""NFSA मास्क्ड RC + SmartPDS Key Register → Full RC मैचिंग।"""
from __future__ import annotations

import os
import re
import json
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
    """SmartPDS Key Register — पूरी RC सूची (full RC) लाता है।"""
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


def _prefix(masked: str) -> str:
    return (masked or "").strip()[:4]


def _suffix(rc: str) -> str:
    return (rc or "").strip()[-2:]


def match_cards(cards, kr_records):
    """हर NFSA कार्ड के लिए suffix + units (+ prefix) से Key Register RC खोजता है।"""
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

        candidates = index.get((scheme, suffix, units), [])
        if not candidates:
            # Scheme न मिले तो किसी भी scheme में देखें
            loose = []
            for (sc, sf, un), lst in index.items():
                if sf == suffix and un == units:
                    loose.extend(lst)
            candidates = loose

        matched = None
        ambiguous = False
        if len(candidates) == 1:
            matched = candidates[0]
        elif len(candidates) > 1:
            pref = _prefix(masked)
            narrowed = [k for k in candidates if k["rc_id"].startswith(pref)]
            if len(narrowed) == 1:
                matched = narrowed[0]
            else:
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
        })
    return results
