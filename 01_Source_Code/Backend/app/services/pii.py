"""Mask personal data before text reaches the LLM, the trace or the database, and again before it leaves the server
(services/clean_json.py), so older rows and officers' notes are covered too.

Catches (English, Hindi, Marathi, mixed; ASCII and Devanagari digits): phone numbers, emails, Aadhaar, PAN, voter ID,
driving licence, passport, ration card, bank account, IFSC, UPI ID, date of birth, house / flat numbers and "my address
is ...", names after a cue ("my name is", "contact", "Smt.", "मेरा नाम", "माझे नाव", "श्री", "नावाचा") and "First Surname"
for common regional surnames. Village, area and road names stay: without them nobody can do the work.
The name of a residential building is masked when the sentence says that somebody lives there or gives a flat number. In a
private complaint it is masked everywhere (mask_buildings, called by services/privacy.py), because there it can name a person.
It is rule based: an unusual name without any cue can still get through, so officers are asked not to copy names into notes.
"""
import hashlib
import re
import secrets
from functools import lru_cache

from app.config import settings

AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
PHONE = re.compile(r"(?<!\d)(?:\+?(?:91|९१)[\s-]?|0|०)?[6-9६-९]\d(?:[\s-]?\d){8}(?!\d)")  # \d also matches Devanagari digits
_ACCOUNT = re.compile(r"\b(?:account|a/c|acct|khat[ae]|khaate?)\b[^\d\n]{0,25}(\d{9,18})(?!\d)|(?:खाते|खाता|खात्या)[^\d\n]{0,25}(\d{9,18})(?!\d)", re.IGNORECASE)
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.IGNORECASE)
_UPI = re.compile(r"[\w.-]{2,}@(?:ybl|ibl|axl|apl|upi|paytm|ok(?:axis|sbi|hdfcbank|icici)|[a-z]{2,8}bank|sbi|icici)\b(?!\.)", re.IGNORECASE)
_IDS = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b|\b[A-Z]{3}\d{7}\b|\b[A-Z]{2}[- ]?\d{2}[- ]?(?:19|20)\d{2}[- ]?\d{7}\b", re.IGNORECASE)  # PAN, voter ID, driving licence
_ID_CUE = re.compile(r"(?:\b(?:passport|ration card|voter id|licen[cs]e|pan card|aadha+r)\b|पासपोर्ट|राशन कार्ड|रेशन कार्ड|शिधापत्रिका|आधार)[^\d\n]{0,20}?([A-Z]{0,3}\d{6,15})(?!\d)", re.IGNORECASE)
_BORN = re.compile(r"(?:\b(?:date of birth|dob|born on)\b|जन्मतारीख|जन्म तारीख|जन्मतिथि|जन्म तिथि)[^\d\n]{0,10}(\d{1,2}[\s./-](?:\d{1,2}|[A-Za-z]{3,9})[\s./-]\d{2,4})", re.IGNORECASE)
_HOUSE = re.compile(r"\b(?:house|flat|door|plot|room|apartment|quarter|ghar|makan)\s*(?:no\b\.?|number|num\b|nambar|#)\s*[:\-]?\s*(?:[A-Za-z]{1,3}[-/]?)?\d[\w/-]*|\bh\.\s?no\.?\s*[:\-]?\s*\d[\w/-]*|"
                    r"\b(?:house|flat|plot)\s+[A-Za-z]?-?\d+[A-Za-z]?(?=\s*,)|"
                    r"(?:घर|मकान|फ्लॅट|फ्लैट|प्लॉट|खोली|दार)\s*(?:क्रमांक|क्र\.?|नंबर|नं\.?|संख्या)\s*[:\-]?\s*\d[\d/\-\w]*", re.IGNORECASE)
_ADDRESS = re.compile(r"(?:\b(?:my |our |home |house |his |her )?address\b|\b(?:mera|maza|majha|unka) pata\b|(?:माझा|आमचा|घरचा|त्याचा|तिचा) पत्ता|(?:मेरा|हमारा|घर का|उसका) पता)"
                      r"\s*(?:is|hai|aahe|है|आहे)?\s*[:\-]?\s*([^.\n।]{0,60}?\d[^,.\n।]{0,30})", re.IGNORECASE)
# Residential buildings: one to three name words in front of a building word ("Sai Krupa Apartment", "साई कृपा अपार्टमेंट").
_NO_NAME = (r"(?:the|a|an|my|our|your|his|her|their|this|that|these|those|in|at|on|of|to|by|near|behind|opposite|opp|beside|from|outside|inside|front|around|and|or|is|are|was|has|for|with|"
            r"old|new|big|small|same|whole|entire|every|each|all|some|many|other|next|nearby|housing|residential|co-?operative|credit|milk|water|mobile|cell|phone|electric|electricity|power|transmission|clock|watch|government|govt|school|college|hospital|live|lives|living|flat|house|room|wing|no|number|"
            r"ke|ka|ki|me|mein|madhye|paas|pass|javal|jawal|samor|mazya|majhya|amchya|hamare|mere)")
_BUILDING = re.compile(rf"(?:\b(?!{_NO_NAME}\b)[A-Za-z][\w'.&-]*\s+){{1,3}}(?:app?artments?|apts?\b\.?|society|residency|residence|heights|enclave|towers?|niwas|nivas|villas?|sadan|chs)\b(?:\s+(?:[A-Za-z]\s+)?wing(?:\s+[A-Za-z]\b)?)?|"
                       r"(?:(?<![\u0900-\u097f])(?!(?:या|त्या|इस|उस|हा|ही|हे|आमच्या|माझ्या|आपल्या|आमची|माझी|हमारे|हमारी|मेरे|मेरी|जवळ|जवळच्या|समोर|मागे|पास|के|की|का|में|मध्ये|आणि|और|मी|आम्ही|मैं|हम|गृहनिर्माण|सहकारी|जुन्या|नवीन|पुरानी|नई|शासकीय|सरकारी|मोबाईल|मोबाइल|पाण्याचा|पानी|दूध)\s)[\u0900-\u097f]+\s+){1,3}"
                       r"(?:अपार्टमेंट|अपार्टमेन्ट|सोसायटी|सोसाइटी|रेसिडेन्सी|रेसिडेंसी|हाईट्स|हाइट्स|निवास|सदन|टॉवर|टावर|एन्क्लेव|एनक्लेव)[\u0900-\u097f]*", re.IGNORECASE)
_LIVES = re.compile(r"\[ADDRESS\]|\b(?:flat|house|room|apartment)\s+[A-Za-z]{0,2}-?\d|\b(?:i|we|she|he|who|they|family)\s+(?:am\s+|are\s+|is\s+)?(?:live|lives|living|stay|stays|staying|reside|resides|residing)\b|\b(?:resident|residents|tenant|owner)\s+(?:of|in|at)\b|"
                    r"\bmy\s+(?:home|house|flat|building|society|apartment)\b|\bra?ha?t(?:o|e|a|i|aat|at)\b|राहत|राहणा|राहाय|रहत[ाीे]|रहने वाल|रहिवासी|निवासी|(?:माझ[ेाी]|मेर[ाी]|आमच[ेाी]) (?:घर|फ्लॅट|फ्लैट)", re.IGNORECASE)
_FLAT = re.compile(r"\b(?:flat|house|room|apartment)\s+[A-Za-z]{0,2}-?\d+[A-Za-z]?\b", re.IGNORECASE)
_SENTENCE = re.compile(r"[^.!?।\n]+(?:\.(?=\S)[^.!?।\n]+)*[.!?।\n]*")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
NAME_EN = re.compile(r"\b(?:[Mm]y name is|I am|I'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})")
# Devanagari: mask the one or two words after the phrase, stopping at है / आहे.
NAME_DEV = re.compile(r"(मेरा नाम|मेरा नाम है|माझे नाव|माझं नाव)\s+((?!है|आहे|\[)\S+(?:\s+(?!है|आहे|\[)\S+)?)")
_DEV = r"[\u0900-\u097f]"
_TITLE_DEV = re.compile(rf"(?<!{_DEV})(?:श्रीमती|श्री|सौ\.|डॉ\.?)\s+({_DEV}{{2,}}(?:\s+{_DEV}{{2,}})?)")
_CALLED = re.compile(r"\b(?:named|called)\s+([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)")
_CALLED_DEV = re.compile(rf"(?<!{_DEV})(?!(?:या|त्या|इस|उस|एका|अशा|कोणत्या|किस|मेरे|माझ्या)\s)({_DEV}{{2,}})\s+(?=नावाच[ाीे]|नावाच्या|नाम क[ाीे]|नामक)")
# a title in front of a place, road or temple name is not a person: "Dr. Ambedkar Chowk", "श्री राम मंदिर"
_PLACE_WORD = re.compile(r"\b(?:nagar|chowk|road|galli|colony|wadi|market|school|hospital|clinic|temple|mandir|vasti|path|marg|statue|putala|bridge|hall|college|garden)\b|"
                         r"नगर|चौक|रोड|रस्ता|गल्ली|गली|कॉलनी|वाडी|वस्ती|मार्ग|मंदिर|पुतळ|पुल|शाळा|विद्यालय|स्कूल|रुग्णालय|दवाखान|अस्पताल|हॉस्पिटल|महाविद्यालय|उद्यान|संस्थान|गुरुद्वार", re.IGNORECASE)


# Names after a cue, any letter case: "my name is ramesh patil", "contact Suresh Deshmukh", "Smt. Asha More", "mera naam Ravi hai"
_CUE = re.compile(r"\b(?:my name is|name\s*[:\-]|contact(?: person)?|shri\.?|smt\.?|mr\.?|mrs\.?|ms\.?|dr\.?|mera na+m|maz[ea] na+v|"
                  r"my (?:husband|wife|son|daughter|father|mother|brother|sister|neighbou?r))\s+(?:is\s+)?"
                  r"((?!(?:is|was|has|had|and|at|in|on|of|for|the|a|an|to|me|us|our|my|no|number|person|office|department|who|with|from|not|"
                  r"near|does|did|goes|works?|can|will|should|please|are|hai|aahe|ahe|he|she|officer|collector)\b)[a-z]{3,}"
                  r"(?:\s+(?!(?:is|was|has|and|at|in|on|of|for|the|to|from|who|with|near|please|call|number|hai|aahe|ahe|he|she|does|did|my|said|"
                  r"lives?|works?|will|can)\b)[a-z]{3,}){0,2})", re.IGNORECASE)
_KIN = re.compile(r"\bmy (?:husband|wife|son|daughter|father|mother|brother|sister|neighbou?r)\b", re.IGNORECASE)
# "<First> <Surname>" with a common regional surname. Not when it names a place ("Patil Nagar", "Jadhav Chowk").
_SURNAMES = ("Patil Deshmukh Jadhav Pawar Shinde Kulkarni Joshi Kale Gaikwad Chavan Kadam Deshpande Bhosale Mane Salunkhe Waghmare Kamble "
             "Kharat Suryawanshi Sonkamble Biradar Rathod Chauhan Sharma Verma Singh Yadav Gupta Khan Shaikh Sheikh Syed Ansari Pathan "
             "Reddy Rao Lokhande Ingle Thorat Nikam Wagh Gore Hatkar Dhage "
             "More Mishra Tiwari Pandey Thakur Mohite Bhalerao Kendre Mundhe Munde Rajput Dubey Tripathi Agrawal Jain Naik Sawant Dhumal Jondhale Hambarde Kolhe").split()
_NOT_PLACE = r"(?!\s+(?:nagar|chowk|road|galli|colony|wadi|market|school|hospital|temple|vasti|path|marg|statue|bridge|hall|college))"
_FULL = re.compile(r"\b(?!Near\b|The\b|In\b|At\b|From\b|Dr\b)[A-Z][a-z]{2,}\s+(?:[A-Z][a-z]+\s+)?(?:" + "|".join(_SURNAMES) + r")\b" + _NOT_PLACE, re.IGNORECASE)
_FULL_DEV = re.compile(r"(?<![\u0900-\u097f])[\u0900-\u097f]{2,}\s+(?:पाटील|पाटिल|देशमुख|जाधव|पवार|शिंदे|कुलकर्णी|जोशी|गायकवाड|चव्हाण|कदम|देशपांडे|भोसले|"
                       r"वाघमारे|कांबळे|कांबले|राठोड|राठौड़|चौहान|मिश्रा|तिवारी|पांडे|ठाकूर|ठाकुर|मोहिते|भालेराव|केंद्रे|मुंढे|मुंडे|सावंत|कोल्हे|शर्मा|वर्मा|सिंह|यादव|गुप्ता|खान|शेख|लोखंडे|इंगळे)(?![\u0900-\u097f])"
                       r"(?!\s+(?:नगर|चौक|रोड|गल्ली|गली|कॉलनी|वाडी|वस्ती|मार्ग))")


def mask_buildings(text: str | None) -> str | None:
    """Every named residential building, for the officers' view of a private complaint. Shops, schools and roads stay."""
    return _BUILDING.sub("[BUILDING]", text) if text else text


def _own_home(text: str, found: list[str]) -> str:
    """The building of somebody's home. "Garbage near Sai Krupa Apartment" alone is a place of work and stays."""
    def one(m: re.Match) -> str:
        s = m.group(0)
        if not _LIVES.search(s) or not _BUILDING.search(s):
            return s
        found.append("ADDRESS")
        return re.sub(r"\[ADDRESS\](?:[\s,]+\[ADDRESS\])+", "[ADDRESS]", _BUILDING.sub("[ADDRESS]", _FLAT.sub("[ADDRESS]", s)))
    return _SENTENCE.sub(one, text)


def mask_pii(text: str) -> tuple[str, list[str]]:
    masked, found = _mask(text)
    return masked, list(found)


@lru_cache(4096)
def _mask(text: str) -> tuple[str, tuple[str, ...]]:
    found: list[str] = []

    def sub(pattern: re.Pattern, label: str, s: str, group: int = 0) -> str:
        def repl(m: re.Match) -> str:
            found.append(label)
            if group == 0:
                return f"[{label}]"
            return m.group(0).replace(m.group(group), f"[{label}]")
        return pattern.sub(repl, s)

    def inner(pattern: re.Pattern, label: str, s: str) -> str:
        """Replace only the captured part, keep the words in front of it."""
        def repl(m: re.Match) -> str:
            found.append(label)
            return m.group(0).replace(m.group(m.lastindex), f"[{label}]")
        return pattern.sub(repl, s)

    text = sub(EMAIL, "EMAIL", text)
    text = sub(_UPI, "UPI_ID", text)
    if any(ch.isdigit() for ch in text):
        text = inner(_BORN, "DATE_OF_BIRTH", text)
        text = inner(_ACCOUNT, "BANK_ACCOUNT", text)
        text = inner(_ID_CUE, "ID_NUMBER", text)
        text = sub(_IFSC, "IFSC", text)
        text = sub(_IDS, "ID_NUMBER", text)
        text = inner(_ADDRESS, "ADDRESS", text)
        text = sub(_HOUSE, "ADDRESS", text)
    text = _own_home(text, found)
    text = sub(AADHAAR, "ID_NUMBER", text)
    text = sub(PHONE, "PHONE", text)
    text = sub(NAME_EN, "NAME", text, group=1)
    text = sub(NAME_DEV, "NAME", text, group=2)

    def cue(m: re.Match) -> str:
        name = m.group(1)
        # after a family word, only a capitalised word is a name ("my son fell" is not)
        if "[" in name or (_KIN.search(m.group(0)) and not name[0].isupper()):
            return m.group(0)
        if _is_place(m):
            return m.group(0)
        found.append("NAME")
        return m.group(0)[: m.start(1) - m.start(0)] + "[NAME]"

    def _is_place(m: re.Match) -> bool:
        after = re.match(r"\s+\S+", m.string[m.end(1):])  # the name itself, or the very next word
        return bool(_PLACE_WORD.search(m.group(1) + (after.group(0) if after else "")))

    def titled(m: re.Match) -> str:
        if _is_place(m):
            return m.group(0)
        found.append("NAME")
        return m.group(0).replace(m.group(1), "[NAME]", 1)

    def full(m: re.Match) -> str:
        if not m.group(0).split()[-1][0].isupper() and m.group(0).isascii():
            return m.group(0)  # lower-case "road rao": leave ordinary words alone
        found.append("NAME")
        first, _, rest = m.group(0).partition(" ")
        if first.islower() and first.isascii() and " " in rest.strip() and rest.strip()[0].isupper():
            return f"{first} [NAME]"  # "threatened Ramesh Patil": the verb is not part of the name
        return "[NAME]"

    text = _CUE.sub(cue, text)
    text = _FULL_DEV.sub(full, _FULL.sub(full, text))
    text = _CALLED.sub(titled, _TITLE_DEV.sub(titled, text))
    text = _CALLED_DEV.sub(titled, text)
    return text, tuple(found)


def citizen_ref(contact: str | None) -> str:
    """Stable masked reference shown to officers instead of a name, e.g. 'Citizen #A7F3C1'."""
    if contact:
        digest = hashlib.sha256((settings.citizen_ref_salt + contact.strip().lower()).encode()).hexdigest()
    else:
        digest = secrets.token_hex(3)
    return f"Citizen #{digest[:6].upper()}"
