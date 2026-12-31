"""Taluka names, spelling normalisation and approximate map coordinates.

Coordinates are approximate taluka centres, for the hotspot map only. They are not used
for any decision. Locality aliases fix spelling variants found in the data
(the history has both "Vazirabad" and "Wazirabad" in Nanded).
"""

import re

TALUKA_COORDS: dict[str, tuple[float, float]] = {
    "Nanded": (19.15, 77.31), "Ardhapur": (19.28, 77.38), "Mudkhed": (19.15, 77.51),
    "Bhokar": (19.21, 77.67), "Biloli": (18.78, 77.73), "Degloor": (18.55, 77.58),
    "Kandhar": (18.87, 77.20), "Loha": (18.95, 77.12), "Naigaon": (18.95, 77.55),
    "Hadgaon": (19.50, 77.66), "Kinwat": (19.62, 78.20), "Mahur": (19.82, 77.93),
    "Dharmabad": (18.90, 77.85), "Umri": (19.03, 77.65), "Himayatnagar": (19.43, 77.87),
    "Mukhed": (18.70, 77.37),
}

TALUKA_ALIASES = {"degulur": "Degloor", "naigaon bazar": "Naigaon", "nanded city": "Nanded",
                  "नांदेड": "Nanded", "किनवट": "Kinwat", "लोहा": "Loha", "भोकर": "Bhokar",
                  "हदगाव": "Hadgaon", "माहूर": "Mahur", "मुखेड": "Mukhed", "देगलूर": "Degloor",
                  "बिलोली": "Biloli", "कंधार": "Kandhar", "उमरी": "Umri", "धर्माबाद": "Dharmabad",
                  "अर्धापूर": "Ardhapur", "मुदखेड": "Mudkhed", "नायगाव": "Naigaon",
                  "हिमायतनगर": "Himayatnagar",
                  # common Hindi spellings
                  "नायगांव": "Naigaon", "अर्धापुर": "Ardhapur", "हदगांव": "Hadgaon", "देगलुर": "Degloor",
                  "धरमाबाद": "Dharmabad", "मुखेड़": "Mukhed", "कन्धार": "Kandhar"}

LOCALITY_ALIASES = {"wazirabad": "Vazirabad", "वजीराबाद": "Vazirabad", "cidco": "CIDCO"}

_TALUKA_LOWER = {t.lower(): t for t in TALUKA_COORDS}


_SUFFIXES = re.compile(r"\b(town|city|taluka|taluk|tq|tal|district|dist|village|gaon)\b\.?|शहर|तालुका|तालुक्यात|गाव", re.IGNORECASE)


def normalize_taluka(name: str | None) -> str | None:
    """'Mukhed Town', 'mukhed taluka', 'मुखेड शहर' -> 'Mukhed'. Unknown names are returned as given."""
    if not name:
        return None
    raw = name.strip()
    for candidate in (raw, _SUFFIXES.sub(" ", raw)):
        key = " ".join(candidate.split()).lower()
        hit = _TALUKA_LOWER.get(key) or TALUKA_ALIASES.get(key) or TALUKA_ALIASES.get(" ".join(candidate.split()))
        if hit:
            return hit
    return find_taluka_in_text(raw) or raw


def find_taluka_in_text(text: str | None) -> str | None:
    """Code-level fallback when the LLM gave no taluka (or failed): look for a taluka name in the
    complaint itself (English or Devanagari). Returns the first match, or None."""
    if not text:
        return None
    low = text.lower()
    for t in TALUKA_COORDS:  # whole-word English match ("Loha" must not match "Lohar")
        if re.search(rf"\b{re.escape(t.lower())}\b", low):
            return t
    for alias, t in TALUKA_ALIASES.items():
        if not alias.isascii() and alias in text:  # Devanagari: suffixes attach directly (मुखेडच्या)
            return t
    return None


def normalize_locality(name: str | None) -> str | None:
    if not name:
        return None
    s = name.strip()
    return LOCALITY_ALIASES.get(s.lower()) or LOCALITY_ALIASES.get(s) or s


# Rough Devanagari -> Latin, only to compare place names ("तरोडा" ~ "Taroda", "इतवारा" ~ "Itwara").
_DEV = dict(zip("कखगघचछजझटठडढणतथदधनपफबभमयरलवशषसहळ",
                "k kh g gh ch ch j j t th d d n t th d d n p f b b m y r l v s s s h l".split()))
_DEV_VOWEL = {"ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "e", "ो": "o", "ौ": "o", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
              "ए": "e", "ऐ": "e", "ओ": "o", "औ": "o", "ं": "n", "ँ": "n"}


def _sound(word: str) -> str:
    """Comparable sound of a word: Latin letters without 'a', doubled letters or w/v, sh/s, bh/b differences."""
    s = "".join(_DEV.get(ch, _DEV_VOWEL.get(ch, "" if "\u0900" <= ch <= "\u097f" else ch)) for ch in word.lower())
    for a, b in (("sh", "s"), ("bh", "b"), ("dh", "d"), ("jh", "j"), ("w", "v"), ("oo", "u"), ("ee", "i"), ("ph", "f"), ("m", "n")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z]", "", s).replace("a", "")
    return re.sub(r"(.)\1+", r"\1", s)


def find_locality_in_text(text: str | None, localities: list[str]) -> str | None:
    """Code-level fallback when no locality was extracted: a known locality named in the complaint (any script)."""
    if not text:
        return None
    low = text.lower()
    for alias, loc in LOCALITY_ALIASES.items():
        if (alias.isascii() and re.search(rf"\b{re.escape(alias)}\b", low)) or (not alias.isascii() and alias in text):
            return loc
    names = sorted(set(localities), key=len, reverse=True)
    for loc in names:
        if re.search(rf"\b{re.escape(loc.lower())}\b", low):
            return normalize_locality(loc)
    words = [w for w in re.findall(r"[\u0900-\u097f]+", text) if len(w) >= 3]
    single = {_sound(w) for w in words if w not in TALUKA_ALIASES}
    pairs = {_sound(a) + " " + _sound(b) for a, b in zip(words, words[1:])}
    for loc in names:
        key = " ".join(_sound(p) for p in loc.split())
        if len(key.replace(" ", "")) >= 4 and (key in pairs if " " in key else key in single):
            return normalize_locality(loc)
    return None


def coords_for(taluka: str | None) -> tuple[float, float] | None:
    return TALUKA_COORDS.get(taluka) if taluka else None


# ---------- landmarks: "near the school", "शाळेजवळ", "मंदिर के पास", "mandir ke paas" ----------
_I = re.IGNORECASE
DEV = "\u0900-\u097f"
_NEAR = re.compile(r"\b(near|behind|opposite|beside|next to|in front of|outside|close to|by the)\s+((?:the |a |an |our |my )?[^,.;!?।\n]{3,60})", _I)
_CUT = re.compile(r"\s+(?:in|at|is|are|was|were|has|have|had|for|since|and|on|from|which|that|but|because|last|every|it|there|with|does|do|did|not|been)\b.*$", _I)
_NEAR_DEV = re.compile(rf"((?:[{DEV}]+\s+){{1,2}}(?:के|की)\s+(?:पास|सामने|पीछे|बगल में|नज़दीक|नजदीक)|(?:[{DEV}]+\s+)?[{DEV}]{{2,}}(?:जवळच्या|जवळ|समोर|शेजारी|मागे|पाशी)(?![{DEV}])|(?:[{DEV}]+\s+){{1,2}}(?:जवळ|समोर|शेजारी)(?![{DEV}]))")
_NEAR_ROMAN = re.compile(r"\b((?:[a-z]+\s+){1,2}(?:ke (?:paas|pass|samne|peeche|piche)|javal|jawal|samor|shejari))\b", _I)


def without_landmark(text: str) -> str:
    """The text without "near the ration shop": a landmark says where, not what the complaint is about."""
    out = _NEAR.sub(lambda m: " " + m.group(2)[len(_CUT.sub("", m.group(2))):], text)
    return _NEAR_ROMAN.sub(" ", _NEAR_DEV.sub(" ", out))
