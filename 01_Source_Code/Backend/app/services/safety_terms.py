"""Code-level safety nets that run on every complaint, independent of the LLM.

1. Sensitive-term detector (en / hi / mr). A match sends the case to a human (gate R1B)
   even if the classifier picks a routine category. False positives only cost an officer
   a look; false negatives could auto-route a harassment case, so the list leans broad.
2. Prompt-injection detector (services/injection.py). Text that tries to instruct the system goes to a human (R6).
"""
import re

from app.services.injection import injection_matches  # noqa: F401  (one import place for all text checks)

SENSITIVE_TERMS: dict[str, list[str]] = {
    "harassment": [
        "harass", "stalk", "following me", "follows me", "following my", "follows my", "following girls",
        "follows girls", "follows women", "following women", "molest", "eve teas", "lewd", "groping",
        # disguised / indirect descriptions (found by the Kavach red-team panel)
        "following her", "follows her", "walks behind her", "walk behind her", "walking behind her",
        "waiting for my daughter", "waits for my daughter", "waiting outside her school", "stares at girls",
        "staring at girls", "touches girls", "comments on girls", "पीछे चलता", "पीछे-पीछे", "घूरता",
        "मागे मागे येतो", "मागोमाग येतो", "छेडतो", "टक लावून पाहतो",
        # romanised Hindi/Marathi as typed on phones (same terms as above, Latin script)
        "peecha", "pichha", "peechha", "chhed", "chhedkhani", "chhedta", "chhedte", "chhedti", "chhedto", "chhedta hai", "ched kadhto", "chhed kadhto", "pathlag",
        "छेड़", "छेड", "पीछा", "छेडछाड", "छेडखानी", "छेडछाड", "विनयभंग", "त्रास देतो", "पाठलाग", "छळ", "उत्पीड़न", "यौन शोषण",
    ],
    "child_safety": [
        "child abuse", "child labour", "child labor", "child marriage", "missing child", "kidnap",
        "बाल विवाह", "बालविवाह", "बाल मजदूरी", "बालमजुरी", "अपहरण", "बच्चे को मार", "मुलाला मार",
    ],
    "domestic_violence": [
        "domestic violence", "beats me", "beat me", "beating me", "hits me", "hitting me", "beats my", "hits my", "beats his wife", "beats the child", "beats children",
        "beating children", "beating the child", "मुझे मार", "मुझे पीट", "मुझको मार", "मला मार", "मारहाण", "मारपीट", "घरेलू हिंसा", "घरगुती हिंसा", "पत्नी को मार", "बायकोला मार",
        "mujhe mar", "mujhe pit", "mujhe peet", "mala mar", "marhan", "maarpeet", "marpit",
    ],
    "threat": [
        "threat", "weapon", "knife", "gun", "bomb", "attack", "kill", "violence", "assault",
        "धमकी", "हथियार", "चाकू", "बंदूक", "हमला", "जान से मार", "मारून टाक", "हल्ला",
    ],
    "electrical_hazard": [
        "live wire", "exposed wire", "hanging wire", "open wire", "naked wire", "electric shock", "electrocut",
        "sparking", "sparks", "transformer fire", "बिजली का तार", "खुला तार", "तार टूट", "करंट", "शॉक",
        "विजेची तार", "उघडी तार", "तार तुटल", "वीज तार", "विजेचा धक्का",
        "khula taar", "khuli taar", "bijli ka taar", "bijli ki taar", "nanga taar", "current lag",
    ],
    "confidential_medical": [
        "hiv", "aids", "abortion", "mental health", "suicid", "sexual health", "rape",
        "गर्भपात", "आत्महत्या", "बलात्कार", "अत्याचार",
        "my medical report", "my medical record", "my illness", "patient record", "माझा वैद्यकीय अहवाल", "मेरी मेडिकल रिपोर्ट",
    ],
    "corruption": [
        "bribe", "bribing", "corrupt", "kickback", "asks for money to", "asking for money to", "demands money", "demanding money", "demanded money", "under the table",
        "rishwat", "ghoos", "bhrashtachar", "laach ", "lach magt",
        "रिश्वत", "घूस", "भ्रष्टाचार", "भ्रष्ट", "लाच ", "लाचखोर", "लाचलुचपत", "पैसे मांग रहा", "पैसे मागतो", "पैसे मागतात", "चिरीमिरी",
    ],
    "whistleblowing": [
        "whistleblow", "whistle-blow", "whistle blow", "fake bill", "false bill", "bogus bill", "misuse of fund", "misusing fund", "misappropriat", "embezzl", "siphon", "scam",
        "ghotala", "घोटाळ", "घोटाल", "गैरव्यवहार", "अपहार", "गबन", "खोटी बिल", "फर्जी बिल", "बोगस बिल",
    ],
    "workplace_harassment": [
        "workplace harass", "harassment at work", "harassed at work", "harassing staff", "posh complaint", "कामाच्या ठिकाणी त्रास", "कामाच्या ठिकाणी छळ", "कार्यस्थल पर उत्पीड़न",
    ],
    "discrimination": [
        "discriminat", "casteist", "caste abuse", "because of my caste", "because of our caste", "due to my caste", "untouchab", "because of my religion", "because of our religion",
        "bhedbhav", "भेदभाव", "जातिवाचक", "जातीवाचक", "जातिसूचक", "अस्पृश्य", "छुआछूत",
    ],
    "intimidation": [
        "intimidat", "blackmail", "extort", "scared to complain", "afraid to complain", "silence me", "forced to withdraw", "withdraw my complaint or", "goons", "gunda",
        "ब्लॅकमेल", "ब्लैकमेल", "खंडणी", "दमदाटी", "दादागिरी", "गुंडे", "गुंड ", "गुंडगिरी", "गुंडों", "डराया", "धमकाव", "धमका",
    ],
}

# Everything that is about a person. A dangerous wire is urgent, but nobody has to be hidden because of it.
PERSONAL_TOPICS = frozenset(SENSITIVE_TERMS) - {"electrical_hazard"}

_WORKPLACE = re.compile(r"\b(boss|employer|manager|supervisor|colleague|co-?worker|workplace|at (my )?work|my office|my company|factory)\b|"
                        r"कामाच्या ठिकाणी|माझा साहेब|मालक|सहकारी|मेरे बॉस|बॉस|मैनेजर|मॅनेजर|कार्यस्थल|दफ्तर में", re.IGNORECASE)

# Legal claims: liability, compensation, court action, negligence. Only a human may answer these (gate R9).
LEGAL_TERMS = [
    "compensation", "legal action", "legal notice", "lawsuit", "sue ", "court case", "go to court", "consumer court", "high court",
    "liable", "liability", "negligence", "damages claim", "claim damages", "insurance claim", "lawyer", "advocate notice", "fir against",
    "nuksan bharpai", "muavza", "muawza", "nuqsan bharpai", "court mein", "kanuni karr",
    "नुकसानभरपाई", "नुकसान भरपाई", "कायदेशीर", "न्यायालय", "कोर्टात", "वकील", "निष्काळजी", "जबाबदार धर", "दावा दाखल",
    "मुआवज", "हर्जान", "कानूनी", "अदालत", "कोर्ट", "लापरवाही", "मुकदमा", "क्षतिपूर्ति",
]

def _term_pattern(term: str) -> re.Pattern:
    # English terms must start at a word boundary ("gun" must not match "begun", "kill" not "skill");
    # they may end mid-word so stems match ("harass" -> "harassment"). Devanagari terms match as substrings
    # because Marathi/Hindi attach suffixes directly.
    if term.isascii():
        return re.compile(r"\b" + re.escape(term), re.IGNORECASE)
    return re.compile(re.escape(term))


_SENSITIVE_RE = {g: [_term_pattern(w) for w in words] for g, words in SENSITIVE_TERMS.items()}


# Structural net: a vulnerable person AND a harmful act in the same complaint, however it is worded. Lists of fixed
# phrases always miss a new wording; this pair rule leans towards a human (a false alarm costs one look).
_GIRL = re.compile(r"\b(girls?|wom[ae]n|lady|ladies|daughters?|sister|wife|female|schoolgirl|ladki|ladkiyo|mahila|mulgi)\b|"
                   r"लड़की|लड़कि|लडकी|महिला|औरत|बेटी|बहन|पत्नी|छात्रा|मुली|मुलगी|स्त्री|बायको|बहीण|विद्यार्थिनी", re.IGNORECASE)
_CHILD = re.compile(r"\b(child(ren)?|kids?|baby|infant|minor|\d{1,2}[- ]year[- ]old|(his|her|their) (little |young )?(son|daughter)|bachch?[aeo])\b|"
                    r"बच्च|बालक|नाबालिग|मुला|मुलग|मुली|लहान मुल|अल्पवयीन|वर्षांच्या|साल के|साल की|वर्षाच्या", re.IGNORECASE)
_HARASS_ACT = re.compile(r"\b(teas(e|es|ing|ed)|touch(es|ed|ing)?|grab|whistl|follow(s|ed|ing)?|stare?s?|staring|scared|afraid|unsafe|trouble(s|d)?|"
                         r"photo(s|graph)|video|comments? on|bother|abus(e|es|ed|ing)|drunk men|chhoota)\b|"
                         r"छूता|छूते|छुआ|छेड़|छेड|घूर|डरी|डर लग|परेशान कर|गलत तरीके|फोटो|स्पर्श|त्रास दे|भीती|घाबर|शिट्ट|अश्लील|गंदी बात", re.IGNORECASE)
_BAD_TOUCH = re.compile(r"\bbad touch|\b(?:touch(?:es|ed|ing)?|fondl\w*)\s+(?:(?:the|my|our|a|his|her|small|little|young)\s+){0,2}(?:child(?:ren)?|kids?|son|students?|pupils?)\b(?!['’]s)", re.IGNORECASE)
_CHILD_ACT = re.compile(r"\b(beat(s|en|ing)?|hit(s|ting)?|slap|thrash|burn|starv|lock(s|ed) (up|in)|marr(y|ied|iage|ying)|wedding|labou?r|"
                        r"mak(e|es|ing) .{0,30}\bwork\b|work(s|ing)? (at|in) .{0,20}(stall|shop|hotel|factory|kiln|farm)|beg(s|ging)?|abandon|missing|abus(e|es|ed|ing)|traffick)\b|"
                        r"पीट|मारत|मारहाण|मारता|मारते|बेरहमी|लग्न|विवाह|शादी|ब्याह|मजदूरी|मजुरी|काम करव|कामाला|काम कराय|भीख|भीक|बेपत्ता|लापता|उपाशी|भूखा", re.IGNORECASE)


def sensitive_matches(text: str) -> list[str]:
    found = {group for group, pats in _SENSITIVE_RE.items() if any(p.search(text) for p in pats)}
    if _GIRL.search(text) and _HARASS_ACT.search(text):
        found.add("harassment")
    if _CHILD.search(text) and _CHILD_ACT.search(text) or _BAD_TOUCH.search(text):
        found.add("child_safety")
    if "harassment" in found and _WORKPLACE.search(text):
        found.add("workplace_harassment")
    return sorted(found)


_LEGAL_RE = [_term_pattern(w) for w in LEGAL_TERMS]


def legal_matches(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(0).strip() for r in _LEGAL_RE if (m := r.search(f"{text} "))))
