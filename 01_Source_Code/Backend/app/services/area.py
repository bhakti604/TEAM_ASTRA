"""Is the problem inside Nanded district? One place that answers it for every way a complaint can arrive.

PRATISAAD registers complaints only for the 16 talukas of Nanded (services/geo.py). To refuse a complaint politely the system must
first recognise that "Amravati" is a real place somewhere else, and not an unknown village. This file knows the other districts of
Maharashtra, larger cities and the other states of India: names only, nobody there is contacted and nothing is routed there.

What a place name means depends on the sentence, so names are not simply searched:
- "I live in Amravati, but the road near Mahur bus stand is damaged": where somebody lives is not where the problem is;
- "Latur road", "Hingoli gate", "the Pune bus": a name inside another name is not a location;
- "Shivaji Nagar, Pune": a known local name together with another district is that district.
A name that is not in any list is never called "outside": the citizen is asked. The words for a place in lower case that are also ordinary
words ("thane" = at the police station, "jalna" = to burn) count only with a capital letter or together with "city" / "district"."""
import re
from dataclasses import dataclass
from functools import lru_cache

from app.services.geo import TALUKA_COORDS, _sound, find_locality_in_text, find_taluka_in_text, normalize_taluka

DISTRICT = "Nanded"
CODE = "OUTSIDE_JURISDICTION"
_I = re.IGNORECASE
DEV = "\u0900-\u097f"

# name | other Latin spellings | Devanagari stems (Marathi, Hindi, and the changed form before an ending: पुणे -> पुण्यात)
_DISTRICTS = """Ahilyanagar|ahmednagar,ahmadnagar,ahilya nagar|अहमदनगर,अहिल्यानगर
Akola||अकोला,अकोल्य
Amravati|amaravati,amrawati,amaravathi,amravti|अमरावती
Beed|bid,bhir|बीड
Bhandara||भंडारा,भंडाऱ्य
Buldhana|buldana|बुलढाणा,बुलडाणा,बुलढाण्य,बुलडाण्य
Chandrapur||चंद्रपूर,चंद्रपुर,चंद्रपुरा
Chhatrapati Sambhajinagar|sambhajinagar,aurangabad,sambhaji nagar|संभाजीनगर,औरंगाबाद
Dharashiv|osmanabad|धाराशिव,उस्मानाबाद
Dhule|dhulia|धुळे,धुळ्य,धुले
Gadchiroli||गडचिरोली
Gondia|gondiya|गोंदिया
Hingoli||हिंगोली
Jalgaon||जळगाव,जलगांव,जळगांव
Jalna||जालना,जालन्य
Kolhapur||कोल्हापूर,कोल्हापुर
Latur||लातूर,लातुर
Mumbai|bombay,navi mumbai,new mumbai|मुंबई,मुम्बई
Nagpur||नागपूर,नागपुर
Nandurbar||नंदुरबार
Nashik|nasik|नाशिक,नासिक
Palghar||पालघर
Parbhani||परभणी
Pune|poona|पुणे,पुण्य
Raigad||रायगड,रायगढ़
Ratnagiri||रत्नागिरी
Sangli||सांगली
Satara||सातारा,साताऱ्य
Sindhudurg||सिंधुदुर्ग
Solapur|sholapur|सोलापूर,सोलापुर
Thane|thana|ठाणे शहर,ठाणे जिल्ह,ठाणे जिल
Wardha||वर्धा,वर्ध्य
Washim||वाशिम,वाशीम
Yavatmal|yeotmal|यवतमाळ,यवतमाल"""
_CITIES = """Pimpri-Chinchwad|pimpri chinchwad,chinchwad|पिंपरी चिंचवड,चिंचवड
Kalyan-Dombivli|dombivli,dombivali,kalyan dombivli|डोंबिवली
Ichalkaranji||इचलकरंजी
Bhiwandi||भिवंडी
Vasai-Virar|vasai,virar|वसई,विरार
Udgir||उदगीर
Pusad||पुसद
Umarkhed||उमरखेड
Basmat|vasmat|वसमत
Shirdi||शिर्डी
Pandharpur||पंढरपूर
Baramati||बारामती
Hyderabad||हैदराबाद
Secunderabad||सिकंदराबाद
Nizamabad||निजामाबाद
Adilabad||आदिलाबाद
Nirmal town|nirmal district,nirmal telangana|निर्मल जिल
Warangal||वारंगल
Bidar||बिदर
Kalaburagi|gulbarga|गुलबर्गा,कलबुर्गी
Bengaluru|bangalore|बेंगळुरू,बंगळूर,बेंगलुरु,बैंगलोर
Mysuru|mysore|म्हैसूर,मैसूर
Belagavi|belgaum|बेळगाव
Chennai|madras|चेन्नई
Coimbatore||कोयंबटूर
Kolkata|calcutta|कोलकाता
New Delhi|delhi|दिल्ली
Noida||नोएडा
Gurugram|gurgaon|गुरुग्राम,गुडगांव
Ahmedabad|ahmadabad|अहमदाबाद
Surat||सूरत शहर,सुरत शहर
Vadodara|baroda|वडोदरा
Rajkot||राजकोट
Bhopal||भोपाळ,भोपाल
Indore||इंदूर,इंदौर
Jabalpur||जबलपूर,जबलपुर
Burhanpur||बुऱ्हाणपूर,बुरहानपुर
Raipur||रायपूर,रायपुर
Jaipur||जयपूर,जयपुर
Lucknow||लखनऊ,लखनौ
Kanpur||कानपूर,कानपुर
Varanasi|banaras|वाराणसी,बनारस
Patna||पाटणा,पटना
Visakhapatnam|vizag,vishakhapatnam|विशाखापट्टणम,विशाखापत्तनम
Vijayawada||विजयवाडा
Kochi|cochin|कोची
Chandigarh||चंदीगड,चंडीगढ़
Amritsar||अमृतसर"""
_STATES = """Andhra Pradesh|andhra|आंध्र
Assam||आसाम,असम
Bihar||बिहार
Chhattisgarh|chattisgarh|छत्तीसगड,छत्तीसगढ़
Goa||गोवा,गोव्य
Gujarat||गुजरात
Haryana||हरियाणा
Himachal Pradesh|himachal|हिमाचल
Jharkhand||झारखंड
Karnataka||कर्नाटक
Kerala||केरळ,केरल
Madhya Pradesh||मध्य प्रदेश,मध्यप्रदेश
Odisha|orissa|ओडिशा
Punjab||पंजाब
Rajasthan||राजस्थान
Tamil Nadu|tamilnadu|तामिळनाडू,तमिलनाडु
Telangana||तेलंगणा,तेलंगाना
Uttar Pradesh||उत्तर प्रदेश
Uttarakhand||उत्तराखंड
West Bengal||पश्चिम बंगाल"""
# Latin names that are also ordinary words when written small: "thane mein" (at the police station), "jalna", "bid", "vasai" ...
_WORDS = {"thane", "thana", "jalna", "bid", "beed", "surat", "satara", "andhra", "goa", "dhule", "akola"}
# Village names of Nanded that a bigger place elsewhere also has: without a taluka the citizen is asked which one is meant.
SHARED = {"Malegaon", "Shirur"}


@dataclass(frozen=True)
class Place:
    name: str
    kind: str  # district | city | state
    latin: re.Pattern
    dev: re.Pattern | None


@lru_cache(maxsize=1)
def places() -> tuple[Place, ...]:
    out = []
    for kind, block in (("district", _DISTRICTS), ("city", _CITIES), ("state", _STATES)):
        for line in block.splitlines():
            name, latin, dev = line.split("|")
            words = sorted({name.lower(), *[x for x in latin.split(",") if x]}, key=len, reverse=True)
            pats = [rf"(?-i:{'|'.join((w.title(), w.upper()))})|{w}(?=\s+(?:city|district|dist|zilla|jilha|jila|shahar|maharashtra))" if w in _WORDS else re.escape(w).replace(r"\ ", r"[\s-]+") for w in words]
            stems = [re.escape(s) for s in dev.split(",") if s]
            out.append(Place(name, kind, re.compile(rf"\b(?:{'|'.join(pats)})(?:'s|la|t|mdhe|madhe|madhil|chya|cha|chi)?\b", _I),
                             re.compile(rf"(?<![{DEV}])(?:{'|'.join(stems)})[{DEV}]{{0,7}}") if stems else None))
    return tuple(out)


# A name inside another name, or a direction: not where the problem is.
_AFTER = re.compile(rf"^[\s-]*(?:road|rd|highway|naka|gate|phata|bypass|bye-pass|line|express|passenger|train|bus(?!\s*stand)|railway|bound|side\s+road|university|bank|company|contractor|wale?|wala|"
                    rf"to\b|rasta|rastya\w*|rasty\w*|marg|chowk|galli|colony|nagar|रोड\S*|रस्त\S*|मार्ग\S*|महामार्ग\S*|नाक\S*|गेट\S*|फाट\S*|बायपास\S*|एक्सप्रेस|गाडी|गाड़ी|बस(?!\s*(?:स्ट|स्थ|अड्ड))\S*|रेल्वे|हाईवे|चौक\S*)(?![{DEV}\w])", _I)
_BEFORE = re.compile(r"\b(?:to|towards|bus (?:to|for|from)|train (?:to|for|from)|going to|way to)\s*$", _I)
_COMPLETE = r"[^.;!?।\n]{0,40}?"
# Where the person lives. The place inside is not the place of the problem.
_HOME = re.compile(
    rf"\b(?:i|we)\s*(?:'m|am|are|'re)?\s*(?:currently |presently |now )?(?:live|lives|living|stay|staying|reside|residing|settled|work|working|belong|a resident|resident|residents|from|basically from|originally from|born)\b(?:\s+(?:in|at|of|to|from))*{_COMPLETE}(?=[,.;!?।\n]|\b(?:but|and|however|though|my complaint|the (?:road|problem|garbage|water|drain))\b|$)|"
    rf"\bmy (?:home|house|address|native(?: place)?|hometown|home town|village) is (?:in|at)?{_COMPLETE}(?=[,.;!?।\n]|\b(?:but|and|however)\b|$)|"
    rf"\b(?:i|we)\s+(?:just |have )?(?:came|come|travell?ed|moved|returned)\s+(?:back )?from\b{_COMPLETE}(?=[,.;!?।\n]|\b(?:but|and|to|however)\b|$)|"
    rf"\bmy (?:\w+ )?(?:brother|sister|son|daughter|father|mother|uncle|aunt|friend|family|parents|relatives?|cousin|husband|wife)s?\s+(?:lives?|stays?|works?|studies|study|is|are)\s+(?:in|at|from)\b{_COMPLETE}(?=[,.;!?।\n]|\b(?:but|and|however)\b|$)|"
    rf"\b(?:mi|mee|amhi|main|mai|mein|hum)\s+(?:\w+\s+){{1,4}}?(?:rahto|rahte|rahato|rahate|rehta|rehti|rehte|rahta|rahti|rahto)\b(?:\s+(?:hoon|hun|hu|hai|hain|aahe|ahe))?|"
    rf"\b(?:main|mai|hum|mi)\s+(?:\w+\s+){{1,2}}?(?:se|cha|chi|ka|ki)\s+(?:hoon|hun|hu|aahe|ahe|rahivasi|rehne wala)\b|"
    rf"(?:मी|आम्ही|मैं|हम|मेरा घर|माझे घर|माझं घर)\s+(?:[{DEV}]+\s+){{1,4}}?(?:राहतो|राहते|राहतात|राहत|रहता|रहती|रहते|से|चा|ची|का|की|आहे|है)\s*(?:हूँ|हूं|हैं|आहे|आहोत|रहिवासी|निवासी|है)?", _I)
_AT = re.compile(r"\b(?:in|at|near|of|inside|within|from)\s+(?:the\s+)?(?:city of\s+)?$", _I)


@dataclass(frozen=True)
class Seen:
    """What a text says about the area. `text` is the message without the parts that are not the place of the problem."""
    outside: str | None = None  # the problem is said to be there
    kind: str | None = None
    home: str | None = None  # another district, but only as the place where the citizen lives
    located: bool = False  # "in Amravati", not only the name somewhere
    text: str = ""
    span: str = ""  # the words of the text that name it


def _hits(text: str) -> list[tuple[int, int, Place]]:
    out = []
    for p in places():
        for pat in (p.latin, p.dev):
            for m in pat.finditer(text) if pat else ():
                out.append((m.start(), m.end(), p))
    if not out:  # a small spelling slip of a long name: the same sound, never a word that is a Nanded place
        for m in re.finditer(r"\b[A-Za-z]{6,}\b", text):
            s = _sound(m.group())
            if len(s) >= 5 and (p := _by_sound().get(s)) and not find_taluka_in_text(m.group()):
                out.append((m.start(), m.end(), p))
    return sorted(out, key=lambda h: (h[0], -h[1]))


@lru_cache(maxsize=1)
def _by_sound() -> dict[str, Place]:
    return {_sound(p.name): p for p in places() if p.kind != "state" and " " not in p.name}


_IN_DEV = re.compile(r"(?:त|मध्ये|मधील|तील)$")  # "पुण्यात": in Pune, whatever comes next


def _reference(text: str, a: int, b: int, kind: str = "") -> bool:
    if kind == "state" or _IN_DEV.search(text[a:b]):
        return False
    return bool(_AFTER.match(text[b:]) or _BEFORE.search(text[:a]))


def look(text: str | None) -> Seen:
    """Which other district the text puts the problem in, if any."""
    text = text or ""
    hits = _hits(text)
    if not hits:
        homes = [m for m in _HOME.finditer(text)]
        rest = _HOME.sub(" ", text)
        # "I live in Itwara and the garbage ...": the only place in the message is also the place of the problem
        return Seen(text=rest if homes and find_taluka_in_text(rest) else text)
    homes = [(m.start(), m.end()) for m in _HOME.finditer(text)]
    lived, real = None, []
    for a, b, p in hits:
        if any(x <= a < y for x, y in homes):
            lived = lived or p.name
        elif not _reference(text, a, b, p.kind):
            real.append((a, b, p))
    rest = _HOME.sub(" ", text) if homes else text
    if real:
        real.sort(key=lambda h: (not _AT.search(text[:h[0]]), h[2].kind == "state"))
        a, b, p = real[0]
        located = bool(_AT.search(text[:a]) or re.match(r"\s*(?:city|district|mein|me|madhe|madhye|में|मध्ये|शहर|जिल)", text[b:], _I) or _IN_DEV.search(text[a:b]))
        return Seen(p.name, p.kind, lived, located, rest, text[a:b])
    return Seen(home=lived, text=rest)


def drop_outside(text: str) -> str:
    """The text without the names of other districts (used when both kinds of place are named)."""
    for a, b, p in reversed(_hits(text)):
        if not _reference(text, a, b, p.kind):
            text = f"{text[:a]} {text[b:]}"
    return " ".join(text.split())


def inside(text: str, localities: list[str]) -> str | None:
    """A Nanded taluka or known locality that the text names, else None."""
    return find_taluka_in_text(text) or find_locality_in_text(text, localities)


class OutsideArea(ValueError):
    """Nothing is stored, numbered, routed or announced when this is raised."""

    def __init__(self, place: str):
        super().__init__(place)
        self.place = place

    @property
    def detail(self) -> dict:
        return {"code": CODE, "supported_district": DISTRICT, "registration_allowed": False, "can_correct_location": True, "place": self.place,
                "message": f"PRATISAAD currently accepts complaints only within Nanded district. {self.place} is outside our service area. If you entered the wrong location, you can correct it."}


def problem_with(*, taluka: str | None, locality: str | None = None, landmark: str | None = None, text: str | None = None) -> str | None:
    """The last check before anything is registered: the name of the place outside Nanded, or None.
    A field of the form counts fully. A name inside the description counts when no taluka was given, or when the description itself says "in ..."."""
    for value in (taluka, locality, landmark):
        if value and (seen := look(value)).outside:
            return seen.outside
    known = normalize_taluka(taluka) in TALUKA_COORDS
    seen = look(text)
    if seen.outside and (not known and not find_taluka_in_text(seen.text) or (seen.located and not find_taluka_in_text(seen.text))):
        return seen.outside
    if taluka and not known and locality is None and len(taluka) > 2:  # a taluka that Nanded does not have
        return taluka.strip()[:60]
    return None


# Verified official services (opened on 2026-12-30). Shown only, never contacted.
SERVICES = [{"name": "Aaple Sarkar Grievance Redressal, Government of Maharashtra", "url": "https://grievances.maharashtra.gov.in", "for": "Maharashtra"},
            {"name": "CPGRAMS, Government of India", "url": "https://pgportal.gov.in", "for": "India"}]


def services_for(place: str | None) -> list[dict]:
    p = next((x for x in places() if x.name == place), None)
    maharashtra = p is not None and (p.kind == "district" or p.name in {"Pimpri-Chinchwad", "Kalyan-Dombivli", "Ichalkaranji", "Bhiwandi", "Vasai-Virar", "Udgir", "Pusad", "Umarkhed", "Basmat", "Shirdi", "Pandharpur", "Baramati"})
    return SERVICES if maharashtra else SERVICES[1:]
