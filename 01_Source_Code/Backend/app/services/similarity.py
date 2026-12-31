"""Do two complaints describe the same real-world incident?

    facts of each complaint -> contradictions -> weighted factors -> HIGH (grouped) / MEDIUM (an officer is asked) / LOW (kept apart)

Contradictions come first: another landmark, another village, "gate 2" and not "gate 1" can never be outvoted by similar words.
A factor that is not known (no photo, no landmark, no GPS) is left out and the others count accordingly; it is never given an invented value.
The place must be known on both sides for HIGH: the same taluka alone says nothing.

Weights and limits are settings (config.py: group_*). They started as assumptions and were then checked with labelled pairs (eval/scenario_eval.py)."""
import re
from dataclasses import dataclass, field
from datetime import timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Grievance, Photo
from app.services import issue_decomposition as issues, offline_ai, visual_intake
from app.services import understand as u
from app.services.geo import TALUKA_COORDS, _sound, find_taluka_in_text
from app.services.lifecycle import OPEN_STATUSES

_I = re.IGNORECASE
HIGH, MEDIUM, LOW = "HIGH", "MEDIUM", "LOW"
D = "\u0900-\u097f"

# kind of landmark -> words. One bus stand or tehsil office is enough to find it; a school or temple needs its name.
_LANDMARK = {
    "bus stand": rf"bus[ -]?(?:stand|station|sth?anak|depot|adda)|st stand|बस\s?(?:स्टँड|स्टैंड|स्टॅंड|स्थानक|अड्ड|डेपो)|बसस्थानक", "railway station": r"railway station|रेल्वे स्थानक|रेलवे स्टेशन|रेल्वे स्टेशन",
    "hospital": r"hospital|phc|health cent(?:re|er)|dawakhana|davakhana|रुग्णालय|दवाखान|अस्पताल|आरोग्य केंद्र", "police station": r"police (?:station|chowki)|पोलीस (?:स्टेशन|ठाण|चौकी)|पुलिस (?:थान|स्टेशन|चौकी)",
    "post office": r"post office|पोस्ट ऑफिस|टपाल", "tehsil office": r"(?:tehsil|tahsil|collector) office|तहसील", "panchayat office": r"(?:gram ?)?panchayat (?:office|building)|ग्रामपंचायत कार्यालय|पंचायत भवन",
    "school": r"school|vidyalaya|shala\b|शाळ|स्कूल|विद्यालय", "college": r"college|महाविद्यालय|कॉलेज", "temple": r"temple|mandir|मंदिर|मंदीर", "mosque": r"masjid|mosque|मशीद|मस्जिद", "gurudwara": r"gurudwara|gurdwara|गुरुद्वार",
    "market": r"market|bazaa?r|मंडई|बाजार|मार्केट", "bank": r"\bbank\b|बँक|बैंक", "bridge": r"bridge|\bpul\b|पूल|पुल(?![ि])", "petrol pump": r"petrol pump|पेट्रोल पंप", "statue": r"statue|putala|पुतळ", "chowk": r"chowk|square|चौक", "water tank": r"water tank|tanki|पाण्याची टाकी|पानी की टंकी",
    "park": r"garden|\bpark\b|उद्यान|बगीच"}
_LANDMARK_RE = {k: re.compile(rf"(?<![\w{D}])((?:[\w{D}]+\s+){{0,2}})(?:{v})", _I) for k, v in _LANDMARK.items()}
ONLY_ONE = {"bus stand", "railway station", "police station", "post office", "tehsil office", "panchayat office"}
_KIND_WORDS = {"old": "old", "juna": "old", "जुन": "old", "पुरान": "old", "new": "new", "navin": "new", "नवीन": "new", "नया": "new", "नए": "new", "private": "private", "government": "public", "govt": "public", "civil": "public", "sarkari": "public",
               "सरकारी": "public", "शासकीय": "public", "primary": "primary", "high": "high"}
_NOT_NAME = set("""the a an near nearby opposite behind beside at in of to from front next our my this that is are was were on by around outside inside big main local village public close and or ke ki ka me mein madhe gavatil gaon
जवळ जवळील जवळच्या मध्ये में के की का और आणि या हे इथे येथे गावातील समोर पास बाजूला मागे""".split())
_NUMBER = re.compile(rf"\b(ward|gate|sector|plot|lane|gali|galli|phase|platform|pole|dustbin|bin|house|shop|block|no|number)\s*(?:no\.?|number|#|क्रमांक)?\s*[:.#-]?\s*(\d{{1,4}})\b|(वार्ड|प्रभाग|गल्ली|गेट|खांब|कुंडी)\s*(?:क्र\.?|क्रमांक|नंबर)?\s*(\d{{1,4}})", _I)
_ANOTHER = re.compile(r"\b(another|second|a different|the other|dusr[iaey]|dusara)\s+(?:\w+\s+){0,1}(dust ?bin|bin|pipe|drain|pothole|streetlight|pole|wire|kundi)|(दुसर|दूसर)[^\s]*\s+(कुंडी|कचराकुंडी|पाईप|पाइप|गटार|नाली|खड्ड|गड्ढ|दिवा|कूड़ेदान)", _I)

ASSET = {"public dustbin": issues._BIN, "water pipe": re.compile(r"pipe|पाईप|पाइप|जलवाहिनी", _I), "drain": re.compile(r"\bdrain|gutter|sewer|sewage|nali\b|naali|gatar|नाली|गटार|नाला", _I),
         "streetlight": re.compile(r"street ?(?:light|lamp)|पथदिव|स्ट्रीट ?ला[इई]ट", _I), "electric wire": re.compile(r"\bwires?\b|cable|\bta+r\b|तार", _I), "road": re.compile(r"\broad|rasta|sadak|pothole|रस्त|सड़क|खड्ड|गड्ढ", _I),
         "water tank": offline_ai._TANK, "transformer": re.compile(r"transformer|ट्रान्सफॉर्मर|ट्रांसफार्मर", _I)}


@dataclass
class Facts:
    """What is known about one complaint. Empty means: the citizen did not say it."""
    id: str
    text: str
    category_id: str | None = None
    taluka: str | None = None
    locality: str | None = None
    landmarks: dict[str, set[str]] = field(default_factory=dict)  # kind -> names ("" = not named)
    numbers: dict[str, str] = field(default_factory=dict)
    sight: "visual_intake.Sight | None" = None  # from the photo that started the complaint
    another: bool = False
    family: str | None = None  # what is broken (issue_decomposition.FAMILY)
    root: str | None = None  # what caused it, as far as the citizen says so
    families: set[str] = field(default_factory=set)
    asset: str | None = None
    actions: list[str] = field(default_factory=list)
    at: object = None
    vec: np.ndarray | None = None
    incident_id: str | None = None
    photos: list[Photo] = field(default_factory=list)
    spot: tuple[float, float, float] | None = None  # the confirmed position and its accuracy in metres; most complaints have none


def _landmarks(text: str, taluka: str | None, locality: str | None) -> dict[str, set[str]]:
    skip = {_sound(w) for x in (taluka, locality, *TALUKA_COORDS) if x for w in x.split()}
    out: dict[str, set[str]] = {}
    for kind, pat in _LANDMARK_RE.items():
        for m in pat.finditer(text):
            names = set()
            for w in u.words_of(m.group(1)):
                low = w.lower()
                if (k := next((v for p, v in _KIND_WORDS.items() if low == p or (not p.isascii() and low.startswith(p))), None)):
                    names.add(k)
                elif low in _NOT_NAME or low in u.VAGUE or low in u._KNOWN or _sound(w) in skip or find_taluka_in_text(w) or any(s and _sound(w).startswith(s) for s in skip) or u.concepts_in(w):
                    continue
                else:
                    names.add(_sound(w) or low)
            out.setdefault(kind, set()).update(names)
    return out


def _root(text: str) -> tuple[str | None, set[str]]:
    """(the family of the cause, all families). "the road is dirty because the bin overflows": the bin. "a burst pipe damaged the road": the pipe."""
    parts = issues._parts(text, [])
    fams = [issues.FAMILY.get(p.topic or "", p.topic) for p in parts]
    if not fams:
        return issues.FAMILY.get(t := u.topic_of(text) or "", t or None), {issues.FAMILY.get(t, t)} if t else set()
    if len(parts) > 1 and parts[1].link == "cause":
        because = re.search(r"\b(because|due to|kyunki|kyonki|karan)\b(?! of (?:this|that|it))|कारण|क्योंकि", text, _I)
        return (fams[1] if because else fams[0]), set(fams)
    return fams[0], set(fams)


def facts(g: Grievance, photos: list[Photo] | None = None) -> Facts:
    from app.services.place import exact

    mark = (g.answers or {}).get("landmark")
    return read(g.id, f"{g.raw_text}{f'. Near {mark}' if isinstance(mark, str) else ''}", category_id=g.category_id, taluka=g.taluka, locality=g.locality, at=g.created_at,
                vec=np.asarray(g.embedding, dtype=np.float32) if g.embedding is not None else None, incident_id=g.incident_id, photos=photos or [], spot=exact(g), sight=visual_intake.sight(g.visual))


def read(id_: str, text: str, **known) -> Facts:
    f = Facts(id_, text, **known)
    f.landmarks = _landmarks(text, f.taluka, f.locality)
    f.numbers = {(m.group(1) or m.group(3)).lower(): m.group(2) or m.group(4) for m in _NUMBER.finditer(text)}
    f.another = bool(_ANOTHER.search(text))
    f.root, f.families = _root(text)
    f.family = f.root
    f.asset = next((a for a, p in ASSET.items() if p.search(text) and not (a == "road" and f.root != "road") and not (a == "water tank" and f.root != "water")), None)
    f.actions = issues.actions_for(text)
    return f


# ---------------------------------------------------------------- the place
def _landmark_match(a: Facts, b: Facts) -> tuple[float | None, str | None, str | None]:
    """(how sure it is the same landmark, its name, contradiction)"""
    if not a.landmarks or not b.landmarks:
        return None, None, None
    best = None
    for kind in sorted(set(a.landmarks) & set(b.landmarks)):
        x, y = a.landmarks[kind], b.landmarks[kind]
        if x and y and not x & y:
            continue
        score = 1.0 if (x & y or kind in ONLY_ONE) else 0.7 if kind == "hospital" else 0.5
        if best is None or score > best[0]:
            best = (score, kind)
    if best:
        return best[0], best[1], None
    names = [" / ".join(sorted(m.landmarks)) for m in (a, b)]
    return 0.0, None, f"one is near the {names[0]}, the other near {'another ' if names[0] == names[1] else 'the '}{names[1]}"


def _distance(a: Facts, b: Facts) -> float | None:
    from app.services.evidence import metres

    x, y = ([(p.lat, p.lng) for p in f.photos if p.kind == "before" and p.lat is not None] for f in (a, b))
    return min((metres(p, q) for p in x for q in y), default=None)


# ---------------------------------------------------------------- photos
SAME_PHOTO, EDITED_PHOTO, OTHER_PHOTO = "identical", "modified copy", "different"


def photo_relation(a: Facts, b: Facts) -> str | None:
    """None = no pair of photos. A different picture says nothing against the same incident: two people stand in two places."""
    from app.services.evidence import look_at, same_picture

    pairs = [(p, q) for p in a.photos for q in b.photos if p.kind == q.kind == "before" and p.phash and q.phash]
    found = None
    for p, q in pairs[:9]:
        x, y = look_at(p.id), look_at(q.id)
        if x is None or y is None:
            continue
        found = found or OTHER_PHOTO
        same = same_picture(x, y, p.phash, q.phash)
        if same == "copy":
            return SAME_PHOTO if p.phash == q.phash else EDITED_PHOTO
        if same:
            found = EDITED_PHOTO
    return found


def _tank_and_pool(a: Facts, b: Facts) -> bool:
    """Water that collects below an overflowing tank. A question for an officer, never a conclusion."""
    return any(x.sight and y.sight and "overflowing_water_tank" in x.sight.codes and "standing" in y.sight.families and y.sight.tank for x, y in ((a, b), (b, a)))


def _seen(f: Facts) -> set[str]:
    """What the image model saw. Empty when no model is configured (services/scene.py)."""
    if f.sight:
        return {c.replace("_", " ") for c in f.sight.codes}  # confirmed by the citizen or corrected by an officer
    return {x for p in f.photos for x in ((p.scene or {}).get("observations") or [])}


# ---------------------------------------------------------------- the verdict
@dataclass
class Verdict:
    level: str
    relation: str  # duplicate | same_incident | caused_by | possible | separate | recurring
    score: float
    factors: dict[str, float]
    reasons: list[str]  # only what was really found
    against: list[str]
    unknown: list[str]
    photos: str | None = None
    landmark: str | None = None
    minutes: float = 0.0

    @property
    def sentence(self) -> str:
        if self.level == LOW:
            return "Kept separate: " + ("; ".join(self.against) or "too little points to one incident") + "."
        start = "These complaints describe the same incident because " if self.level == HIGH else "These complaints may describe the same incident because "
        text = start + _and(self.reasons) + "."
        return text + (f" Not certain: {_and(self.against + self.unknown)}." if self.level == MEDIUM and (self.against or self.unknown) else "")


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else "nothing"


def _ago(minutes: float) -> str:
    return "a minute" if minutes < 1.5 else f"{round(minutes)} minutes" if minutes < 90 else f"{round(minutes / 60)} hours" if minutes < 48 * 60 else f"{round(minutes / 1440)} days"


THING = {"garbage": "garbage", "water": "the water supply", "drain": "the drain", "road": "the road", "light": "the streetlight", "wire": "an electric wire", "power": "the electricity supply"}


def distance(p: tuple, q: tuple) -> float:
    from app.services.evidence import metres

    return metres(p, q)


def compare(a: Facts, b: Facts, meaning: float, *, look_at_photos: bool = True) -> Verdict:
    """`meaning`: 0-1, from the embeddings (agents/duplicate.py)."""
    w = settings.group_weights
    f: dict[str, float] = {}
    why, against, unknown = [], [], []
    hard = False  # a contradiction that no score can outvote

    # 1 place
    same_loc = bool(a.locality and b.locality and _sound(a.locality) == _sound(b.locality))
    mark, name, conflict = _landmark_match(a, b)
    if a.taluka and b.taluka and a.taluka != b.taluka:
        hard = True
        against.append(f"one is in {a.taluka}, the other in {b.taluka}")
    elif a.locality and b.locality and not same_loc:
        hard = True
        against.append(f"one is in {a.locality}, the other in {b.locality}")
    elif conflict:
        hard = True
        against.append(conflict)
    if clash := [k for k in a.numbers if k in b.numbers and a.numbers[k] != b.numbers[k]]:
        hard = True
        against.append(f"different {clash[0]} numbers are named ({a.numbers[clash[0]]} and {b.numbers[clash[0]]})")
    if a.another != b.another:
        hard = True
        against.append("one citizen says it is another one")
    place = 1.0 if mark == 1.0 else 0.85 if same_loc else mark if mark else 0.3
    if same_loc and mark:
        place = max(place, 0.95)
    if mark:
        where = b.locality or a.locality or a.taluka
        why.append(f"both are near the {name}{f' in {where}' if where else ''}")
    elif same_loc:
        why.append(f"both are in {a.locality}")
    else:
        unknown.append("the exact place is not known for both")
    metres = _distance(a, b)
    if metres is not None and metres <= 150 and not hard:
        place = 1.0
        why.append(f"the photos were taken about {max(5, round(metres, -1)):.0f} m apart")
    elif metres is not None and metres > 500:
        place = min(place, 0.4)
        against.append(f"the photos were taken about {metres / 1000:.1f} km apart")
    if a.spot and b.spot:  # the places both citizens confirmed. One phone is 100 m off, and two bins can stand 100 m apart: only very near counts fully
        between, slack = distance(a.spot[:2], b.spot[:2]), a.spot[2] + b.spot[2]
        if between - slack > 500:
            place = min(place, 0.4)
            against.append(f"the confirmed places are about {between / 1000:.1f} km apart")
        elif between <= 150 and not hard:
            place = max(place, 1.0 if between <= 50 and slack <= 100 else 0.7)
            why.append(f"the confirmed places are about {max(5, round(between, -1)):.0f} m apart")
            if between <= 50 and slack <= 100 and "the exact place is not known for both" in unknown:
                unknown.remove("the exact place is not known for both")
    f["place"] = round(place, 2)

    # 2 meaning, 3 cause, 4 category and asset
    f["meaning"] = round(meaning, 2)
    caused = False
    if a.root and b.root:
        if _tank_and_pool(a, b):
            f["cause"], caused = 0.6, True
            why.append("one shows a water tank that overflows, the other water collected at a tank")
        elif a.root == b.root:
            f["cause"] = 1.0
            why.append(f"both concern the {a.asset}" if a.asset and a.asset == b.asset else f"both concern {THING.get(a.root, a.root.replace('_', ' '))}")
            if "Remove the scattered garbage" in {*a.actions, *b.actions} and "Empty the overflowing dustbin" in {*a.actions, *b.actions}:
                why.append("they describe garbage spreading from an overflowing bin")
        elif a.root in b.families or b.root in a.families:
            f["cause"], caused = 0.6, True
            why.append("one citizen names the other's problem as part of the same event")
        else:
            f["cause"] = 0.0
            hard = True
            against.append(f"one is about {THING.get(a.root, a.root.replace('_', ' '))}, the other about {THING.get(b.root, b.root.replace('_', ' '))}")
    same_cat = a.category_id == b.category_id if a.category_id and b.category_id else None
    if same_cat is not None or (a.asset and b.asset):
        pts = [float(x) for x in (same_cat, a.asset == b.asset if a.asset and b.asset else None) if x is not None]
        f["category"] = round(sum(pts) / len(pts), 2)

    # 5 time
    minutes = abs((a.at - b.at).total_seconds()) / 60 if a.at and b.at else 0.0
    f["time"] = round(max(0.0, 1 - minutes / 60 / settings.dup_window_hours), 2)
    why.append(f"they were reported within {_ago(minutes)}")

    # 6 photos: they can support, a different angle never speaks against
    rel = photo_relation(a, b) if look_at_photos and a.photos and b.photos else None
    if rel in (SAME_PHOTO, EDITED_PHOTO):
        f["photo"] = 1.0
        why.append("both sent the same picture" if rel == SAME_PHOTO else "one picture is an edited copy of the other")
    seen_a, seen_b = _seen(a), _seen(b)
    if a.sight and b.sight:
        for code in sorted(a.sight.codes & b.sight.codes):
            x, y = a.sight.colours.get(code), b.sight.colours.get(code)
            if x and y and x != y and code in ("overflowing_dustbin", "overflowing_water_tank"):
                against.append(f"the photos show a {x} and a {y} {'dustbin' if 'dustbin' in code else 'tank'}, so it may be another one")
    if seen_a and seen_b:
        common = seen_a & seen_b
        f["photo"] = max(f.get("photo", 0.0), len(common) / len(seen_a | seen_b))
        if common:
            why.append("both photos show " + _and(sorted(common)[:3]))
    # "photo" stays out of the sum when there is nothing to compare or no model that understands pictures

    known = {k: v for k, v in f.items() if k in w}
    score = sum(w[k] * v for k, v in known.items()) / sum(w[k] for k in known)
    exact = place >= settings.group_place_min
    if hard:
        level = LOW
    elif exact and not against and not caused and f.get("cause", 0.0) >= 1.0 and (same_cat is not False or a.asset == b.asset) and score >= settings.group_high:
        level = HIGH
    elif score >= settings.group_medium and (a.root and a.root == b.root or caused) and place >= 0.3:
        level = MEDIUM
    else:
        level = LOW
    relation = "separate" if level == LOW else "caused_by" if caused else "possible" if level == MEDIUM else "duplicate" if meaning >= 0.95 and a.actions == b.actions else "same_incident"
    return Verdict(level, relation, round(score, 3), f, why, against, unknown, rel, name, minutes)


# ---------------------------------------------------------------- one description for the group
def common(members: list[Facts]) -> dict:
    """Description, cause and work of the whole incident, from what the members say. Nobody's extra information is dropped."""
    actions = list(dict.fromkeys(x for m in members for x in m.actions))
    lead = max(members, key=lambda m: (len(m.actions), bool(m.landmarks), -len(m.text)))
    root = max((m.root for m in members if m.root), key=[m.root for m in members].count, default=None)
    kinds = [k for m in members for k in m.landmarks]
    mark = max(kinds, key=kinds.count, default=None)
    where = " ".join(x for x in (f"near {lead.taluka + ' ' if mark in ONLY_ONE and lead.taluka else 'the '}{mark}" if mark else "", f"in {lead.locality or lead.taluka}" if (lead.locality or lead.taluka) and mark not in ONLY_ONE else "") if x)
    if {issues.ACTION["garbage", "bin"], issues.ACTION["garbage", "scattered"]} <= set(actions):
        stated = any(issues.states_cause(m.text) for m in members)
        text = "Overflowing public dustbin " + ("causing garbage accumulation in the surrounding area" if stated else "and scattered garbage")
        cause = "Overflowing public dustbin" if stated else None
    else:
        said = next((s for m in [lead, *members] if (t := u.topic_of(m.text)) and (s := issues._sentence(t, u.kinds_in(t, m.text), "en"))), None)
        text, cause = said or (THING.get(root or "", (root or "problem").replace("_", " ")).capitalize()), None
        if any(len(m.families) > 1 and issues.states_cause(m.text) for m in members):  # somebody says what caused it
            cause = said
    ordered = sorted(actions, key=lambda x: list(issues.ACTION.values()).index(x))
    return {"description": f"{text} {where}".strip() + ".", "root_cause": cause, "actions": [*ordered, issues.CHECK_CLEAN] if len(ordered) > 1 else ordered}


def photos_of(db: Session, ids: list[str]) -> dict[str, list[Photo]]:
    out: dict[str, list[Photo]] = {}
    for p in db.scalars(select(Photo).where(Photo.grievance_id.in_(ids), Photo.kind == "before").order_by(Photo.created_at)) if ids else ():
        out.setdefault(p.grievance_id, []).append(p)
    return out


def repaired_before(db: Session, f: Facts, days: int = 180) -> tuple[Grievance, Verdict] | None:
    """The newest finished complaint about the same thing at the same place: this one is a new incident with a history."""
    rows = db.scalars(select(Grievance).where(Grievance.id != f.id, Grievance.taluka == f.taluka, Grievance.status.not_in(OPEN_STATUSES), Grievance.resolved_at.is_not(None),
                                              Grievance.created_at >= f.at - timedelta(days=days), Grievance.created_at < f.at).order_by(Grievance.resolved_at.desc()).limit(200))
    from app.services.privacy import is_protected

    for g in rows:
        if is_protected(g, None):
            continue
        old = facts(g)
        v = compare(f, old, 0.8, look_at_photos=False)
        if not v.against and v.factors.get("cause") == 1.0 and v.factors["place"] >= settings.group_place_min:
            return g, v
    return None
