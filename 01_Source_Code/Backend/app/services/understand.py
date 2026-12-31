"""What did the citizen just say? Deterministic reading of ONE message, in Marathi, Hindi, English and their romanised forms.

It runs on every message, with or without Gemini:
- with Gemini it is the safety net (keyboard mashing never reaches the model, places are checked against the citizen's own words);
- without Gemini it is the whole understanding, and it says "not sure" instead of guessing.

An unknown word is NOT meaningless: village names, surnames and dialect are kept. Only text that cannot be a word in any of the
languages (keyboard runs, no vowels, repeated letters) is called gibberish.
"""
import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.config import settings
from app.services import area
from app.services.geo import (_CUT, _NEAR, _NEAR_DEV, _NEAR_ROMAN, LOCALITY_ALIASES, TALUKA_ALIASES, TALUKA_COORDS, _sound, find_locality_in_text,
                              find_taluka_in_text, normalize_locality)
from app.services.offline_ai import CONCEPTS, concepts_in, tank_overflows

_I = re.IGNORECASE
DEV = "\u0900-\u097f"
WORD = re.compile(rf"[A-Za-z]+(?:'[a-z]+)?|[{DEV}\u200c\u200d]+|\d+")


def words_of(text: str) -> list[str]:
    return WORD.findall(text or "")


# ---------------------------------------------------------------- vocabulary
_COMMON = """a about after again all also always am an and any anyone anybody are area around as ask at away back bad be because been before being below
big both but by call can cannot check child children city close closed come coming complain complaint could day days dead did do does done down due each
even evening ever every everyone fine fix for from full get give go going good government had half happen happening has have he hello help her here
hi him his home hour hours house how i if immediate immediately in inside into is issue it its just keep know last late like little long look lot make
man many may me mean meant men month months more morning most much must my near need never new next night no nobody noone not nothing now of off office old on
once one only open or other our out over people please problem put really right road same say see she should side since small so some someone something soon
still stop street such take tell than thank thanks that the their them then there these they thing this those till time to today together tomorrow too town
two under until up us use very village want was water way we week weeks well went were what when where which while who why will with without woman women work
working would wrong year years yes yesterday yet you your three four five six seven eight nine ten sir madam okay ok sorry actually instead""".split()
_ROMAN = """aahe ahe aahet ahet aamchya amchya amcha aplya aai aaj aap aapka ab abhi accha achha aur aata ata band bahut bandh bijli bhai bolo chalu chahiye cha chi che
chya dada dila din divas diya do don ek gaav gaon gav gavat gavi gaya gayi gela geli gelya ghar gali galli ha hai hain haan han ho hota hoti hoy hua hui hum hun
hamare hamara hamari idhar ithe ja jaldi javal jawal kachra kachara kadhi kahan kahi kai kaise kal kam karo kar kara karat ke ki ka ko kon kaun koi
kripya krupaya kuch kuthe kya la lavkar light maze majha majhe mala mazi me mein madhe madhye mera meri mi mhanje mujhe motha mothe na naav naam nahi nahin nai nako
nala nali nantar nhi pan pani paani pasun paas pass par pe parat paryant phir rasta raste rastyavar rahi raha rahe roj saheb sagle samor samasya se sahi
tak takrar tar taar tari te teen tin tithe thik theek tu tumhi tutla tutle tutli tyala var wala wale vij yahan yeh yet yete yeto ye zala zali zale zhala dakhla shikayat
madad madat namaskar namaste dhanyavaad dhanyawad shukriya aabhari abhari kiti kitna kitne char paach panch saha saat aath nau daha hafta hafte athavda mahina
mahine varsh saal khadde khadda padla padli padle gir gira giri gire latak lombat khali neeche upar ughdi khula khuli khule""".split()
# Common words that are neither a place nor a complaint: an answer made only of these is off the question.
_OFF_TOPIC = re.compile(
    r"\b(cricket|football|movies?|films?|songs?|music|pizza|food|lunch|dinner|jokes?|weather|love|hobby|games?|gaming|birthday|girlfriend|boyfriend|"
    r"ipl|kohli|dhoni|actor|actress|whatsapp|facebook|instagram|bitcoin|politics|election|prime minister|capital of|recipe|homework|exam results?)\b|"
    r"\bi (like|love|enjoy|hate|am (fine|good|happy|bored|hungry|sleepy))\b|क्रिकेट|चित्रपट|सिनेमा|फिल्म|गाना|गाणे|खाना खा|जेवण|मौसम|हवामान|जोक|प्रेम", _I)
_KNOWN = set(_COMMON) | set(_ROMAN)
VAGUE = set("""problem problems issue issues trouble wrong something some thing complaint complain help please sir madam check look into matter regarding about have has had
there is are was a an the my our me i we us it its in at of to for on and with this that want need report hello hi see kindly not good bad very big samasya problam
samsya takrar takraar shikayat madad madat hai ahe aahe ka ki ke cha chi che mala mujhe kuch kahi ek zala zali kripya krupaya
समस्या समस्याएं तक्रार शिकायत अडचण दिक्कत परेशानी प्रॉब्लेम प्रॉब्लम आहे आहेत है हैं मला मुझे मेरी माझी माझे आमच्या हमारे हमारी काही कुछ एक कृपया मदत मदद करा करो करें नमस्कार नमस्ते
की का के को में मध्ये आणि और व ला ची चा चे च्या बद्दल विषयी सर साहेब नोंदवायची करायची करनी""".split())

_PLACE_SAMPLES = """wadgaon pimpalgaon limbgaon barul marwali visthapit deglur wajegaon asarjan vishnupuri kautha sangvi balirampur dhanegaon baradshevala
hipparga chikhali mukramabad jamb savargaon parbhani hingoli latur maharashtra ambedkar chowk gurudwara gokul nagar anand shrinagar bhagya hanuman gadh taroda khurd budruk
wasarni pawdewadi nerli brahmanwada kasarkheda shelgaon yelegaon malakoli hadsani talegaon ghungrala krishnur ramtirth sagroli kundalwadi atkali jarikot karadkhed shahapur
bembar kini mogali matul lamkani sawargaon ashti nivgha pimpri manatha kolambi pethwadij usmannagar digras kaudgaon rohidas buddha vihar mahalaxmi""".split()


@lru_cache(maxsize=1)
def _corpus() -> tuple[frozenset[str], frozenset[str]]:
    """(known words, letter pairs that occur in real words). Learnt from the project's own complaint history and word lists."""
    vocab = set(_KNOWN) | set(_PLACE_SAMPLES) | {t.lower() for t in TALUKA_COORDS} | {a for a in TALUKA_ALIASES if a.isascii()}
    for group in CONCEPTS.values():
        vocab |= {w.lower() for phrase in group for w in words_of(phrase) if w.isascii()}
    try:
        with open(settings.data_dir / "mock_grievance_history.csv", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                vocab |= {w.lower() for w in words_of(" ".join((r["complaint_text"], r["resolution_text"] or "", r["broad_location_locality"]))) if w.isascii()}
    except OSError:
        pass  # the built-in lists are enough
    return frozenset(vocab), frozenset(w[i:i + 2] for w in vocab if w.isalpha() for i in range(len(w) - 1))


# ---------------------------------------------------------------- gibberish
_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
_RUNS = [s for row in _ROWS for s in (row, row[::-1])]
_VARNAMALA = ["कखगघ", "चछजझ", "टठडढ", "तथदध", "पफबभ", "यरलव"]
_MATRA = "ािीुूृेैोौ"
_BARE = re.compile("[क-ह]")


def _keyboard_run(w: str) -> int:
    best = 0
    for row in _RUNS:
        for i in range(len(w)):
            n = 0
            while i + n < len(w) and w[i:i + n + 1] in row:
                n += 1
            best = max(best, n)
    return best


_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
_TRIPLE = "|".join({r[i:i + 3] for row in _ROWS for r in (row, row[::-1]) for i in range(len(row) - 2)})
_ROLLS = re.compile(rf"({_TRIPLE}){{2,}}[a-z]?")  # "asdasd", "oiuwer": nothing but fingers rolling over neighbouring keys


def junk_word(token: str) -> bool:
    """Cannot be a word of any language we serve. An unfamiliar but pronounceable word is never junk."""
    if token.isdigit():
        return False
    if re.search(rf"[{DEV}]", token):
        return bool(re.search(r"(.)\1{3,}", token) or token[0] in _MATRA + "्ंँः" or re.search(rf"[{_MATRA}]{{2,}}|््", token)
                    or (len(token) <= 6 and any(token in row or (len(token) >= 3 and token[:3] in row) for row in _VARNAMALA))
                    or (len(token) >= 9 and len(_BARE.findall(token)) == len(token)))
    w = token.lower().replace("'", "")
    vocab, pairs = _corpus()
    if w in vocab or len(w) <= 2:
        return False
    if re.search(r"(.)\1{3,}", w) or len(set(w)) == 1 or re.fullmatch(r"(.{1,3})\1{2,}.{0,2}", w):
        return True
    if _ROLLS.fullmatch(w):
        return True
    run = _keyboard_run(w)
    if run == len(w) or run >= 5 or (run >= 4 and len(w) <= 6):
        return True
    if not re.search(r"[aeiouy]", w):
        return len(w) >= 4 and not (token.isupper() and len(token) <= 6)  # MSEB, MSRTC, PWD are fine
    if re.search(r"[^aeiouy]{6,}", w):
        return True
    unseen = sum(w[i:i + 2] not in pairs for i in range(len(w) - 1)) / (len(w) - 1)
    return len(w) >= 5 and unseen >= (0.5 if len(w) < 8 else 0.34)


def is_gibberish(text: str) -> bool:
    """True when nothing in the message can be a word. Numbers alone and symbols alone say nothing either."""
    toks = [w for w in words_of(text) if not w.isdigit()]
    if not toks:
        return True
    good = [w for w in toks if not junk_word(w)]
    if not good:
        return True
    # "sfksj the qwrtp": mostly junk, and what is left says nothing
    return len(good) < len(toks) and all(len(w) <= 2 or w.lower() in _KNOWN for w in good) and len(good) <= len(toks) - len(good)


def drop_junk(text: str) -> str:
    out = WORD.sub(lambda m: "" if junk_word(m.group(0)) else m.group(0), text)
    return re.sub(r"\s+([,.;!?।])", r"\1", re.sub(r"[ \t]{2,}", " ", out)).strip(" ,;-")


# ---------------------------------------------------------------- duration
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a": 1, "an": 1, "few": None, "several": None, "many": None,
        "ek": 1, "do": 2, "don": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paach": 5, "panch": 5, "paanch": 5, "saha": 6, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "daha": 10, "das": 10,
        "एक": 1, "दो": 2, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "पांच": 5, "पाँच": 5, "सहा": 6, "छह": 6, "सात": 7, "आठ": 8, "नऊ": 9, "नौ": 9, "दहा": 10, "दस": 10,
        "पंधरा": 15, "पंद्रह": 15, "वीस": 20, "बीस": 20, "अनेक": None, "कई": None, "काही": None, "कुछ": None, "kai": None, "kahi": None, "kuch": None}
_UNIT = [(1, r"days?|din|divas\w*|दिवस\w*|दिवसांपासून|दिन\w*|दिनों"), (7, r"weeks?|haft[ae]\w*|athavd\w*|आठवड\S*|हफ्त\S*|हफ़्त\S*|सप्ताह"),
         (30, r"months?|mahin\w*|महिन\S*|महीन\S*"), (365, r"years?|varsh\w*|saal|वर्ष\S*|साल"), (0, r"hours?|ghant\w*|तास\S*|घंट\S*")]
_DUR = re.compile(r"(?<!\w)(?:for |since |from |last |past |the |over |about |more than |गेल्या |पिछले |pichle |gelya )*"
                  rf"(\d{{1,3}}|{'|'.join(sorted(_NUM, key=len, reverse=True))})\s+({'|'.join(u for _, u in _UNIT)})(?:\s+(?:se|pasun|से|पासून|ago|now))*(?![\w{DEV}])", _I)
_DUR_WORD = re.compile(rf"(?<![\w{DEV}])(?:since |from )?(?:(yesterday|kal(?: se| pasun)?|काल(?:पासून)?|कल(?: से)?)|(today|this morning|last night|aaj(?: se)?|आज(?:पासून)?(?: से)?|"
                       rf"monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(last week|मागच्या आठवड्यापासून|पिछले हफ्ते से)|(last month))(?![\w{DEV}])", _I)


def find_duration(text: str) -> tuple[str | None, int | None, str]:
    """(the citizen's own words, days if known, the text without it)."""
    if m := _DUR.search(text):
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM.get(m.group(1).lower())
        unit = next(d for d, u in _UNIT if re.fullmatch(u, m.group(2), _I))
        days = max(1, n * unit) if n and unit else None
    elif m := _DUR_WORD.search(text):
        days = 1 if m.group(1) or m.group(2) else 7 if m.group(3) else 30
    else:
        return None, None, text
    phrase = re.sub(r"^(for|since|from|last|past|the)\s+(?=\S)", "", m.group(0).strip(), flags=_I) if not re.match(r"last (week|month|night)", m.group(0).strip(), _I) else m.group(0).strip()
    return phrase, days, f"{text[:m.start()]} {text[m.end():]}"


# ---------------------------------------------------------------- place
# Locality names from the data that are also ordinary words: counted only when the message is clearly about a place.
_ORDINARY = {"Ravi", "Rui", "Wai", "Pota", "Jamb", "Sindhi", "Gunj", "Lahan", "Barad"}
_GENERIC = r"(?:nagar|chowk|galli|gali|colony|wadi|vasti|basti|peth|road|market|bazaar|bazar|ward|sector|layout|camp|naka|society|tanda|village|gaon|gav|gaav|town)"
_GENERIC_DEV = r"(?:नगर|चौक\S*|गल्ली\S*|गली|कॉलनी\S*|वाडी\S*|वस्ती\S*|बस्ती|पेठ\S*|बाजार\S*|वार्ड|प्रभाग|नाक\S*|गाव\S*|गांव|गाँव|तांड\S*)"
_AT_PLACE = re.compile(rf"\b([A-Z][a-z]{{2,}}(?:\s+[A-Z][a-z]+)?)\s+({_GENERIC})\b|\b(?:village|gaon|ward)\s+([A-Z][a-z]{{2,}}|\d{{1,3}})\b", re.ASCII)
_IN_PLACE = re.compile(r"\b(?:in|at|from)\s+([A-Z][a-z]{3,}(?:\s+[A-Z][a-z]{2,})?|[A-Z][a-z]{1,2}\s+[A-Z][a-z]{2,}|[A-Za-z]{2,}\s+(?:[Nn]agar|[Cc]olony|[Ww]adi|[Pp]eth|[Gg]alli))\b")
_AT_DEV = re.compile(rf"([{DEV}]{{2,}})\s+{_GENERIC_DEV}(?![{DEV}])")
_PLACE_CUE = re.compile(rf"\b{_GENERIC}\b|\b(school|temple|mandir|masjid|bus stand|station|hospital|bank|post office|tank|talab|bridge|office|college|shop|statue|petrol pump|well|dargah|gurudwara)\b|"
                        rf"{_GENERIC_DEV}(?![{DEV}])|मंदिर|मशीद|मस्जिद|शाळे|स्कूल|बँक|बैंक|दवाखान|अस्पताल|स्टँड|स्टैंड|स्थानक|स्टेशन|पूल|पुल", _I)
_PLACE_FILLER = set("""it is its the a an in at of near this that my our place located location here there area village town city taluka taluk tehsil district dist maharashtra india from to side
hai ahe aahe mein madhe madhye me yethe ithe yahan ka ki ke cha chi che gaon gav gaav name called sir please and problem wire issue happening happened
हे ते आहे है में मध्ये येथे इथे यहाँ यहां का की के चा ची चे गाव गावात गांव गाँव तालुका तालुक्यात जिल्हा जिला नाव नाम आमचे आमच्या हमारे मेरे माझ्या ठिकाण जगह परिसर भाग भागात इलाका समस्या
sorry actually i meant mean no not but wrong correct change instead अरे नाही नहीं चुकून""".split())
_VAGUE_PLACE = re.compile(r"^\W*(here|there|my (area|village|home|house|place|street)|our (area|village|street)|near my (house|home)|same place|everywhere|इथे|येथे|यहाँ|यहां|आमच्या (गावात|भागात|घराजवळ)|हमारे (गांव|गाँव|घर|इलाके)( में| के पास)?|"
                          r"yahan|yahin|ithe|amchya gavat|hamare gaon mein|mere ghar ke paas)\W*$", _I)


@dataclass
class Place:
    taluka: str | None = None
    talukas: list[str] = field(default_factory=list)  # more than one: ask which
    locality: str | None = None
    known: bool = False  # the locality is in the district's own data
    landmark: str | None = None
    unsure: str | None = None  # real words that may or may not be a place name: ask
    outside: str | None = None  # a real place in another district (services/area.py)
    outside_words: str = ""

    def __bool__(self) -> bool:
        return bool(self.outside or self.taluka or self.talukas or self.locality or self.landmark)


def all_talukas(text: str) -> list[str]:
    low, hits = text.lower(), {}
    for t in TALUKA_COORDS:
        if m := re.search(rf"\b{t.lower()}\b", low):
            hits[t] = m.start()
    for alias, t in TALUKA_ALIASES.items():
        i = re.search(rf"\b{re.escape(alias)}\b", low).start() if alias.isascii() and re.search(rf"\b{re.escape(alias)}\b", low) else (-1 if alias.isascii() else text.find(alias))
        if i >= 0:
            hits[t] = min(hits.get(t, i), i)
    found = sorted(hits, key=hits.get)
    return [t for t in found if t != "Nanded"] if len(found) > 1 else found  # "Loha, Nanded": Nanded is the district


def _close(word: str, names: list[str]) -> str | None:
    """A small spelling slip of a known name ("Nandad", "Kinvat", "Itvara"). Two names that differ only at the start
    ("Wadgaon" / "Hadgaon") are different places, so the first letter and the part before -gaon must agree."""
    import difflib

    def stem(s: str) -> str:
        return re.sub(r"(gaon|gav|gaav|gao|nagar|khed|wadi|pur)$", "", s)

    w = word.lower()
    if len(w) < 4:
        return None
    same = [n for n in names if _sound(n) == _sound(w) and n[0].lower() == w[0] and len(_sound(n)) >= 3]
    if len(same) == 1:
        return same[0]
    near = [n for n in names if len(w) >= 5 and n[0].lower() == w[0] and difflib.SequenceMatcher(None, n.lower(), w).ratio() >= 0.8
            and difflib.SequenceMatcher(None, stem(n.lower()), stem(w)).ratio() >= 0.75]
    return near[0] if len(near) == 1 else None


def _strip(text: str, *parts: str | None) -> str:
    for p in parts:
        if p:
            text = re.sub(re.escape(p), " ", text, flags=_I)
    return " ".join(text.split()).strip(" ,.;-:")


def _surface(text: str, name: str) -> list[str]:
    """The words of the text that mean this place name, whatever the script or suffix ("इतवारात" for Itwara)."""
    if re.search(rf"\b{re.escape(name)}\b", text, _I):
        return [name]
    out = [a for a, t in {**TALUKA_ALIASES, **LOCALITY_ALIASES}.items() if t == name and (a in text or (a.isascii() and a in text.lower()))]
    key = _sound(name)
    return out or [w for w in words_of(text) if len(key) >= 3 and _sound(w).startswith(key) and len(w) <= len(name) + 6]


def find_place(text: str, localities: list[str], *, expected: bool = False) -> Place:
    seen = area.look(drop_junk(text))  # where the citizen lives is left out; another district is recognised
    if not seen.outside:
        return _inside(seen.text, localities, expected=expected)
    p = _inside(area.drop_outside(seen.text), localities)
    if not p.talukas:  # "Shivaji Nagar, Pune" is in Pune
        p = Place()
    p.outside, p.outside_words = seen.outside, seen.span
    return p


def _inside(text: str, localities: list[str], *, expected: bool = False) -> Place:
    """The place in Nanded district, or a name that may be one."""
    p = Place()
    p.talukas = all_talukas(text)
    p.taluka = p.talukas[0] if len(p.talukas) == 1 else None
    loc = find_locality_in_text(text, localities)
    if loc in _ORDINARY and not (expected or re.search(rf"\b(in|at|near|village)\s+{loc}\b|\b{loc}\s+(village|gaon)\b", text, _I)):
        loc = None
    if loc and loc.removesuffix(" Town") in TALUKA_COORDS and p.talukas and loc.removesuffix(" Town") not in p.talukas:
        loc = None
    p.locality, p.known = loc, bool(loc)

    if m := _NEAR.search(text):
        thing = _CUT.sub("", m.group(2)).strip()
        thing = re.sub(r"^(the|a|an|our|my)\s+", "", thing, flags=_I)
        thing = _strip(thing, *(n for x in (p.locality, p.taluka) if x for n in _surface(thing, x)))
        if len(thing) >= 3 and not re.fullmatch(r"(house|home|place|area)", thing, _I):
            p.landmark = f"{m.group(1).capitalize()} {thing}"
    elif m := _NEAR_DEV.search(text) or _NEAR_ROMAN.search(text):
        thing = _strip(m.group(1), *(n for x in (p.locality, p.taluka) if x for n in _surface(m.group(1), x)))
        if len(thing.split()) and not re.match(r"^(के|की|ke|जवळ|javal|jawal)\b", thing):
            p.landmark = thing

    if not p.locality:
        own = re.compile(rf"\b({'|'.join(TALUKA_COORDS)})\b", _I)
        m = _AT_PLACE.search(text) or _IN_PLACE.search(text)
        name = m and (m.group(0) if m.re is _AT_PLACE else m.group(1))
        if name and not own.search(name) and not (p.landmark and name in p.landmark) and name.split()[0].lower() not in _KNOWN:
            p.locality = name
        elif (m := _AT_DEV.search(text)) and not find_taluka_in_text(m.group(1)) and m.group(1) not in _PLACE_FILLER | VAGUE and not (p.landmark and m.group(0) in p.landmark):
            p.locality = m.group(0)

    if expected and not (p.taluka or p.talukas) or (expected and not p.locality and not p.landmark):
        rest = _strip(find_duration(text)[2], p.landmark, *(n for x in (p.locality, p.taluka) if x for n in _surface(text, x)))
        left = [w for w in words_of(rest) if w.lower() not in _PLACE_FILLER and not w.isdigit()]
        for w in left:  # spelling slips of known names
            if not p.taluka and not p.talukas and (t := _close(w, list(TALUKA_COORDS))):
                p.taluka, p.talukas = t, [t]
            elif not p.known and (k := _close(w, localities)):
                p.locality, p.known = normalize_locality(k), True
        left = [w for w in left if not (p.taluka and _close(w, [p.taluka])) and not (p.known and _close(w, [p.locality]))]
        ordinary = [w for w in left if w.lower() in _KNOWN and w.lower() not in {"nagar", "gaon", "gav"}]
        if left and not p.locality and not _OFF_TOPIC.search(rest) and not _VAGUE_PLACE.match(text) and not is_gibberish(rest):
            cue = bool(_PLACE_CUE.search(rest))
            if (cue and len(left) <= 7) or (len(left) <= 3 and not ordinary and not (set(concepts_in(rest)) - {"school", "park", "hospital", "bus"})):
                keep = " ".join(w for w in rest.split() if w.strip(",.;").lower() not in {"it", "is", "in", "at", "the", "its", "it's", "hai", "ahe", "aahe", "है", "आहे", "में", "मध्ये", "mein", "madhe"})
                if cue and not re.search(rf"\b{_GENERIC}\b|{_GENERIC_DEV}(?![{DEV}])", rest, _I):
                    p.landmark = p.landmark or keep[:80].strip(" ,.")
                elif cue or len(left) == 1 or not rest.isascii() or left[0][0].isupper():
                    p.locality = keep[:60].strip(" ,.")
                else:
                    p.unsure = keep[:60].strip(" ,.")
    return p


# ---------------------------------------------------------------- problem
@dataclass(frozen=True)
class Kind:
    id: str
    pattern: re.Pattern
    label: tuple[str, str, str]  # en, hi, mr (a tappable choice)
    sentence: tuple[str, str, str]
    hazard: bool = False


def _k(id, pat, label, sentence, hazard=False):
    return Kind(id, re.compile(pat, _I), label, sentence, hazard)


@dataclass(frozen=True)
class Topic:
    id: str
    concepts: tuple[str, ...]
    name: tuple[str, str, str]
    kinds: tuple[Kind, ...] = ()
    pattern: re.Pattern | None = None
    show: tuple[str, ...] = ()  # which choices to offer first (kinds are matched in their own order)

    @property
    def offered(self) -> list[Kind]:
        return [k for i in self.show for k in self.kinds if k.id == i] + [k for k in self.kinds if k.id not in self.show]


# Used only to ask a better question and to write a clean sentence. The official category is chosen later by the Classifier
# Agent from the active policy, so a category added by a new policy needs nothing here.
TOPICS: list[Topic] = [
    Topic("wire", ("wire",), ("the electric wire", "बिजली का तार", "विजेची तार"), (
        _k("fallen", r"\bfall|\bfell|lying|on the (ground|road)|\bgir\w*|pad(la|li|le)|गिर|पडल|पडून", ("Fallen on the ground", "नीचे गिरा है", "खाली पडली आहे"),
           ("An electric wire has fallen to the ground", "बिजली का तार ज़मीन पर गिरा है", "विजेची तार जमिनीवर पडली आहे"), True),
        _k("sparking", r"spark|flame|\bfire|jal (raha|rahi)|chingari|ठिणग|चिंगार|स्पार्क|जळत", ("Sparking", "चिंगारी निकल रही है", "ठिणग्या उडत आहेत"),
           ("An electric wire is sparking", "बिजली के तार से चिंगारी निकल रही है", "विजेच्या तारेतून ठिणग्या उडत आहेत"), True),
        _k("hanging", r"hang|too low|\blow\b|sagg|loose|latak|lomb|lataka|neeche|khali|लटक|लोंब|नीचे|खाली|ढील|सैल", ("Hanging low", "नीचे लटक रहा है", "खाली लोंबकळत आहे"),
           ("An electric wire is hanging low", "बिजली का तार नीचे लटक रहा है", "विजेची तार खाली लोंबकळत आहे"), True),
        _k("broken", r"brok|snapp|\bcut\b|\btut|\btoot|तुट|टूट", ("Broken wire", "तार टूटा है", "तार तुटली आहे"),
           ("An electric wire is broken", "बिजली का तार टूट गया है", "विजेची तार तुटली आहे"), True),
        _k("exposed", r"expos|\bopen\b|naked|\bbare\b|insulation|khul[aie]|ughd|उघड|खुल|नंग", ("Open / exposed wire", "खुला तार", "उघडी तार"),
           ("An electric wire is exposed", "बिजली का तार खुला है", "विजेची तार उघडी आहे"), True),
        _k("shock", r"shock|\bcurrent\b|करंट|शॉक|धक्का|झटक", ("Gives a shock", "करंट लगता है", "शॉक बसतो"),
           ("An electric wire gives a shock", "बिजली के तार से करंट लगता है", "विजेच्या तारेचा शॉक बसतो"), True)), show=("broken", "hanging", "sparking", "fallen")),
    Topic("streetlight", ("streetlight",), ("the streetlight", "स्ट्रीट लाइट", "पथदिवा"), (
        _k("off", r"\boff\b|not work|broken|kharab|खराब|dark|band\b|bandh|out\b|fused|बंद|अंधार|अंधेर|नहीं जल|लागत नाही", ("Not working", "बंद है", "बंद आहे"),
           ("The streetlight is not working", "स्ट्रीट लाइट बंद है", "पथदिवा बंद आहे")),
        _k("flicker", r"flicker|blink|dim\b|मिणमिण|टिमटिम|लुकलुक", ("Dim or flickering", "टिमटिमाती है", "लुकलुकतो"),
           ("The streetlight is dim or flickering", "स्ट्रीट लाइट टिमटिमाती है", "पथदिवा लुकलुकतो")),
        _k("pole", r"pole|post|khamba|खांब|खंभ", ("Pole damaged", "खंभा टूटा है", "खांब तुटला आहे"),
           ("The streetlight pole is damaged", "स्ट्रीट लाइट का खंभा टूटा है", "पथदिव्याचा खांब तुटला आहे")))),
    Topic("power", ("power",), ("the electricity", "बिजली", "वीज"), (
        _k("outage", r"power ?cut|outage|no (power|light|electric)|gone|geli|gayi|chali|nahi|nahin|नाही|नहीं|गेली|गई|गुल|(?:बिजली|लाइट|लाईट|वीज)[^।.,]{0,25}(?:जाती|जाते|जात )|(?:goes|going|went|cuts?) (?:off|out)|load ?shed|लोडशेड", ("Power cut", "बिजली नहीं है", "वीज नाही"),
           ("There is no electricity supply", "बिजली की आपूर्ति बंद है", "वीजपुरवठा बंद आहे")),
        _k("streetlight", r"street ?light|पथदिव|स्ट्रीट", ("Streetlight is off", "स्ट्रीट लाइट बंद है", "पथदिवा बंद आहे"),
           ("The streetlight is not working", "स्ट्रीट लाइट बंद है", "पथदिवा बंद आहे")),
        _k("wire", r"wire|\bta+r\b|तार", ("Problem with a wire", "तार की समस्या", "तारेची समस्या"), ("", "", "")),
        _k("voltage", r"voltage|fluctuat|व्होल्टेज|वोल्टेज", ("Low or changing voltage", "वोल्टेज कम-ज़्यादा", "व्होल्टेज कमी-जास्त"),
           ("The voltage is low or keeps changing", "वोल्टेज कम-ज़्यादा होता है", "व्होल्टेज कमी-जास्त होते")),
        _k("transformer", r"transformer|डीपी|\bdp\b|ट्रान्सफॉर्मर|ट्रांसफार्मर", ("Transformer problem", "ट्रांसफार्मर खराब", "ट्रान्सफॉर्मर बिघडला"),
           ("The transformer is faulty", "ट्रांसफार्मर खराब है", "ट्रान्सफॉर्मर बिघडला आहे"))),
          re.compile(r"\b(electric\w*|power|lights?|bijli|vij|veej|current)\b|वीज|विजे|बिजली|लाइट|लाईट", _I)),
    Topic("drain", ("drain",), ("the drain", "नाली", "गटार"), (
        _k("manhole", r"manhole|cover|lid\b|झाकण|ढक्कन|मॅनहोल|मैनहोल|\bopen\b|उघड|खुल", ("Open manhole / no cover", "खुला मैनहोल", "उघडे मॅनहोल"),
           ("A drain or manhole is open without a cover", "नाली या मैनहोल बिना ढक्कन खुला है", "गटार किंवा मॅनहोल झाकणाविना उघडे आहे"), True),
        _k("overflow", r"overflow|spill|sewage on|ओसंड|वाहत|उफन|बह रह", ("Overflowing", "उफन रही है", "ओसंडून वाहते"),
           ("The drain is overflowing", "नाली उफन रही है", "गटार ओसंडून वाहत आहे")),
        _k("blocked", r"block|chok|clog|\bjam\b|tumb|तुंब|जाम|भरल", ("Blocked", "जाम है", "तुंबले आहे"), ("The drain is blocked", "नाली जाम है", "गटार तुंबले आहे")),
        _k("standing", r"stagnat|standing|water ?log|साच|जमा|भर गय", ("Water standing", "पानी जमा है", "पाणी साचले आहे"),
           ("Dirty water is standing at the drain", "नाली का पानी जमा है", "गटाराचे पाणी साचले आहे"))), show=("blocked", "overflow", "standing", "manhole")),
    Topic("garbage", ("garbage",), ("the garbage", "कचरा", "कचरा"), (
        _k("uncollected", r"not (been |being |getting )?(collect|pick|lift|clean)|uncollected|uchal|utha|उचल|उठा|नहीं आ|येत नाही|गाडी|गाड़ी", ("Not collected", "नहीं उठाया गया", "उचलला नाही"),
           ("The garbage is not being collected", "कचरा नहीं उठाया जा रहा है", "कचरा उचलला जात नाही")),
        _k("burning", r"burn|smoke|jala|जाळ|जला|धूर|धुआं", ("Being burnt", "जलाया जा रहा है", "जाळला जातो"), ("Garbage is being burnt", "कचरा जलाया जा रहा है", "कचरा जाळला जात आहे")),
        _k("overflow", r"overflow|\bbins?\b|full\b|कुंडी|कूड़ेदान|भरल|भर गय", ("Bin overflowing", "कूड़ेदान भर गया", "कचराकुंडी भरली"),
           ("The garbage bin is overflowing", "कूड़ेदान भरकर बह रहा है", "कचराकुंडी भरून वाहत आहे")),
        _k("dumping", r"dump|throw|pil(?:e|ing)|heap|strewn|accumulat|lying|spread|scatter|litter|phek|takta|\bpad[ai]\b|\bpadl[ai]|phail|pasar|पड़ा|फैल|पसर|टाक|फेंक|ढीग|ढेर|साचल|पडल", ("Dumped in the open", "खुले में फेंका जाता है", "उघड्यावर टाकला जातो"),
           ("Garbage is being dumped in the open", "कचरा खुले में फेंका जा रहा है", "कचरा उघड्यावर टाकला जात आहे"))), show=("uncollected", "overflow", "dumping", "burning")),
    Topic("pipe", ("pipe",), ("the water pipe", "पानी की पाइपलाइन", "पाण्याची पाईपलाईन"), (
        _k("leak", r"leak|burst|brok|damag|tut|toot|fut|गळ|फुट|फूट|फट|रिस|लीक|तुट|टूट", ("Leaking or broken", "रिसाव या टूटी है", "गळते किंवा फुटली"),
           ("The water pipeline is leaking", "पानी की पाइपलाइन से रिसाव हो रहा है", "पाण्याची पाईपलाईन गळत आहे")),
        _k("none", r"no (new )?(pipe|connection|water)|नाही|नहीं", ("No water comes", "पानी नहीं आता", "पाणी येत नाही"), ("No water comes from the pipeline", "पाइपलाइन से पानी नहीं आता", "पाईपलाईनला पाणी येत नाही")))),
    Topic("water", ("dirty_water", "water"), ("the water", "पानी", "पाणी"), (
        _k("dirty", r"dirty|smell|muddy|contamin|yellow|unsafe|ganda|gadhul|ghan |गढूळ|गंदा|घाण|दूषित|मैला|पिवळ", ("Dirty water", "गंदा पानी आता है", "घाण पाणी येते"),
           ("Dirty water comes from the tap", "नल से गंदा पानी आता है", "नळाला घाण पाणी येते")),
        _k("tank", r"(?!)", ("Water tank overflowing", "टंकी बह रही है", "टाकी ओसंडते"),  # added by kinds_in: it needs the tank and the overflowing
           ("Water is overflowing from a water tank", "पानी की टंकी से पानी बह रहा है", "पाण्याच्या टाकीतून पाणी वाहत आहे")),
        _k("leak", r"leak|burst|wast|गळ|फुट|रिस|लीक|वाया", ("Leaking pipeline", "पाइपलाइन से रिसाव", "पाईपलाईन गळते"),
           ("The water pipeline is leaking", "पानी की पाइपलाइन से रिसाव हो रहा है", "पाण्याची पाईपलाईन गळत आहे")),
        _k("low", r"low pressure|pressure|slow|दाब|दबाव|प्रेशर", ("Low pressure", "कम दबाव", "कमी दाब"), ("The water pressure is low", "पानी का दबाव कम है", "पाण्याचा दाब कमी आहे")),
        _k("irregular", r"irregular|sometimes|not regular|अनियमित|नियमित|कभी-कभी|कधीकधी", ("Irregular supply", "अनियमित पानी", "अनियमित पाणी"),
           ("The water supply is irregular", "पानी नियमित नहीं आता", "पाणी नियमित येत नाही")),
        _k("none", r"no (drinking )?water|not (com|get|receiv|avail)|no supply|stopp|nahi|nahin|nhi|yet nahi|येत नाही|नाही|नहीं|बंद|टंचाई|किल्लत", ("No water", "पानी नहीं आता", "पाणी येत नाही"),
           ("There is no water supply", "पानी नहीं आ रहा है", "पाणी येत नाही"))), show=("none", "dirty", "low", "leak")),
    Topic("road", ("road", "pothole", "footpath"), ("the road", "सड़क", "रस्ता"), (
        _k("pothole", r"pot ?h?ole?s?\b|khadd|gaddh|खड्ड|गड्ढ|गड्ड", ("Potholes", "गड्ढे हैं", "खड्डे आहेत"), ("There are potholes on the road", "सड़क पर गड्ढे हैं", "रस्त्यावर खड्डे आहेत")),
        _k("blocked", r"block|closed|encroach|obstruct|tree|अडव|बंद|अतिक्रम|रुकावट", ("Road blocked", "सड़क बंद है", "रस्ता बंद आहे"), ("The road is blocked", "सड़क बंद है", "रस्ता बंद आहे")),
        _k("unfinished", r"incomplete|unfinished|half|pending|अपूर्ण|अर्धवट|अधूर", ("Work left unfinished", "काम अधूरा है", "काम अर्धवट आहे"),
           ("The road work is unfinished", "सड़क का काम अधूरा है", "रस्त्याचे काम अर्धवट आहे")),
        _k("damaged", r"damag|brok|crack|bad\b|kharab|worn|cave[sd]? in|caving|sunk|खच|तुट|टूट|खराब|उखड", ("Damaged surface", "सड़क टूटी है", "रस्ता खराब आहे"), ("The road is damaged", "सड़क टूटी हुई है", "रस्ता खराब झाला आहे")))),
] + [Topic(c, (c,), names) for c, names in {
    "toilet": ("the public toilet", "शौचालय", "शौचालय"), "hospital": ("the health centre", "स्वास्थ्य केंद्र", "आरोग्य केंद्र"), "school": ("the school", "स्कूल", "शाळा"),
    "certificate": ("the certificate", "प्रमाणपत्र", "दाखला"), "land_record": ("the land record", "भूमि अभिलेख", "जमीन नोंद"), "panchayat": ("the gram panchayat", "ग्राम पंचायत", "ग्रामपंचायत"),
    "park": ("the park", "उद्यान", "उद्यान"), "scheme": ("the government scheme", "सरकारी योजना", "शासकीय योजना"), "bus": ("the bus service", "बस सेवा", "बस सेवा"),
    "agriculture": ("the farming service", "कृषि सेवा", "कृषी सेवा"), "canal": ("the canal", "नहर", "कालवा"), "vet": ("the animal health service", "पशु चिकित्सा सेवा", "पशुवैद्यकीय सेवा"),
    "ration": ("the ration shop", "राशन दुकान", "रेशन दुकान")}.items()]
TOPIC = {t.id: t for t in TOPICS}

# concepts that already say what is wrong ("shortage" and "not_collected" also match "water supply" / "garbage collection", so they need more)
_DEFECT = {"pothole", "leak", "dirty_water", "dumping", "blocked", "flood", "wrong_dept", "repeated", "damaged", "off", "delay"}
# Signs that something is wrong, whatever the subject.
_CUE = re.compile(
    r"\b(not|no|never|without|nobody|cannot|can't|isn't|aren't|won't|doesn't|didn't|hasn't|haven't|don't|un\w{4,}ed|broken?|brok\w*|bit(e|es|ten|ing)|attack\w*|stol\w*|theft|missing|fall\w*|fell|burn\w*|"
    r"smell\w*|stink\w*|noise|loud|nuisance|dirty|unsafe|danger\w*|risk\w*|illegal\w*|encroach\w*|bribe\w*|corrupt\w*|refus\w*|den(y|ied|ies)|reject\w*|delay\w*|late|stuck|leak\w*|damag\w*|crack\w*|collaps\w*|"
    r"lying|hang\w*|spark\w*|flood\w*|overflow\w*|block\w*|clos(ed|es)|shut|stopp\w*|fail\w*|sick|ill|died|dead|dying|injur\w*|accident\w*|suffer\w*|harass\w*|threat\w*|abus\w*|beat\w*|tripped|scared|shortage|lack\w*|only|loose|too (many|much|few)|"
    r"overcharg\w*|cheat\w*|fraud|poor|bad|worst|rude|absent|mosquito\w*|stray|weeds?|overgrown|sue|compensation|fixed|repair\w*|clean\w*|"
    r"nahi+|nahin|nhi|nai|band|bandh|tut\w*|toot\w*|kharab|gir\w*|padl\w*|geli|gela|latak\w*|khule?i?|ganda|gandi|jam|tumb\w*|gayab|chori|pareshan\w*|tras|dikkat|khadd\w*|gaddh\w*|der|marto|marta)\b|"
    r"नाही|नाहीत|नहीं|नही|मत |बंद|तुट|टूट|फुट|फूट|गिर|पडल|पडून|खराब|बिघड|बिगड़|त्रास|परेशान|दिक्कत|अडचण|घाण|गंद|चोरी|उशीर|देर|भीती|डर|धोक|खतर|चाव|काट|हल्ला|आजार|बीमार|जखमी|घायल|उघड|खुल|लटक|लोंब|जाम|तुंब|साच|जमा|गायब|कमी|कम |वास|बदबू|दुर्गंध|जाळ|जला|मोकाट|आवारा|वाढल|मारतो", _I)
HAZARD = re.compile(r"\b(manhole|gas leak|building (is )?(about to )?collaps\w*|wall (is )?(about to )?(fall|collaps)\w*|transformer.{0,30}(spark|fire|burst|blast)|electric pole.{0,20}(fall|lean|bent)|(building|wall|bridge)\b[^.]{0,40}\b(dangerous|unsafe)|open pit|transformer is damaged)|(इमारत|दीवार|भिंत|पूल|पुल)[^।.]{0,40}(खतरनाक|धोकादायक)|(खंभा|खांब)[^।.]{0,20}(गिर सकता|पडू शकतो)|मॅनहोल|मैनहोल|गॅस गळती|गैस रिसाव", _I)
# Somebody is in danger now. Broad on purpose: a false alarm costs one helpline message.
EMERGENCY = re.compile(
    r"\b(got (a|an) (electric )?shock|electrocut\w*|was shocked|(house|shop|hut|building|field) (is )?on fire|(on|caught) fire|aag lag\w*|is trapped|are trapped|(some(one|body)|person|man|woman|child|boy|girl|people|kid) (is|are|was|were|has been|have been|got) (badly |seriously )?(hurt|injured|bleeding|unconscious|dying|shocked|stuck|drowning)|"
    r"(getting|gets|receiving) (an? )?(electric )?shocks?|shock (laga|lagla|basla)|current (laga|lagla)|bleeding|unconscious|drowning|save (us|me)|bachao|vachva|in danger|dying)\b|"
    r"आग लाग|आग लग|शॉक बसला|शॉक लागला|करंट लगा|करंट लग गया|बेशुद्ध|बेहोश|बुडत|डूब रह|अडकल|फंस गय|फँस गय|रक्तस्त्राव|वाचवा|बचाओ|जीव धोक्यात|जान खतरे", _I)

# ---------------------------------------------------------------- small talk, commands
_YES = re.compile(r"^\W*((yes|yeah|yep|yup|ok|okay|sure|correct|right|true|haa?n|ho+|hoy|ji|bilkul|barobar|sahi|thik|theek|y|हो+|होय|हाँ|हां|हा|जी|बरोबर|सही|ठीक|खरे)(\s+(please|it is|there is|they are|sir|hai|ahe|aahe|है|आहे|ji|जी|that is right|right|correct|haan|हाँ|हां|हो))*)\W*$", _I)
_NO = re.compile(r"^\W*((no|nope|nah|not now|not really|no one|nobody|none|nahi+|nahin|nhi|nai|nako|na|n|नाही|नाहीत|नहीं|नही|ना|नको|कोणी नाही|कोणीही नाही|कोई नहीं|koni nahi|koi nahi)(\s+(it is not|there is not|one|not|sir|hai|ahe|aahe|है|आहे|thanks|thank you|danger|in danger|is in danger|right now|now|at the moment|immediate danger|सध्या|अभी|abhi|sadhya|कोणी|धोक्यात|धोका|खतरा|खतरे में|dhoka|khatra|कोई|koi))*)\W*$", _I)
_DUNNO = re.compile(r"\b(don'?t know|do not know|not sure|no idea|pata nahi|mahit nahi|maahit nahi|malum nahi)\b|माहीत नाही|माहित नाही|पता नहीं|मालूम नहीं|ठाऊक नाही", _I)
_GREET = re.compile(r"^\W*((hi+|hello+|hey+|hii+|namaste|namaskar|namaskaar|good (morning|afternoon|evening)|ram ram|jai (bhim|hind|maharashtra|shri ram)|salaam|salam|नमस्कार|नमस्ते|राम राम|जय भीम|जय महाराष्ट्र|हाय|हॅलो|हेलो)[\s,!.]*(sir|madam|ji|saheb|there|all|friend|sahab|सर|मॅडम|मैडम|साहेब|जी|साहब)?)[\s,!.:]*", _I)
_THANKS = re.compile(r"\b(thank(s| you)|thanku|thx|dhanyava+d|dhanyawa+d|shukriya|abhari|aabhari)\b|धन्यवाद|आभारी|शुक्रिया", _I)
_CANCEL = re.compile(r"\b(cancel|discard|withdraw|delete|radd|forget)\b.{0,25}\b(complaint|draft|it|this|that|everything|takrar|shikayat|request)\b|\b(takrar|shikayat|complaint)\b.{0,20}\b(cancel|radd|nako|nahi karni|mage gh\w*|wapas)\b|"
                     r"^\W*(cancel|stop|quit|exit|leave it|never ?mind|nako|rahu ?de|rehne do|रद्द करा|रद्द करो|रद्द करें|रद्द|राहू द्या|राहू दे|रहने दो|नको आहे)\W*$|(तक्रार|शिकायत).{0,15}(रद्द|मागे घ्या|मागे घे|वापस ले|नको|नहीं करनी)", _I)
_RESTART = re.compile(r"\b(start (over|again|afresh)|(new|another|different|second) (complaint|problem|issue)|(navin|nayi|dusri) (takrar|shikayat))\b|नवीन तक्रार|नवी तक्रार|दुसरी तक्रार|नई शिकायत|दूसरी शिकायत|पुन्हा सुरुवात|फिर से शुरू", _I)
_STATUS = re.compile(r"\b(status|track|progress)\b.{0,25}\b(complaint|case|grievance|takrar|shikayat|it)\b|\b(complaint|case|takrar|shikayat)\b.{0,25}\b(status|progress|kahan|kuthe|kay jhale|kya hua)\b|"
                     r"\b(check|see|know about|where is|what happened to|find) (the |to )?(my|on my) (old |previous |last )?(complaint|case|grievance)|(तक्रार|शिकायत).{0,20}(कुठे|कहाँ|कहां|स्थिती|स्थिति|काय झाले|क्या हुआ)|(स्थिती|स्थिति).{0,15}(तक्रार|शिकायत|सांगा|बताओ|बताइए)", _I)
_WHO = re.compile(r"\b(who are you|what are you|what can you do|what is this|what do you do|your name|are you (a )?(human|robot|bot|real|person)|how (do|can|to) (i |we )?(file|register|make|use|complain)|how does this work|help me understand|"
                  r"(aap|tum) ka?un|tumhi kon|tu kon|kaise (karu|kare)|kashi karaychi)\b|तुम्ही कोण|तू कोण|आप कौन|तुम कौन|तुमचे नाव|आपका नाम|कशी (नोंदवायची|करायची)|कैसे (करें|करूं|दर्ज)", _I)
_QUESTION = re.compile(r"^\W*(what|who|when|why|how|where|which|whose|is|are|can|could|do|does|did|will|would|tell me|kya|kaun|kab|kyu+n?|kaise|kahan|kon|kay|ka|kadhi|kasa|kase|kuthe|क्या|कौन|कब|क्यों|कैसे|कहाँ|कोण|काय|केव्हा|कधी|का|कसे|कुठे)\b.*\?|"
                       r"^\W*(what|who|when|why|how|which) (is|are|was|were|do|does|did|many|much|to)\b|\?\s*$", _I)
_LANG = [("mr", re.compile(r"\b(in|speak|use|talk) marathi\b|\bmarathi\w* (bola|madhe|please|mein|language)|मराठीत|मराठी मध्ये|मराठी में", _I)),
         ("hi", re.compile(r"\b(in|speak|use|talk) hindi\b|\bhindi (mein|me|madhe|please|language)|हिंदी में|हिन्दी में|हिंदीत", _I)),
         ("en", re.compile(r"\b(in|speak|use|talk) english\b|\benglish (mein|me|madhe|please|language)|इंग्रजीत|इंग्रजी मध्ये|अंग्रेजी में|अंग्रेज़ी में", _I))]
_CORRECT = re.compile(r"\b(sorry|actually|i mean|i meant|i mean to say|not (?!work|com|been|collect|clean|get|receiv|avail|there)\w+[, ]+(but|it is|it's|in)|by mistake|wrong (place|area|village|location|address)|correction|instead|change (it|the|to|place|location)|galti|chukun|chukla)\b|"
                      r"माफ करा|चुकून|चुकले|चूक झाली|बदला|म्हणजे|गलती|माफ कीजिए|मेरा मतलब|सॉरी|^\W*(no|नाही|नहीं|nahi)\s*[,.]\s*\S", _I)
_NEGATED = re.compile(rf"\bnot (?:in |at |near |from )?([A-Z]?[a-z]{{3,}})\b|([{DEV}]{{3,}})(?:त|मध्ये| में)?\s+(?:नाही|नहीं)\s*,|\b([A-Za-z]{{4,}})\s+(?:nahi|nahin)\s*,", 0)
_OTHER = re.compile(r"^\W*(other|something else|dusra|dusre|itar|इतर|अन्य|कुछ और|दुसरे काही|वेगळे)\W*$", _I)


@dataclass
class Reading:
    kind: str  # gibberish greeting thanks who question status cancel restart language yes no dunno other content offtopic
    text: str  # without greeting, junk words
    junk: bool = False
    place: Place = field(default_factory=Place)
    duration: str | None = None
    days: int | None = None
    duration_only: bool = False
    topic: str | None = None
    kinds: tuple[str, ...] = ()
    specific: bool = False  # says what is wrong
    grievance: bool = False  # about a public problem at all
    correction: bool = False
    emergency: bool = False
    hazard: bool = False
    content: int = 0  # words that carry meaning
    lang: str | None = None  # the citizen asked for this language


def topic_of(text: str, found: list[str] | None = None) -> str | None:
    if re.search(r"\bman ?holes?\b|मॅनहोल|मैनहोल", text, _I):
        return "drain"  # even when it is "on the road"
    if tank_overflows(text):
        return "water"  # "overflowing" alone would mean the dustbin
    found = concepts_in(text) if found is None else found
    for t in TOPICS:
        if any(c in found for c in t.concepts):
            return t.id
    if re.search(r"\b(wires?|cables?|taar)\b|(?<![ऀ-ॿ])तार", text, _I):
        return "wire"
    return next((t.id for t in TOPICS if t.pattern and t.pattern.search(text)), None)


def kinds_in(topic: str | None, text: str) -> tuple[str, ...]:
    out = tuple(k.id for k in TOPIC[topic].kinds if k.pattern.search(f" {text} ")) if topic in TOPIC else ()
    if topic == "water" and tank_overflows(text):
        out = tuple(dict.fromkeys(("tank", *out, "leak")))
    return tuple(k for k in out if k != "hanging") if "fallen" in out else out  # "नीचे गिरा" is fallen, not hanging


def read(text: str, localities: list[str], *, expected: str | None = None, topic: str | None = None, names: tuple[str, ...] = ()) -> Reading:
    """expected = what was asked last (problem, danger, location, taluka, ...); topic = what the draft is about so far;
    names = category names of the active policy, so a category added by an update is recognised by its own words."""
    raw = " ".join((text or "").split())
    if _YES.match(raw) and expected:
        return Reading("yes", raw)
    if _NO.match(raw) and expected:
        return Reading("no", raw)
    if is_gibberish(raw):
        return Reading("gibberish", "", junk=True)
    clean = drop_junk(raw)
    junk = clean != raw and any(junk_word(w) for w in words_of(raw))
    body = clean
    while (m := _GREET.match(body)) and m.group(0).strip():
        body = body[m.end():]
    greeted = body != clean
    if greeted and not words_of(body):
        return Reading("greeting", "")

    found = concepts_in(body)
    own = topic_of(body, found)
    place = find_place(body, localities, expected=expected in ("location", "taluka"))
    dur, days, rest = find_duration(body)
    emergency = bool(EMERGENCY.search(body))
    # what is left when places, time and filler are taken away
    bare = _strip(rest, place.landmark, place.outside_words, *(n for x in (place.locality, *place.talukas) if x for n in _surface(rest, x)))
    meaning = [w for w in words_of(bare) if not w.isdigit() and w.lower() not in VAGUE and w.lower() not in _PLACE_FILLER and w.lower() not in {"near", "since", "last", "जवळ", "पास", "पासून", "से"}]
    kinds = kinds_in(own or topic, bare)
    own_words = set(re.findall(r"[a-z]{3,}", body.lower()))
    by_name = any(len(ws := set(re.findall(r"[a-z]{3,}", n.lower()))) >= 2 and ws <= own_words for n in names)
    cue = bool(_CUE.search(_strip(rest, *(n for x in (place.locality, *place.talukas) if x for n in _surface(rest, x))) + " "))
    defect = bool(set(concepts_in(bare)) & _DEFECT)
    subject = own is not None or by_name
    place_answer = expected in ("location", "taluka") and bool(place) and not (kinds and own) and not (defect and own)
    specific = not place_answer and (defect or by_name or bool(expected == "problem" and kinds) or emergency or bool(own and kinds) or (cue and (subject or len(meaning) >= 3)) or (subject and len(meaning) >= 5))
    if own == "power" and kinds == ("wire",):
        specific, own, kinds = False, "wire", ()
    grievance = specific or subject

    r = Reading("content", body, junk, place, dur, days, False, own, kinds, specific, grievance, bool(_CORRECT.search(body)), emergency,
                bool(HAZARD.search(body)) or any(k.hazard for t in [TOPIC.get(own or topic)] if t for k in t.kinds if k.id in kinds), len(meaning))
    r.duration_only = bool(dur) and not place and not grievance and len(meaning) <= 1
    if r.emergency:
        return r

    asked_lang = next((code for code, pat in _LANG if pat.search(body)), None)
    if asked_lang and not specific:
        r.kind, r.lang = "language", asked_lang
    elif _OTHER.match(body):
        r.kind = "other"
    elif _CANCEL.search(body) and len(words_of(body)) <= 12:
        r.kind = "cancel"
    elif _RESTART.search(body) and not specific:
        r.kind = "restart"
    elif _STATUS.search(body) and not defect:
        r.kind = "status"
    elif _DUNNO.search(body) and not specific or (_DUNNO.search(body) and expected):
        r.kind = "dunno"
    elif _THANKS.search(body) and not grievance and not (expected and place):
        r.kind = "thanks"
    elif _WHO.search(body) and not specific:
        r.kind = "who"
    elif _OFF_TOPIC.search(body) and not grievance:
        r.kind = "offtopic"
    elif _QUESTION.search(body) and not specific and not subject and not (expected and place):
        r.kind = "question"
    elif greeted and not meaning and not grievance and not place and not dur:
        r.kind = "greeting"
    if m := _NEGATED.search(body):  # "not Itwara, Vazirabad": the negated name is not the answer
        name = next(g for g in m.groups() if g)
        if (find_taluka_in_text(name) or find_locality_in_text(name, localities)) and r.kind in ("content", "cancel"):
            without = find_place(body.replace(m.group(0), " "), localities, expected=True)
            if without:
                r.place, r.correction, r.kind, r.specific = without, True, "content", False
    return r
