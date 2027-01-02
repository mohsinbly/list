"""English → Hindi (Devanagari) नाम रूपांतरण — 4-स्तरीय प्रणाली।"""
from __future__ import annotations

import re

# ============================================================
# 1. VERIFIED DICTIONARY (सत्यापित नाम)
# ============================================================
VERIFIED_DICT = {
    "shahjahan": "शाहजहां",
    "shahjaha": "शाहजहां",
    "savitri": "सावित्री",
    "savita": "सविता",
    "anjum": "अंजुम",
    "nisha": "निशा",
    "raina": "रैना",
    "sunita": "सुनीता",
    "ram": "राम",
    "shyam": "श्याम",
    "mohan": "मोहन",
    "sohan": "सोहन",
    "radha": "राधा",
    "sita": "सीता",
    "gita": "गीता",
    "pooja": "पूजा",
    "puja": "पूजा",
    "neha": "नेहा",
    "rekha": "रेखा",
    "meena": "मीना",
    "kamla": "कमला",
    "shanti": "शांति",
    "kiran": "किरण",
    "asha": "आशा",
    "usha": "उषा",
    "ravi": "रवि",
    "raju": "राजू",
    "sonu": "सोनू",
    "monu": "मोनू",
    "babu": "बाबू",
    "khan": "खान",
    "ali": "अली",
    "ahmad": "अहमद",
    "ahmed": "अहमद",
    "mohammad": "मोहम्मद",
    "mohd": "मोहम्मद",
    "mohammed": "मोहम्मद",
    "rahim": "रहीम",
    "karim": "करीम",
    "rashid": "राशिद",
    "saleem": "सलीम",
    "salim": "सलीम",
    "nasir": "नासिर",
    "naseer": "नसीर",
    "shakir": "शाकिर",
    "shakeel": "शकील",
    "javed": "जावेद",
    "javid": "जावेद",
    "iqbal": "इकबाल",
    "arif": "आरिफ",
    "asif": "आसिफ",
    "tariq": "तारिक",
    "tarik": "तारिक",
    "yusuf": "यूसुफ",
    "yousuf": "यूसुफ",
    "ibrahim": "इब्राहिम",
    "ismail": "इस्माइल",
    "ismael": "इस्माइल",
    "ayesha": "आयशा",
    "aisha": "आयशा",
    "fatima": "फातिमा",
    "fatma": "फात्मा",
    "zainab": "जैनब",
    "zaynab": "जैनब",
    "khatoon": "खातून",
    "bano": "बानो",
    "begum": "बेगम",
    "bi": "बी",
    "devi": "देवी",
    "kumari": "कुमारी",
    "singh": "सिंह",
    "yadav": "यादव",
    "sharma": "शर्मा",
    "verma": "वर्मा",
    "gupta": "गुप्ता",
    "ansari": "अंसारी",
    "qureshi": "कुरैशी",
    "kureshi": "कुरैशी",
    "saifi": "सैफी",
    "tyagi": "त्यागी",
    "prajapati": "प्रजापति",
    "maurya": "मौर्य",
    "chauhan": "चौहान",
    "rathore": "राठौर",
    "sahu": "साहू",
    "sahani": "साहनी",
    "mobeen": "मोबीन",
    "nasreen": "नसरीन",
    "parveen": "परवीन",
    "parvin": "परवीन",
    "perveen": "परवीन",
    "shaheen": "शाहीन",
    "shabnam": "शबनम",
    "mumtaz": "मुमताज",
    "guddi": "गुड्डी",
    "aarti": "आरती",
    "arti": "आरती",
    "bhagwati": "भगवती",
    "durga": "दुर्गा",
    "laxmi": "लक्ष्मी",
    "lakshmi": "लक्ष्मी",
    "saraswati": "सरस्वती",
    "parvati": "पार्वती",
    "ganga": "गंगा",
    "yamuna": "यमुना",
    "kavita": "कविता",
    "poonam": "पूनम",
    "payal": "पायल",
    "priya": "प्रिया",
    "preeti": "प्रीति",
    "priti": "प्रीति",
    "anjali": "अंजलि",
    "anju": "अंजू",
    "kajal": "काजल",
    "sapna": "सपना",
    "swapna": "स्वप्ना",
    "naina": "नैना",
    "neelam": "नीलम",
    "sabina": "सबीना",
    "shabina": "शबीना",
    "rubina": "रूबीना",
    "shabana": "शबाना",
    "farida": "फरीदा",
    "hamida": "हमीदा",
    "rashida": "रशीदा",
    "wahida": "वाहिदा",
    "shahida": "शाहिदा",
    "majida": "माजिदा",
    "najma": "नजमा",
    "nazma": "नज़मा",
    "najama": "नजमा",
    "resham": "रेशम",
    "naseem": "नसीम",
    "nasim": "नसीम",
    "nazeem": "नज़ीम",
    "farhana": "फरहाना",
    "farahana": "फरहाना",
    "rukhsar": "रुखसार",
    "rukhsana": "रुखसाना",
    "ruksana": "रुकसाना",
    "shama": "शमा",
    "shamim": "शमीम",
    "noor": "नूर",
    "jahan": "जहाँ",
    "jaha": "जहाँ",
    "jaha": "जहाँ",
    "bibi": "बीबी",
    "be": "बे",
}

# ============================================================
# 2. TRANSLITERATION ENGINE (फ़ोनेटिक नियम)
# ============================================================

# बहु-अक्षर ध्वनियाँ (पहले मिलान)
_DIGRAPHS = {
    "chh": "छ", "ch": "च", "sh": "श", "ssh": "ष",
    "kh": "ख", "gh": "घ", "th": "थ", "dh": "ध",
    "ph": "फ", "bh": "भ", "jh": "झ", "zh": "ज़",
    "ng": "ंग", "ny": "ञ", "aa": "ा", "ee": "ी",
    "oo": "ू", "ai": "ै", "au": "ौ", "ou": "ौ",
    "ea": "ी", "ei": "े", "oa": "ो", "ue": "ू",
    "ie": "ी", "ia": "िया", "ua": "ुआ", "ya": "्या",
}

_SINGLE = {
    "a": "अ", "b": "ब", "c": "क", "d": "द", "e": "ए",
    "f": "फ़", "g": "ग", "h": "ह", "i": "इ", "j": "ज",
    "k": "क", "l": "ल", "m": "म", "n": "न", "o": "ओ",
    "p": "प", "q": "क़", "r": "र", "s": "स", "t": "त",
    "u": "उ", "v": "व", "w": "व", "x": "क्स", "y": "य",
    "z": "ज़",
}

# स्वर अक्षर (व्यंजन के बाद मात्रा नहीं, अलग स्वर)
_VOWELS = set("aeiou")

# देवनागरी स्वर मात्राएँ (व्यंजन के बाद जोड़ने के लिए)
_MATRA_MAP = {
    "a": "",      # व्यंजन के बाद 'a' — मूल रूप (अकार)
    "aa": "ा",
    "i": "ि",
    "ee": "ी",
    "u": "ु",
    "oo": "ू",
    "e": "े",
    "ai": "ै",
    "o": "ो",
    "au": "ौ",
}


def _en_to_hi_candidates(word: str) -> list[str]:
    """एक अंग्रेज़ी शब्द के लिए 2-3 संभावित हिंदी रूप देता है।
    यह नियम-आधारित है — 100% सटीकता की गारंटी नहीं, इसलिए हर रूप 'Manual Review' रहेगा।"""
    w = (word or "").strip().lower()
    if not w:
        return []

    # पहला रूप — सीधा नियम-आधारित transliteration
    candidates = []

    def convert(strict_vowels=False):
        out = []
        i, n = 0, len(w)
        while i < n:
            # digraph check
            matched = False
            for length in (4, 3, 2):
                if i + length <= n:
                    chunk = w[i:i + length]
                    if chunk in _DIGRAPHS:
                        out.append(_DIGRAPHS[chunk])
                        i += length
                        matched = True
                        break
            if matched:
                continue
            ch = w[i]
            if ch in _VOWELS:
                out.append(_SINGLE.get(ch, ""))
            else:
                # व्यंजन
                out.append(_SINGLE.get(ch, ""))
                # अगली ध्वनि अगर स्वर है तो मात्रा के रूप में जोड़ें
                if i + 1 < n and w[i + 1] in _VOWELS:
                    vowel = w[i + 1]
                    # दो-अक्षर स्वर (aa, ee, oo, ai, au) पहले देखें
                    if i + 2 < n and w[i + 1:i + 3] in ("aa", "ee", "oo", "ai", "au"):
                        out.append(_MATRA_MAP[w[i + 1:i + 3]])
                        i += 2
                    else:
                        matra = _MATRA_MAP.get(vowel, "")
                        out.append(matra)
                        i += 1
            i += 1
        return "".join(out)

    # रूप 1: सामान्य
    candidates.append(convert())

    # रूप 2: अंतिम 'a' को हटाकर (जैसे 'shahjahan' → 'शाहजहान' vs 'शाहजहां')
    if w.endswith("a"):
        alt = w[:-1]
        candidates.append(_en_to_hi_candidates_simple(alt))

    # रूप 3: 'z' को 'ज' के रूप में (जैसे 'zainab' → 'जैनब' या 'ज़ैनब')
    if "z" in w:
        alt = w.replace("z", "j")
        candidates.append(_en_to_hi_candidates_simple(alt))

    # डुप्लिकेट हटाएँ
    seen = set()
    unique = []
    for c in candidates:
        if c and c not in seen:
            seen.add(c)
            unique.append(c)
    return unique[:3]


def _en_to_hi_candidates_simple(w: str) -> str:
    """सरल transliteration (बिना अतिरिक्त variants)।"""
    out = []
    i, n = 0, len(w)
    while i < n:
        matched = False
        for length in (4, 3, 2):
            if i + length <= n:
                chunk = w[i:i + length]
                if chunk in _DIGRAPHS:
                    out.append(_DIGRAPHS[chunk])
                    i += length
                    matched = True
                    break
        if matched:
            continue
        ch = w[i]
        out.append(_SINGLE.get(ch, ""))
        i += 1
    return "".join(out)


# ============================================================
# 3. PUBLIC API
# ============================================================

def convert_name(english_name: str) -> dict:
    """अंग्रेज़ी नाम को हिंदी में बदलने का मुख्य function।

    लौटाता है:
    {
        "input": "Shahjahan",
        "status": "verified" | "manual_review",
        "candidates": [{"hindi": "शाहजहां", "status": "verified"}],
        ...
    }
    """
    raw = (english_name or "").strip()
    if not raw:
        return {"input": raw, "status": "empty", "candidates": []}

    key = re.sub(r"[^a-z]", "", raw.lower())

    # 1) Dictionary check
    if key in VERIFIED_DICT:
        return {
            "input": raw,
            "status": "verified",
            "candidates": [{"hindi": VERIFIED_DICT[key], "status": "verified"}],
            "note": "Dictionary से सत्यापित"
        }

    # 2) Transliteration से 2-3 विकल्प
    word_candidates = _en_to_hi_candidates(raw)

    # 3) हर विकल्प "Manual Review" के रूप में चिह्नित
    candidates = [
        {"hindi": c, "status": "manual_review"}
        for c in word_candidates
    ]

    return {
        "input": raw,
        "status": "manual_review",
        "candidates": candidates,
        "note": "Dictionary में नहीं — कृपया सही वर्तनी चुनकर Verified करें"
    }


def add_to_dictionary(english_name: str, hindi_name: str) -> bool:
    """उपयोगकर्ता द्वारा चुने गए नाम को Dictionary में जोड़ें (runtime)।
    स्थायी रूप से जोड़ने के लिए VERIFIED_DICT में manually जोड़ें।"""
    key = re.sub(r"[^a-z]", "", (english_name or "").lower())
    if not key or not hindi_name:
        return False
    VERIFIED_DICT[key] = hindi_name
    return True
