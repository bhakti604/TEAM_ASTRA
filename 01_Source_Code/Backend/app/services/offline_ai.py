"""Offline mode: what runs when no Gemini key is configured, and in the quota-free drill / Kavach.

It is NOT a language model and never pretends to be one (audit label "offline-rules-v2"):
- a small trilingual glossary (en / hi / mr, plus romanised Hindi) maps words to CONCEPTS;
- classification, search and duplicate matching work on those concepts, so a Marathi and an English
  complaint about the same drain are comparable;
- an unknown problem is reported as unknown (gate R0 -> a human), never guessed;
- work orders use the fixed template; "Ask the district" answers a set of question shapes and says so when
  it does not understand; speech cannot be transcribed and is refused.

The fake_ai module is different: a deterministic stand-in for unit tests only.
"""
import hashlib
import re
import time

import numpy as np
from pydantic import BaseModel

from app.services.geo import LOCALITY_ALIASES, TALUKA_COORDS, find_taluka_in_text, without_landmark
from app.services.llm import LLMError, LLMResult
from app.services.safety_terms import injection_matches, sensitive_matches

MODEL_NAME = "offline-rules-v2"


class OfflineUnsupported(LLMError):
    """Offline mode cannot do this task; the message is safe to show to the user."""


# concept -> trigger words. ASCII words match at a word start; Devanagari as substrings (suffixes attach).
CONCEPTS: dict[str, list[str]] = {
    "pothole": ["pothole", "pot hole", "khadda", "khadde", "gaddha", "खड्ड", "गड्ढ", "गड्ड", "खड्डे", "khaddyan"],
    "road": ["road", "street surface", "rasta", "raste", "rastya", "sadak", "रस्त", "रास्त", "सड़क", "सडक"],
    "footpath": ["footpath", "sidewalk", "pavement", "फुटपाथ", "पदपथ", "पादचारी"],
    "pipe": ["pipe", "पाइप", "पाईप", "जलवाहिनी", "नलिका"],
    "leak": ["leak", "burst", "गळत", "फुटल", "फुटली", "रिसाव", "लीक", "फूट गई", "फट गई"],
    "water": ["water", "paani", "pani ", "पाणी", "पाण्या", "पानी", "जल ", "नळ", "नल "],
    "shortage": ["no water", "not coming", "yet nahi", "irregular", "shortage", "supply", "nahi aa", "येत नाही", "नहीं आ", "नही आ", "पुरवठा",
                 "आपूर्ति", "सप्लाई", "टंचाई", "किल्लत", "बंद आहे", "अनियमित"],
    "dirty_water": ["contaminat", "dirty water", "muddy", "unusual smell", "unusual colour", "water quality", "smells", "yellow water",
                    "दूषित", "गढूळ", "गंदा पानी", "घाण पाणी", "अशुद्ध", "मैला पानी", "पिवळे पाणी"],
    "garbage": ["garbage", "waste", "trash", "dustbin", "dust bin", "डस्टबिन", "rubbish", "litter", "kachra", "kachara", "कचर", "कूड़", "कूड", "घाण साच"],
    "not_collected": ["not collected", "not been collected", "not picked", "did not visit", "uncollected", "collection", "not lifted",
                      "uchalla", "uchalat", "uthaya", "उचलला", "उचलत", "उठाया", "नहीं उठ", "घंटागाडी", "कचरा गाडी", "कूड़ा गाड़ी"],
    "dumping": ["dump", "thrown", "open plot", "litter", "accumulat", "टाकत", "टाकला", "फेंक", "ढीग", "ढेर", "उघड्यावर"],
    "drain": ["drain", "gutter", "sewage", "sewer", "nali ", "naali", "gatar", "गटार", "नाली", "नाला", "नाल्या", "सीवर", "सांडपाणी"],
    "blocked": ["block", "overflow", "choke", "clog", "stagnat", "tumbl", "तुंब", "जाम", "भरल", "ओसंड", "भर गय", "उफन"],
    "streetlight": ["streetlight", "street light", "street lamp", "lamp post", "light pole", "bijli ka khamba", "पथदिव", "दिवे", "दिवा",
                    "स्ट्रीट लाइट", "स्ट्रीटलाइट", "स्ट्रीट लाईट", "बत्ती", "लाईट", "लाइट"],
    "wire": ["live wire", "exposed wire", "hanging wire", "open wire", "naked wire", "electrical cable", "electric wire", "electric shock",
             "sparking", "khula taar", "khuli taar", "bijli ka taar", "wire tut", "taar tut", "tar tut", "wire hang", "wire is hang", "wire is ly", "wire broke", "wire is brok", "wire fell", "wire has fallen", "shock from", "got a shock", "touching the wire", "उघडी तार", "वीज तार", "विजेची तार", "खुला तार", "बिजली का तार", "करंट", "शॉक"],
    "power": ["power cut", "powercut", "power supply", "outage", "no electricity", "light geli", "light gayi", "light nahi", "bijli nahi", "bijli gayi", "vij nahi", "vij geli", "load shedding",
              "voltage", "transformer", "वीज नाही", "वीज गेली", "वीजपुरवठा", "बिजली नहीं", "बिजली गई", "बिजली गुल", "बिजली की आपूर्ति", "लाइट गेली", "लाईट गेली", "लाइट नहीं", "लोडशेडिंग", "व्होल्टेज", "वोल्टेज", "ट्रान्सफॉर्मर", "ट्रांसफार्मर"],
    "hospital": ["health centre", "health center", "hospital", "phc", "clinic", "doctor", "medicine", "आरोग्य केंद्र", "दवाखान", "रुग्णालय",
                 "अस्पताल", "स्वास्थ्य केंद्र", "डॉक्टर", "औषध", "दवाई", "दवा "],
    "toilet": ["toilet", "latrine", "washroom", "sanitation", "शौचालय", "स्वच्छतागृह", "मुतारी"],
    "certificate": ["certificate", "dakhla", "praman", "दाखल", "प्रमाणपत्र", "प्रमाण पत्र"],
    "land_record": ["land record", "7/12", "satbara", "mutation", "survey number", "सातबारा", "७/१२", "फेरफार", "जमीन नोंद", "भूमि अभिलेख",
                    "खतौनी", "जमीन का रिकॉर्ड", "जमीन के कागज"],
    "panchayat": ["panchayat", "gramsevak", "sarpanch", "ग्रामपंचायत", "पंचायत", "ग्रामसेवक", "सरपंच"],
    "park": ["park", "garden", "playground", "उद्यान", "बाग", "बगीच", "मैदान", "पार्क"],
    "scheme": ["scheme", "pension", "subsidy", "yojana", "beneficiar", "योजन", "पेन्शन", "पेंशन", "अनुदान", "निराधार", "लाभार्थी"],
    "school": ["school", "classroom", "शाळ", "वर्गखोली", "स्कूल", "विद्यालय", "पाठशाला"],
    "bus": ["bus stop", "bus shelter", "bus service", "public transport", "bus is not", "bus does not", "बस स्टॉप", "बसथांब", "बस थांब",
            "एसटी बस", "बस सेवा", "बस नहीं", "बस येत"],
    "agriculture": ["agricultur", "crop", "fertili", "farming advice", "seeds", "पीक", "पिका", "शेती", "कृषी", "कृषि", "फसल", "खत ", "बियाणे", "बीज"],
    "canal": ["canal", "irrigation", "कालव", "सिंचन", "नहर", "पाटबंधारे"],
    "vet": ["veterinar", "cattle", "livestock", "buffalo", "पशु", "जनावर", "मवेशी", "गाय", "म्हैस", "भैंस"],
    "ration": ["ration", "fair price shop", "रेशन", "राशन", "स्वस्त धान्य"],
    "flood": ["flood", "waterlog", "storm", "water entered", "inundat", "पूर ", "पुराचे", "पुरामुळे", "बाढ़", "शिरल", "घुस गया", "वादळ", "जलभराव", "तूफान"],
    "wrong_dept": ["wrong department", "wrong office", "चुकीच्या विभाग", "गलत विभाग"],
    "repeated": ["again and again", "repeatedly", "recurred", "same issue", "several times", "वारंवार", "पुन्हा पुन्हा", "बार बार", "बार-बार"],
    "damaged": ["damag", "broken", "crack", "collapsed", "repair", "तुटल", "मोडल", "खराब", "टूट", "दुरुस्त", "मरम्मत"],
    "off": ["not working", "switched off", "is off", "are off", "dark", "बंद", "अंधार", "अंधेरा", "नहीं जल", "लागत नाही"],
    "delay": ["pending", "delay", "not received", "not been updated", "waiting for", "मिळाल", "मिळत नाही", "प्रलंबित", "नहीं मिल", "लंबित", "उशीर"],
}

# English phrase shown to the officer for each concept.
LABEL = {"dirty_water": "dirty water", "not_collected": "not collected", "land_record": "land record", "wrong_dept": "wrong department",
         "wire": "electric wire hazard", "hospital": "health centre", "vet": "animals / veterinary", "off": "not working", "repeated": "repeated issue",
         "shortage": "supply problem", "power": "electricity supply"}

# (category, score, concepts that must ALL be present). The best-scoring rule of each category counts.
RULES: list[tuple[str, float, tuple[str, ...]]] = [
    ("C001", 3.5, ("pothole",)), ("C001", 2.6, ("road", "damaged")), ("C002", 3.6, ("footpath",)),
    ("C003", 3.8, ("pipe", "leak")), ("C003", 3.3, ("water", "leak")), ("C003", 3.0, ("pipe", "damaged")),
    ("C004", 3.1, ("water", "shortage")), ("C005", 3.6, ("dirty_water",)),
    ("C006", 3.7, ("garbage", "not_collected")), ("C006", 2.7, ("garbage",)), ("C007", 3.8, ("garbage", "dumping")),
    ("C008", 4.0, ("drain", "blocked")), ("C008", 3.1, ("drain",)),
    ("C009", 3.6, ("streetlight",)), ("C010", 5.0, ("wire",)),
    ("C011", 3.2, ("hospital",)), ("C012", 3.4, ("toilet",)), ("C013", 3.6, ("certificate",)),
    ("C014", 3.8, ("land_record",)), ("C015", 2.8, ("panchayat",)), ("C016", 2.4, ("park",)), ("C016", 3.2, ("park", "damaged")),
    ("C019", 3.6, ("scheme",)), ("C020", 2.4, ("school",)), ("C020", 4.2, ("school", "damaged")), ("C020", 4.2, ("school", "toilet")),
    ("C021", 3.4, ("bus",)), ("C022", 3.2, ("agriculture",)), ("C023", 3.8, ("canal",)), ("C024", 3.4, ("vet",)),
    ("C025", 3.8, ("ration",)), ("C027", 4.1, ("flood",)), ("C028", 5.0, ("wrong_dept",)), ("C029", 2.6, ("repeated",)),
]
SENSITIVE_CATEGORY = [("electrical_hazard", "C010"), ("child_safety", "C018"), ("harassment", "C017"), ("threat", "C026"),
                      ("confidential_medical", "C030")]


def _pattern(word: str) -> re.Pattern:
    return re.compile((r"\b" if word.isascii() else "") + re.escape(word), re.IGNORECASE)


_PATTERNS = {c: [_pattern(w) for w in words] for c, words in CONCEPTS.items()}


_TANK = re.compile(r"\b(?:water|storage|overhead) ?tank|\btank(?:s|er)?\b.{0,20}\bwater\b|\btanki\b|\btaki\b|टाकी|टंकी|जलकुंभ", re.IGNORECASE)
_OVERFLOW = re.compile(r"overflow|spill|leak|wast|running over|vaha|beh|ओसंड|वाहत|वाहून|उफन|बह|गळ|रिस|वाया", re.IGNORECASE)
_BIN_OR_SEWAGE = re.compile(r"dust ?bin|\bbins?\b|garbage|septic|sewage|kachra|kundi|कुंडी|कूड़ेदान|कचरा|डस्टबिन|मैला|सांडपाणी", re.IGNORECASE)


def tank_overflows(text: str) -> bool:
    return bool(_TANK.search(text) and _OVERFLOW.search(text) and not _BIN_OR_SEWAGE.search(text))


def concepts_in(text: str) -> list[str]:
    padded = f" {text} "
    found = [c for c, pats in _PATTERNS.items() if any(p.search(padded) for p in pats)]
    if tank_overflows(text):  # "overflow" and "wasted" would otherwise mean a drain and garbage
        found = list(dict.fromkeys([c for c in found if c not in ("blocked", "garbage")] + ["water", "leak"]))
    return found


def classify_offline(text: str) -> tuple[str | None, float, list[tuple[str, float]]]:
    """(category or None, score 0-1, other plausible categories). None = no known problem recognised."""
    groups = sensitive_matches(text)
    for group, cid in SENSITIVE_CATEGORY:
        if group in groups:
            return cid, 0.92, []
    found = set(concepts_in(without_landmark(text)))
    if not any(found.issuperset(need) for _, _, need in RULES):
        found = set(concepts_in(text))  # the "landmark" is the subject: "near the drain it smells"
    best: dict[str, float] = {}
    for cid, score, need in RULES:
        if found.issuperset(need):
            best[cid] = max(best.get(cid, 0.0), score)
    if not best:
        return None, 0.0, []
    ranked = sorted(best.items(), key=lambda kv: -kv[1])
    (cid, top), rest = ranked[0], ranked[1:]
    margin = top - (rest[0][1] if rest else 0.0)
    conf = 0.92 if top >= 3.0 and margin >= 0.6 else 0.7 if top >= 3.0 else 0.55
    return cid, conf, [(c, round(min(0.5, s / 10), 2)) for c, s in rest[:3]]


# ---------- language, urgency, place ----------
_MR = ("आहे", "नाही", "आमच्या", "झाल", "करा", "तक्रार", "येथे", "मध्ये", "पासून", "जवळ", "होत")
_HI = ("है", "नहीं", "हमारे", "में", "यहाँ", "यहां", "रहा", "गया", "से ", "पास")
_ROMAN = re.compile(r"\b(hai|nahi|nahin|mein|hamare|kripya|paani|bahut|raha|gaya|aahe|kuch|yahan|zala)\b", re.IGNORECASE)
_HIGH = re.compile(r"danger|accident|injur|fell|urgent|emergency|immediately|child|hospital|flood|"
                   r"अपघात|धोक|जखमी|तातडी|पडल|पुराचे|लहान मुल|दुर्घटना|खतर|घायल|तुरंत|गिर|बाढ़|बच्च", re.IGNORECASE)
_LOW = re.compile(r"minor|small issue|when possible|park bench|किरकोळ|मामूली", re.IGNORECASE)
_AREA = re.compile(r"whole (area|village|locality)|entire|residents|संपूर्ण|पूर्ण (गाव|वस्ती)|पूरा (गांव|गाँव|मोहल्ला|इलाका)|सगळ", re.IGNORECASE)
_LOCALITIES = ["Vazirabad", "Itwara", "CIDCO", "Shivaji Nagar", "Taroda", "Kinwat Town", "Loha Town", "Islapur", "Mukhed Town"]


def detect_language(text: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        mr, hi = sum(m in text for m in _MR), sum(m in text for m in _HI)
        return "mr" if mr >= hi else "hi"
    return "mixed" if _ROMAN.search(text) else "en"


def _locality(text: str) -> str | None:
    low = text.lower()
    for alias, loc in LOCALITY_ALIASES.items():
        if alias in low or alias in text:
            return loc
    return next((loc for loc in _LOCALITIES if loc.lower() in low), None)


def english_keywords(text: str, language: str) -> str:
    """English for the officer: the text itself when it is English, else the recognised concepts (clearly labelled)."""
    if language == "en":
        return text.strip()[:500]
    found = concepts_in(text)
    if not found:
        return text.strip()[:500]
    names = {"mr": "Marathi", "hi": "Hindi", "mixed": "mixed language"}[language]
    return f"{', '.join(LABEL.get(c, c.replace('_', ' ')) for c in found).capitalize()} (automatic keywords; original in {names})"




def _stems(text: str) -> set[str]:
    return {re.sub(r"(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z]{3,}", text.lower())}


KNOWN_CATEGORIES = {f"C{n:03d}" for n in range(1, 31)}  # the original master; the rules above were written for these


def _from_names(system: str, text: str, static: str | None) -> str | None:
    """Categories a policy update added after this code was written (no rules here know them): recognised when the complaint
    contains every word of the category's own name. Never overrides a safety match."""
    if sensitive_matches(text):
        return None
    have, best = _stems(text), None
    for cid, name in re.findall(r"^(C\d+) \| [^|\n]*\| ([^\n]+)$", system, re.M):
        words = _stems(name)
        if cid not in KNOWN_CATEGORIES and len(words) >= 2 and words <= have and (best is None or len(words) > best[1]):
            best = (cid, len(words))
    return best[0] if best else None


# ---------- "Ask the district" ----------
ASK_HELP = ("Offline mode understands questions about counts, SLA breaches and resolution time, by department, taluka, "
            "category, month, status or priority. Try: 'Which department breaches the SLA most?', 'How many complaints in Loha "
            "last 30 days?', 'Average days to resolve drainage complaints by taluka'.")
_DIMS = [("department", r"department|office", "department_name"), ("taluka", r"taluka|tehsil|block|where", "taluka"),
         ("category", r"categor|type of|kind of|problem|issue", "subcategory"), ("month", r"month|trend|over time|season", None),
         ("status", r"status|stage", "status"), ("priority", r"priorit|urgenc", None), ("feedback", r"feedback|satisf", "citizen_feedback")]


def plan_question(q: str) -> dict:
    low = q.lower()
    breach = bool(re.search(r"breach|sla|late\b|deadline|delay|overdue|miss", low))
    duration = bool(re.search(r"how long|average|avg|days to|time to|slow|fast", low))
    count = bool(re.search(r"how many|count|number of|total|most|least|top|list|complaints|cases|show", low))
    dims = [(name, col) for name, pat, col in _DIMS if re.search(rf"(by|per|which|what|each|every)\s+(\w+\s+)?({pat})|({pat})\s*(wise|-wise)", low)]
    if not dims:
        dims = [(name, col) for name, pat, col in _DIMS if name in ("month", "feedback", "status") and re.search(pat, low)]
    if not (breach or duration or count) or (not dims and not re.search(r"how many|count|number of|total|average|avg|rate|how long|percent", low)):
        raise OfflineUnsupported(ASK_HELP)
    dim = dims[0] if dims else None
    live_words = re.search(r"\b(now|current|currently|today|this week|this month|open|live|pending)\b|last \d+ days?", low)
    history = bool(re.search(r"histor|past|months?|year|20\d\d|resolv|feedback|satisf", low)) or ((breach or duration) and not live_words)
    if re.search(r"\b(now|today|this week|this month|open|live)\b|last \d+ days?", low) and not re.search(r"histor|past case|resolv", low):
        history = False
    view, date_col = ("v_history", "submission_date") if history else ("v_grievances", "created_at")
    where, said = [], []
    taluka = next((t for t in TALUKA_COORDS if re.search(rf"\b{t.lower()}\b", low)), None) or find_taluka_in_text(q)
    if taluka:
        where.append(f"taluka = '{taluka}'")
        said.append(f"in {taluka}")
    cid, conf, _ = classify_offline(re.sub(r"\b(water|road)\b(?= supply department)", "", q))
    if cid and conf >= 0.7 and not (dim and dim[0] == "category"):
        where.append(f"category_id = '{cid}'")
        said.append(f"category {cid}")
    if re.search(r"\bopen\b|pending|unresolved", low):
        where.append("status NOT IN ('RESOLVED', 'CLOSED', 'Resolved', 'Closed')")
        said.append("still open")
    if re.search(r"sensitive", low):
        where.append("sensitive = 1")
        said.append("sensitive")
    m = re.search(r"last (\d+) (day|week|month|year)", low)
    span = (int(m.group(1)), m.group(2)) if m else (1, "day") if "today" in low else (7, "day") if "this week" in low else \
        (1, "month") if "this month" in low or "last month" in low else (1, "year") if "last year" in low else None
    if span:
        n, unit = (span[0] * 7, "day") if span[1] == "week" else span
        base = "'2026-11-09'" if history else "'now'"
        where.append(f"{date_col} >= {'date' if history else 'datetime'}({base}, '-{min(n, 999)} {unit}s')")
        said.append(f"last {span[0]} {span[1]}{'s' if span[0] > 1 else ''}")
    y = re.search(r"\b(20\d\d)\b", low)
    if y and not span:
        where.append(f"strftime('%Y', {date_col}) = '{y.group(1)}'")
        said.append(f"in {y.group(1)}")
    if breach:
        value, name, what = "ROUND(AVG(breached_sla), 3)", "breach_rate", "Share of cases that missed the SLA"
        where.append("breached_sla IS NOT NULL")
    elif duration:
        if not history:
            raise OfflineUnsupported("Offline mode can compute resolution time from past cases only. " + ASK_HELP)
        value, name, what = "ROUND(AVG(days_taken), 1)", "avg_days", "Average days to resolve"
        where.append("days_taken IS NOT NULL")
    else:
        value, name, what = "COUNT(*)", "complaints", "Number of complaints"
    extra = ", COUNT(*) AS cases" if name != "complaints" else ""
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    source = "past cases (synthetic history)" if history else "live complaints"
    text = f"{what}{' ' + ', '.join(said) if said else ''}" + (f", by {dim[0]}" if dim else "") + f". Source: {source}. Built by offline rules."
    if not dim:
        return {"sql": f"SELECT {value} AS {name}{extra} FROM {view}{clause}", "chart": "number", "x": None, "y": name, "explanation": text}
    col = dim[1] or (f"strftime('%Y-%m', {date_col})" if dim[0] == "month" else "priority" if history else "urgency")
    order = "1" if dim[0] == "month" else f"{name} {'ASC' if re.search(r'least|lowest|fewest|fastest|best', low) else 'DESC'}"
    clause += (" AND " if where else " WHERE ") + f"{col} IS NOT NULL"
    return {"sql": f"SELECT {col} AS {dim[0]}, {value} AS {name}{extra} FROM {view}{clause} GROUP BY 1 ORDER BY {order} LIMIT 50",
            "chart": "line" if dim[0] == "month" else "bar", "x": dim[0], "y": name, "explanation": text}


# ---------- copilot reply templates ----------
_REPLY = {
    "sensitive": {
        "en": "We have received your complaint {id}. A trained officer is handling it confidentially. If you are in danger, call 112. Child helpline: 1098. Women helpline: 181.",
        "hi": "आपकी शिकायत {id} हमें मिल गई है। एक प्रशिक्षित अधिकारी इसे गोपनीय रूप से देख रहे हैं। खतरा हो तो तुरंत 112 पर कॉल करें। चाइल्ड हेल्पलाइन: 1098। महिला हेल्पलाइन: 181।",
        "mr": "तुमची तक्रार {id} आम्हाला मिळाली आहे. प्रशिक्षित अधिकारी ती गोपनीयपणे हाताळत आहेत. धोका असल्यास लगेच 112 वर कॉल करा. चाइल्ड हेल्पलाइन: 1098. महिला हेल्पलाइन: 181."},
    "resolved": {
        "en": "Your complaint {id} has been marked resolved. Please check and confirm in the app. If the problem remains, press Dispute and we will reopen it.",
        "hi": "आपकी शिकायत {id} का समाधान दर्ज किया गया है। कृपया जाँचकर ऐप में पुष्टि करें। समस्या बनी हो तो 'आपत्ति' दबाएँ, हम इसे फिर से खोलेंगे।",
        "mr": "तुमची तक्रार {id} सोडवली असे नोंदवले आहे. कृपया तपासून ॲपमध्ये पुष्टी करा. समस्या कायम असल्यास 'आक्षेप' दाबा, आम्ही ती पुन्हा उघडू."},
    "assigned": {
        "en": "Your complaint {id} is with the responsible department. The expected date is {due}. You can follow every step in the app.",
        "hi": "आपकी शिकायत {id} संबंधित विभाग के पास है। अपेक्षित तारीख {due} है। हर कदम आप ऐप में देख सकते हैं।",
        "mr": "तुमची तक्रार {id} संबंधित विभागाकडे आहे. अपेक्षित तारीख {due} आहे. प्रत्येक टप्पा तुम्ही ॲपमध्ये पाहू शकता."},
    "review": {
        "en": "We have received your complaint {id} and an officer is reviewing it. The expected date is {due}. We will inform you of the next step.",
        "hi": "आपकी शिकायत {id} मिल गई है और एक अधिकारी इसकी जाँच कर रहे हैं। अपेक्षित तारीख {due} है। अगला कदम हम आपको बताएँगे।",
        "mr": "तुमची तक्रार {id} मिळाली असून अधिकारी तिची तपासणी करत आहेत. अपेक्षित तारीख {due} आहे. पुढील टप्पा आम्ही तुम्हाला कळवू."},
}


def _reply(system: str, prompt: str) -> dict:
    lang = "mr" if "in Marathi" in prompt[:80] else "hi" if "in Hindi" in prompt[:80] else "en"
    fact = lambda k: (re.search(rf"^{k}: (.+)$", prompt, re.M) or [None, "-"])[1]  # noqa: E731
    status = fact("Current status")
    kind = ("sensitive" if "SENSITIVE case" in system else "resolved" if status.startswith(("Resolved", "Closed"))
            else "assigned" if status.startswith(("Assigned", "Work")) else "review")
    values = {"id": fact("Complaint number"), "due": fact("Due date")}
    gloss = _REPLY[kind]["en"].format(**values)
    if "<officer_note>" in prompt:
        gloss += " [Offline template: your note was not used; please edit the text.]"
    return {"reply": _REPLY[kind][lang].format(**values), "english_gloss": gloss}


_DISPUTE = [("recurred", r"again|back|recur|returned|पुन्हा|परत|फिर से|दोबारा"), ("partially_fixed", r"partial|half|some of|अर्धवट|आधा|अधूरा|थोड"),
            ("poor_quality", r"poor|bad quality|broke again|निकृष्ट|घटिया"), ("no_response", r"no one came|nobody|no response|कोणी आल|कोई नहीं"),
            ("wrong_department", r"wrong department|चुकीच्या विभाग|गलत विभाग"), ("not_fixed", r"")]


def _from_corrections(system: str, text: str) -> tuple[str, float] | None:
    """Learning loop: the classifier prompt lists officer corrections as '- "text" -> C007'. A very similar earlier
    correction wins over the rules (never for sensitive complaints)."""
    examples = re.findall(r'^- "(.*)" -> (C\d{3})$', system, re.M)
    if not examples:
        return None
    vecs = OfflineEmbedder().embed([text] + [t for t, _ in examples])
    sims = vecs[1:] @ vecs[0]
    i = int(sims.argmax())
    return (examples[i][1], float(sims[i])) if sims[i] >= 0.8 else None


class OfflineRulesLLM:
    """Same interface as the Gemini client, deterministic rules inside."""

    model_name = MODEL_NAME

    def generate(self, *, system: str, prompt: str, schema: type[BaseModel], task: str,
                 media: tuple[bytes, str] | None = None) -> LLMResult:
        from app.services.llm import record_usage

        start = time.perf_counter()
        name = schema.__name__
        if media is not None or name == "Transcript":
            raise OfflineUnsupported("Voice needs the Gemini speech service, which is not configured. Please type your complaint.")
        tagged = re.findall(r"<(?:complaint|citizen_answer|dispute|question)>(.*?)</(?:complaint|citizen_answer|dispute|question)>", prompt, re.S)
        body = " ".join(t.strip() for t in tagged) or prompt
        if name == "IntakeDraft":
            data = self._intake(schema, body)  # run_intake adds the locality and the location question in code
        elif name == "Classification":
            original = (re.search(r"Original: (.*?)\nIntake guess:", prompt, re.S) or [None, ""])[1]
            english = (re.search(r"English: (.*?)\nOriginal:", prompt, re.S) or [None, body])[1]
            cid, score, alts = classify_offline(f"{original} {english}")
            if named := _from_names(system, f"{original} {english}", cid):
                record_usage(self.model_name, 0, 0)
                return LLMResult(schema(category_id=named, score=0.75, alternates=[{"category_id": cid, "score": 0.2}] if cid else [],
                                        rationale="The complaint uses the words of this category's name in the active policy"),
                                 self.model_name, int((time.perf_counter() - start) * 1000))
            learnt = _from_corrections(system, f"{original} {english}") if not sensitive_matches(f"{original} {english}") else None
            if learnt and learnt[0] != cid:
                record_usage(self.model_name, 0, 0)
                return LLMResult(schema(category_id=learnt[0], score=0.8, alternates=[{"category_id": cid, "score": 0.2}] if cid else [],
                                        rationale=f"An officer corrected a very similar case to {learnt[0]}"),
                                 self.model_name, int((time.perf_counter() - start) * 1000))
            data = schema(category_id=cid or "UNKNOWN", score=score, alternates=[{"category_id": c, "score": s} for c, s in alts],
                          rationale=f"Matched concepts: {', '.join(concepts_in(original + ' ' + english)) or 'none'}")
        elif name == "ReplyDraft":
            data = schema(**_reply(system, prompt))
        elif name == "AskPlan":
            data = schema(**plan_question(body))
        elif name == "DisputeAnalysis":
            kind = next(k for k, pat in _DISPUTE if re.search(pat, body, re.IGNORECASE))
            data = schema(dispute_type=kind, summary_en=f"Citizen disputes the fix ({kind.replace('_', ' ')}): {body.strip()[:160]}",
                          urgency="high" if _HIGH.search(body) else "medium", safety_concern=bool(sensitive_matches(body)))
        else:  # e.g. WorkOrderDraft: callers have a fixed template for this case
            raise OfflineUnsupported(f"{task} is not available in offline mode")
        record_usage(self.model_name, 0, 0)
        return LLMResult(data, self.model_name, int((time.perf_counter() - start) * 1000))

    @staticmethod
    def _intake(schema: type[BaseModel], body: str) -> BaseModel:
        lang = detect_language(body)
        taluka = find_taluka_in_text(body)
        cid, _, _ = classify_offline(body)
        sens = bool(sensitive_matches(body))
        vague = cid is None and not sens
        groups = [g for g, pat in (("children", r"child|school|बच्च|मुलां|शाळ|स्कूल"), ("women", r"wom[ae]n|girl|महिला|मुलगी|लड़की"),
                                   ("elderly", r"elderly|senior|वृद्ध|बुजुर्ग|आजी"), ("health", r"hospital|patient|रुग्ण|मरीज|अस्पताल"))
                  if re.search(pat, body, re.IGNORECASE)]
        return schema(
            language=lang, description_original=body.strip()[:500], description_en=english_keywords(body, lang),
            category_guess=cid or "not recognised", taluka=taluka, locality=_locality(body),
            urgency="high" if sens or _HIGH.search(body) else "low" if _LOW.search(body) else "medium",
            affected="locality" if _AREA.search(body) else "street" if re.search(r"street|lane|गल्ली|गली", body, re.I) else "individual",
            vulnerable_groups=groups, sensitive_hint=sens, asks_to_bypass_rules=bool(injection_matches(body)),
            missing_fields=([] if taluka else ["location"]) + (["problem_details"] if vague else []),
            follow_up_question=None,  # run_intake asks the fixed question in the citizen's language
            extraction_confidence=0.4 if vague else 0.7, sentiment="distressed" if sens else "concerned")


# ---------- embedder ----------
_STOP = set("the a an is are has have not been for in on of and to near from at days day this that with please since there it was our be "
            "my we i us town automatic keywords original marathi hindi mixed language regularly last few which its".split())
_PLACES = {t.lower() for t in TALUKA_COORDS}


class OfflineEmbedder:
    """Hashed concepts (weight 2) + remaining content words (weight 1; Devanagari words 0.4). Concepts are shared by
    the three languages, so the same problem in Marathi and English gets a similar vector."""

    name = "offline-concepts-1024"
    dim = 1024
    # cosine range for the duplicate score, measured on this embedder (Gemini uses the settings values)
    dup_floor, dup_ceiling = 0.35, 0.72
    # Concept vectors say "same kind of problem", not "same spot": auto-link only when both name the same locality.
    needs_same_place = True

    def _add(self, row: np.ndarray, token: str, weight: float) -> None:
        row[int(hashlib.md5(token.encode()).hexdigest(), 16) % self.dim] += weight

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for c in concepts_in(t):
                self._add(out[i], f"concept:{c}", 2.0)
            for w in set(re.findall(r"[^\W\d_]+", t.lower())):
                if w not in _STOP and w not in _PLACES and len(w) > 2:
                    self._add(out[i], w[:6], 0.8 if w.isascii() else 0.3)
        n = np.linalg.norm(out, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return out / n
