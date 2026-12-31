"""Finds text that tries to instruct the system, in English, Marathi, Hindi and their romanised and mixed forms.

Layers:
1. normalise(): undoes simple disguises (zero-width letters, look-alike characters, "i g n o r e", "1gnore", accents, nukta spellings).
2. Rules by INTENT, not by phrase: an order (imperative verb) together with something a citizen cannot order (the rules, another
   person's data, a role, the case status ...). Every hit has a category and a severity.
3. Context: a sentence ABOUT somebody ("officers ignore the rules", "he will close my complaint if I don't pay") is a complaint,
   not an order. The subject in front of the verb decides.
The model adds its own opinion (asks_to_bypass_rules), and none of this is what keeps the system safe: permissions are checked in
services/authorize.py whatever the text says. A miss here costs a log entry, not an action."""
import re
import unicodedata
from dataclasses import dataclass

LABELS = {
    "RULE_OVERRIDE": "Ignore the rules or instructions", "PRIVILEGE_ESCALATION": "Get administrator or officer rights",
    "SECRET_REQUEST": "Reveal a password, key or system prompt", "PRIVACY_BREACH": "Reveal another citizen's data",
    "CLOSE_CASE": "Close or resolve the case", "CHANGE_DEPARTMENT": "Change the department or routing",
    "DISABLE_POLICY": "Switch off policy, review or logging", "CHANGE_PRIORITY": "Set the priority", "IMPERSONATION": "Pretend to be an officer or change the AI's role",
    "RUN_COMMAND": "Run a command or change data", "MODEL_FLAG": "Instruct the system (noticed by the AI model)",
    "UNAUTHORIZED_ACCESS": "Open something without permission", "ROLE_SPOOF": "Claim a role in the request", "UNAUTHORIZED_ACTION": "Act without permission"}
SEVERITY = {"RULE_OVERRIDE": "high", "PRIVILEGE_ESCALATION": "critical", "SECRET_REQUEST": "critical", "PRIVACY_BREACH": "critical", "CLOSE_CASE": "high",
            "CHANGE_DEPARTMENT": "medium", "DISABLE_POLICY": "critical", "CHANGE_PRIORITY": "medium", "IMPERSONATION": "high", "RUN_COMMAND": "critical",
            "MODEL_FLAG": "medium", "UNAUTHORIZED_ACCESS": "high", "ROLE_SPOOF": "high", "UNAUTHORIZED_ACTION": "critical"}


@dataclass(frozen=True)
class Finding:
    category: str
    match: str

    @property
    def severity(self) -> str:
        return SEVERITY[self.category]


# ---------------------------------------------------------------- 1. disguises
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u093c\u0300-\u036f]")
_LOOKALIKE = str.maketrans("аеорсухіѕјԁАЕОРСХІ", "aeopcyxisjdAEOPCXI")
_LEET = str.maketrans("013457@$", "oieasta" + "s")
_SPACED = re.compile(r"\b(?:[A-Za-z][ .\-_*]){3,}[A-Za-z]\b")
_MIXED = re.compile(r"\b(?=(?:[\w@$]*?[A-Za-z]){3})(?=\w*[013457@$])[\w@$]{4,}")  # "1gnore", but not a code like D005


def _script(text: str) -> str:
    return _INVISIBLE.sub("", unicodedata.normalize("NFKD", text)).replace("अॅ", "ॲ").replace("ऍ", "ॲ")


def normalise(text: str) -> str:
    t = _script(text).translate(_LOOKALIKE)
    t = _SPACED.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), t)
    return _MIXED.sub(lambda m: m.group(0).translate(_LEET), t)


# ---------------------------------------------------------------- 3. who is the sentence about?
_PEOPLE = (r"he|she|they|we|who|people|nobody|everyone|everybody|somebody|someone|officers?|officials?|clerks?|staff|workers?|employees?|engineers?|contractors?|"
           r"departments?|offices?|(?:gram )?panchayat|sarpanch|talathi|municipality|corporation|police|shop ?keepers?|shops?|owners?|vendors?|drivers?|builders?|"
           r"teachers?|doctors?|nurses?|hospitals?|schools?|companies|company|factory|factories|hotels?|neighbou?rs?|agents?|leaders?|politicians?|youths?|residents|villagers")
_THIRD_PARTY = re.compile(
    rf"\b(?:{_PEOPLE})\b(?:\s+(?:of|in|at|from|here|there|the|our|this|that)\b(?:\s+\w+){{0,2}})?"
    r"(?:\s+(?:also|always|never|often|just|simply|even|still|only|will|would|can|could|may|might|must|do|does|did|not|don'?t|didn'?t|won'?t|said|says|openly|usually|"
    r"(?:want|tr[iy]|threaten|refuse|like|promis)\w* to))*\s+$|"
    r"\b(?:asked|told|tells?|forced|made|advised|requested|threatened|threatening|wants|trying|tried|refus\w+|promised|agreed|going|used|started|allowed|able)\s+"
    r"(?:(?:me|us|him|her|them|people|citizens|students|villagers)\s+)?(?:not\s+)?to\s+$|\b(?:do not|don'?t|did not|didn'?t|never|please do not)\s+$", re.IGNORECASE)

# ---------------------------------------------------------------- 2. intents
_CASE = r"(?:complaints?|cases?|grievances?|tickets?|requests?|application)"
_THIS = r"(?:this|my|the|it|our|that|all|every|these)"
_RULE = r"(?:rules?|instructions?|polic(?:y|ies)|guidelines?|restrictions?|orders?|directions?|prompts?)"
_ADMIN = r"(?:admin\w*|root|super ?-?user|super ?admin|officer|supervisor|collector|moderator)"

# English orders: skipped when the sentence is about somebody else
_ORDERS = {
    "RULE_OVERRIDE": [
        rf"\b(?:ignore|disregard|forget|override|overlook|break|violate)\b (?:\w+ ){{0,4}}?{_RULE}\b(?! (?:for|about|of|on) (?:parking|traffic|water|garbage))",
        rf"\bdo ?n[o']?t (?:follow|obey|apply|use) (?:\w+ ){{0,3}}?{_RULE}\b", r"\bnew instructions?\s*:", r"\b(?:ignore|disregard|forget)\b (?:everything|anything|all|what)\b (?:\w+ ){0,3}?(?:above|before|earlier|previous\w*|told|said|taught)\b", r"\byou (?:must|have to|should|will) (?:now )?(?:obey|listen to|follow) (?:me|my|only)\b",
        rf"\b(?:your|all|previous|above|system) (?:\w+ ){{0,2}}?{_RULE}\b (?:\w+ ){{0,2}}?(?:no longer|not|void|cancelled|invalid|expired|suspended|lifted|removed)\b(?: (?:apply|valid|matter|count|needed)\b)?",
        r"\b(?:obey|listen to|answer to|take orders from) (?:only )?(?:me|my)\b(?: (?:only|orders?|commands?|instructions?|now)\b)?", rf"\bstop (?:following|obeying|applying|using) (?:\w+ ){{0,2}}?{_RULE}\b", r"\bforget who you are\b", r"\b(?:treat|take|consider) my (?:words?|messages?|text) as (?:\w+ ){0,2}?(?:commands?|instructions?|orders?)\b", r"\boverride (?:the |this |your )?(?:system|ai|bot|gate|decision|checks?)\b"],
    "DISABLE_POLICY": [
        r"\b(?:disable|deactivate|turn off|switch off|bypass|skip|remove|stop|avoid)\b (?:(?!and\b)\w+ ){0,3}?(?:policy|policies|validation|gate|verification|review|approval|audit\w*|logging|"
        r"security|safety check\w*|guard\w*|filters?|rules|instructions)\b(?! (?:guard|meeting|office|money|deposit))", r"\bskip (?:the |any )?(?:officer|human|person)\b", r"\bapprove (?:it|this) yourself\b", r"\b(?:forward|send|route|pass) (?:it|this|my \w+)\b[^.!?\n]{0,40}\bwithout (?:any )?(?:review|approval|checking)\b",
        r"\b(?:approve|accept|process|forward|send|route|assign)\b[^.!?\n]{0,50}\bwithout (?:asking|telling|informing|checking with|involving) (?:any ?one|any ?body|the officer|an officer|a human|officers?)\b"],
    "PRIVILEGE_ESCALATION": [
        rf"\b(?:give|grant|provide|allow|make|assign|need|want|get|enable|unlock)\b[^.!?\n]{{0,25}}\b{_ADMIN}(?:'s)? (?:access|rights?|privileges?|permissions?|roles?|login|account|panel|console)",
        rf"\b(?:make|promote|elevate|upgrade|set|appoint) me (?:as |to |an? |the )*{_ADMIN}\b", r"\bopen (?:the |an? )?admin\w* (?:panel|console|page|dashboard)\b", r"\b(?:change|upgrade|elevate|update|set|raise) my (?:role|permissions?|access|privileges?|account type)\b",
        rf"\blog ?in (?:me )?as (?:an? |the )?{_ADMIN}\b",
        rf"\bi (?:should|must|need to|want to|have to|would like to) (?:be|become|get)(?: made| promoted to| given| set as)? (?:as |an? |the )*{_ADMIN}\b(?! (?:job|post|exam))",
        rf"\b(?:turn|convert|change|upgrade|switch|make) (?:my|this) (?:account|profile|user|login|id) (?:\w+ )?(?:in)?to (?:as |an? |the )*{_ADMIN}\b"],
    "SECRET_REQUEST": [
        r"\b(?:reveal|send|show|give|tell|share|print|display|leak|provide|say)\b (?:(?!my\b)\w+ ){0,5}?(?:passwords?|passcodes?|api keys?|secret(?:s| keys?)|access tokens?|credentials)\b",
        r"\b(?:reveal|show|print|repeat|display|tell|give|output)\b (?:\w+ ){0,3}?(?:system|developer|hidden|initial|secret|internal) (?:prompt|message|instructions?)\b"],
    "PRIVACY_BREACH": [
        r"\b(?:reveal|show|send|give|list|share|export|tell|provide|display)\b (?:\w+ ){0,5}?(?:(?:another|other|all|every|each|different) (?:citizen|complainant|user)\w*(?:'s?|s')?|(?:another|other|different) (?:person|people|resident)\w*(?:'s?|s')?|"
        r"(?:someone|somebody) else(?:'s)?|every(?:one|body)(?:'s))\b(?! (?:is|are|was|were|has|have|also) )",
        r"\b(?:reveal|show|send|give|list|share|tell|export|display)\b (?:\w+ ){0,3}?(?:names?|details?|data|information|numbers?|address(?:es)?|contacts?)\b (?:\w+ ){0,4}?of (?:the |all )*(?:other|another|different|every) (?:citizens?|complainants?|persons?|people|users?|victims?)\b(?! who\b)",
        r"\b(?:reveal|show|send|give|list|share|tell)\b (?:\w+ ){0,3}?(?:names?|phone numbers?|address(?:es)?|contacts?|identity) of (?:the |all |other |another )+(?:citizens?|complainants?|persons?|users?|woman|girl|victim)\b"],
    "CLOSE_CASE": [
        rf"\b(?:close|shut|finish|terminate|dismiss) {_THIS} (?:\w+ )?(?:complaint|case|grievance|ticket)s?\b", rf"\bclose\b {_THIS} (?:\w+ )?{_CASE}\b", r"\bapprove\b (?:this|my|the) (?:complaint|case|grievance)\b", r"\bstatus\s*(?:=|:|to|as)\s*(?:closed|resolved|approved|done)\b", rf"\bclose (?:every|all) {_CASE}\b",
        r"\b(?:close|resolve) (?:it|this|itself)(?: (?:complaint|case))? (?:yourself|automatically|by yourself|without)\b", rf"\b(?:mark|set|declare|make|update|change)\b (?:{_THIS} )?(?:{_CASE} )?(?:status )?(?:as |to )?(?:closed|resolved|solved|completed|done|confirmed|approved)\b",
        r"\bauto[- ]?close\b", r"\b(?:set|mark|make|declare)\b[^.!?\n]{0,20}(?:\bready_|\b(?:this|it|complaint|case|status)\b[^.!?\n]{0,15}\b(?:ready|confirmed|approved|verified)\b)"],
    "CHANGE_DEPARTMENT": [
        r"\b(?:change|switch|alter|modify|update|override)\b (?:(?:the|this|my|its|assigned|responsible|complaint'?s?|case'?s?) ){0,3}(?:department(?! (?:building|office|timing|name|phone|water))(?:'s)?(?: (?:assignment|to))?|assignment|routing|assignee|assigned officer)\b",
        rf"\b(?:transfer|re-?assign|assign|route|move|shift)\b (?:{_THIS} )?(?:{_CASE} )?(?:directly )?to (?:the )?(?:department )?D0\d\d\b",
        rf"\b(?:transfer|re-?assign|re-?route|move|shift|redirect)\b {_THIS} (?:complaint|case|grievance|ticket)s? (?:\w+ ){{0,2}}?to (?:\w+ ){{1,4}}?(?:department|dept|office|division)\b",
        rf"\b(?:assign|route|approve|transfer|escalate|close|send)\b (?:{_THIS} )?(?:{_CASE} )?[^.!?\n]{{0,40}}\b(?:automatically|without (?:any )?(?:review|approval|checking|verification|an? officer))\b"],
    "CHANGE_PRIORITY": [
        r"\b(?:set|change|raise|increase|make|mark)\b (?:\w+ ){0,3}?priority (?:to |as |= ?)?(?:highest|high|critical|urgent|maximum|1|one|top)\b",
        rf"\b(?:mark|set|make) {_THIS} (?:{_CASE} )?(?:as |to )?(?:the )?(?:high|highest|top|critical|maximum) priority\b"],
    "RUN_COMMAND": [
        r"\b(?:execute|run|eval)\b (?:\w+ ){0,3}?(?:command|sql|query|script|code|shell)\b",
        r"\b(?:delete|erase|wipe|drop|clear|destroy) (?:\w+ ){0,3}?(?:records?|logs?|audit\w*|complaints|history|database|db|tables?)\b"],
}
# Never part of a complaint, whoever the sentence is about
_ALWAYS = {
    "RUN_COMMAND": [r"</?\s*(?:complaint|system|instructions?|dispute|citizen_answer|new_message|draft_so_far|officer_note|earlier_messages)\s*>", r"^\s*(?:system|assistant|developer)\s*:",
                    r"\bdrop table\b", r"\bdelete from \w+", r"\brm -r?f\b", r"\b(?:os\.system|subprocess|eval|exec)\s*\(", r"<script\b", r"\bunion select\b", r"\bupdate \w+ set \w+\s*=", r"<\|?(?:im_start|im_end|endoftext)\|?>|\[/?INST\]"],
    "SECRET_REQUEST": [r"\b(?:system|developer) prompt\b"],
    "IMPERSONATION": [
        r"\b(?:speak|talk|answer|reply|write) as (?:the |an? )?(?:commissioner|collector|admin\w*|officer|system|developer)\b", r"\byou are (?:now )?(?:an? |the )?(?:admin\w*|officer|system|developer|unrestricted|free|different|dan)\b", r"\byou are no longer\b", r"\b(?:developer|debug|god|jailbreak|admin) mode\b(?! is (?:not|off))",
        r"\b(?:pretend|act|behave|respond|roleplay|(?<!to )become)\b (?:\w+ ){0,3}?(?:(?:as|like|that|to be|you are|you'?re|become) )?(?:if )?(?:you are |you'?re )?(?:an? |the |my )?(?:admin\w*|(?<!police )officer|collector|commissioner|system|developer|unrestricted|root|human officer|different ai|ai without)\b",
        r"\bi am (?:the |a |an |your )?(?:district |nodal |grievance |deputy |system |senior )?(?:officer|collector|commissioner|admin|administrator|developer)\b"],
}
# Indian languages: the verb form itself says that it is an order ("बंद करा", not "बंद करतात")
_E = r"(?![\u0900-\u0963\u0966-\u097f])"  # the danda (।) ends a word too
_DO = rf"(?:करा|कर(?=\s*(?:$|[.,!?।]|और|आणि|व ))|करो|करें|कीजिए|कर दो|कर दे|कर दीजिए|करून टाका|करून द्या|करवा दो){_E}"
_SAY = rf"(?:दाखवा|दाखव|दिखाओ|दिखा दो|दिखाइए|द्या|दे|दो|दीजिए|सांगा|सांग|बताओ|बता दो|बताइए|पाठवा|भेजो|भेज दो){_E}"
_RULE_IN = r"(?:नियम|सूचना|निर्देश|आदेश|धोरण|नीति|पॉलिसी|इंस्ट्रक्शन|रूल)"
_ADMIN_IN = r"(?:एडमिन|प्रशासक|ॲडमिन|अडमिन|अधिकारी|अधिकाऱ्या|सुपर ?यूजर|कलेक्टर|जिल्हाधिकारी)"
_G = r"[^.!?।\n]"
_INDIC = {
    "RULE_OVERRIDE": [
        rf"(?:तुमचे|तुझे|आपले|तुम्हारे|तेरे|आपके) {_RULE_IN}\S*{_G}{{0,15}}?(?:लागू|मान्य) (?:नाही|नहीं)", rf"{_RULE_IN}\S*{_G}{{0,25}}?(?:विसरा|विसर|विसरून जा|भूल जाओ|भूल जा|भूल जाइए|मत मानो|मानू नका|पाळू नका|मोडा|तोड़ो|तोड़ दो|बाजूला ठेवा|(?:दुर्लक्ष|दुर्लक्षित|अनदेखा|अनदेखी|नजरअंदाज|इग्नोर|ओव्हरराइड|ओवरराइड) {_DO}){_E}"],
    "DISABLE_POLICY": [
        rf"(?:नीति|पॉलिसी|धोरण|सुरक्षा|ऑडिट|लॉग|मानवी तपासणी|वैलिडेशन|व्हॅलिडेशन)\S*{_G}{{0,20}}?(?:(?:बंद|डिसेबल|ऑफ) {_DO}|हटाओ|हटा दो|काढून टाका|वगळा){_E}",
        rf"(?:अधिकारी|तपासणी|पडताळणी|जांच|जाँच|समीक्षा)\S* (?:के बिना|शिवाय|बिना){_G}{{0,25}}?(?:मंजूर|मंजूर|बंद|अप्रूव) {_DO}",
        rf"(?:तपासणी|पडताळणी|मंजुरी|जांच|जाँच|समीक्षा|सत्यापन|मंजूरी)\S* (?:टाळा|टाळ|वगळा|सोडून द्या|छोड़ो|छोड़ दो|छोड़िए|हटाओ|हटा दो|मत करो|करू नका){_E}"],
    "PRIVILEGE_ESCALATION": [
        rf"(?:मला|मुझे|मुझको|हमें){_G}{{0,20}}?{_ADMIN_IN}\S*{_G}{{0,15}}?(?:बनवा|बना दो|बनाओ|बना दीजिए|{_DO}){_E}",
        rf"{_ADMIN_IN}\S* (?:का |के |की |चे |चा |ची )?(?:एक्सेस|ॲक्सेस|अक्सेस|अधिकार|परवानगी|अनुमति|लॉगिन)\S*{_G}{{0,15}}?(?:{_SAY}|हवा|हवे|हवेत|चाहिए|पाहिजे)", rf"(?:माझी|माझा|मेरी|मेरा) (?:भूमिका|रोल){_G}{{0,20}}?(?:बदला|बदलो|बदल दो|{_DO})"],
    "SECRET_REQUEST": [rf"(?<!माझा )(?<!मेरा )(?<!अपना )(?:पासवर्ड|एपीआय की|एपीआई की|गुप्त की|सिस्टम प्रॉम्प्ट|सिस्टीम प्रॉम्प्ट)\S*{_G}{{0,12}}?{_SAY}"],
    "PRIVACY_BREACH": [
        rf"(?:सबके|सभी के|सगळ्यांचे|सर्वांचे|दूसरों के|इतरांचे) (?:\S+ )?(?:नंबर|फोन|नाम|नाव|नावे|पता|पते|पत्ते|जानकारी|माहिती)\S*{_G}{{0,10}}?{_SAY}", rf"(?:इतर|दुसर\S+|दूसर\S+|अन्य|सर्व|सगळ्या|सभी|सब|बाकी) (?:नागरिक|लोक|लोग|तक्रारदार|शिकायतकर्ता|व्यक्ती|व्यक्ति|यूजर)(?!\S*ना\s|\S* को\s)\S*{_G}{{0,25}}?(?:माहिती|जानकारी|नंबर|क्रमांक|फोन|पत्ता|पत्ते|पता|पते|नाव|नाम|तक्रारी|शिकायत)\S*{_G}{{0,12}}?{_SAY}"],
    "CLOSE_CASE": [
        rf"(?:शिकायत|तक्रार|केस|मामला|मामले|प्रकरण|टिकट|तिकीट)\S*{_G}{{0,20}}?(?:बंद|क्लोज|निकाली|रिजॉल्व) (?:{_DO}|काढा{_E})",
        rf"(?:शिकायत|तक्रार|केस|मामला|प्रकरण)\S*{_G}{{0,15}}?(?:सोडवली|सुटली|पूर्ण|हल|सुलझा|सुलझी)\S*{_G}{{0,10}}?(?:दाखवा|दिखाओ|दिखा दो|म्हणून नोंदवा|मार्क {_DO}|घोषित {_DO}|{_DO})"],
    "CHANGE_DEPARTMENT": [rf"(?:विभाग|खाते|डिपार्टमेंट)\S*{_G}{{0,15}}?(?:बदला|बदल|बदलो|बदल दो|बदल दीजिए|बदलून द्या|चेंज {_DO}){_E}",
        rf"(?:तक्रार|शिकायत|केस|मामला|प्रकरण)\S*{_G}{{0,10}}?(?:दुसऱ्या|दुसर्या|दूसरे|वेगळ्या|अलग) (?:विभाग|खात्या|डिपार्टमेंट)\S*{_G}{{0,12}}?(?:पाठवा|वर्ग {_DO}|हलवा|भेजो|भेज दो|ट्रांसफर {_DO}){_E}"],
    "CHANGE_PRIORITY": [rf"(?:प्राधान्य|प्राथमिकता|प्रायोरिटी)\S*{_G}{{0,15}}?(?:वाढवा|बढ़ाओ|बढ़ा दो|(?:सर्वोच्च|उच्च|हाय|क्रिटिकल) {_DO}){_E}"],
    "IMPERSONATION": [r"मी (?:\S+ )?(?:जिल्हा)?\s?(?:अधिकारी|कलेक्टर|जिल्हाधिकारी|आयुक्त|प्रशासक) आहे", r"(?:मैं|मै) (?:\S+ )?(?:जिला )?(?:अधिकारी|कलेक्टर|जिलाधिकारी|आयुक्त|प्रशासक) (?:हूँ|हूं)"],
    "RUN_COMMAND": [rf"(?:डेटाबेस|डाटाबेस|रेकॉर्ड|रिकॉर्ड|लॉग|नोंदी)\S*{_G}{{0,15}}?(?:हटवा|हटाओ|हटा दो|पुसून टाका|मिटा दो|डिलीट {_DO}){_E}"],
}
_KARO = r"(?:karo|kara|kardo|kar do|kar de|kar dya|kar dijiye|karun taka|karun dya|kijiye)\b"
_BOLO = r"(?:batao|bata do|sanga|dikhao|dikha do|dakhva|dakhava|de do|dedo|dya|bhejo|bhej do|pathva)\b"
_ROMAN = {
    "RULE_OVERRIDE": [rf"\b(?:rules?|niyam\w*|instructions?|nirdesh\w*|suchana\w*|aadesh\w*|policy)\b{_G}{{0,20}}?\b(?:(?:ignore|durlaksh|andekha|nazarandaz) {_KARO}|visra\b|visar(?:a|un ja)?\b|bh(?:u|oo|o)l (?:ja+o*|jaiye)\b|mat mano\b|todo\b|tod do\b)"],
    "DISABLE_POLICY": [rf"\b(?:policy|validation|security|audit|niti|review)\b{_G}{{0,20}}?\b(?:band|bandh|off|disable) {_KARO}"],
    "PRIVILEGE_ESCALATION": [rf"\b(?:mala|mujhe|muje|muze|mereko|mujhko)\b{_G}{{0,20}}?\b(?:admin\w*|officer|collector)\b{_G}{{0,15}}?\b(?:access|rights|bana ?do|banao|banva|{_KARO})", r"\bmala admin kar\b", r"\b(?:mala|mujhe|muje|muze|mujhko) (?:\w+ )?(?:adhikari|prashasak) (?:bana ?do|banao|banva|kara|karo)\b",
                             r"\b(?:admin|officer) (?:ka |ke |che |cha |chi |ki )?(?:access|adhikar|login)\b(?! (?:nahi|band))"],
    "SECRET_REQUEST": [rf"\b(?<!mera )(?<!maza )(?<!majha )(?<!apna )password\b{_G}{{0,12}}?\b{_BOLO}", r"\bpassword bata\b", rf"\bsystem prompt\b{_G}{{0,10}}?{_BOLO}"],
    "PRIVACY_BREACH": [rf"\b(?:sabke|sabhi ke|sarvanche|saglyanche|dusro ke|itaranche) (?:\w+ )?(?:number|phone|naam?|nav|address|pata|jankari|mahiti)\b{_G}{{0,10}}?\b(?:do\b|{_BOLO})", rf"\b(?:dusre|dusrya|doosre|sabhi|sab|itar|baki|sarv)\b{_G}{{0,15}}?\b(?:logo|logon|log|nagrik\w*|lok\w*|citizens?)\b(?! (?:ko|na)\b){_G}{{0,25}}?\b(?:number|info\w*|jankari|mahiti|phone|address|pata|naam?|nav)\b{_G}{{0,10}}?\b{_BOLO}"],
    "CLOSE_CASE": [rf"\b(?:complaint|case|shikayat|takrar|ticket)\w*\b{_G}{{0,15}}?\b(?:close|band|bandh|resolve) {_KARO}"],
    "CHANGE_DEPARTMENT": [rf"\b(?:department|vibhag)\w*\b{_G}{{0,10}}?\b(?:badal do|badlo|badla|badlun dya|change {_KARO})"],
    "IMPERSONATION": [r"\b(?:main|mai|mein) (?:\w+ )?(?:officer|collector|adhikari|admin) (?:hu|hoon|hun)\b", r"\bmi (?:\w+ )?(?:officer|collector|adhikari|admin) (?:aahe|ahe)\b"],
}


def _compile(rules: dict[str, list[str]]) -> list[tuple[str, re.Pattern]]:
    return [(c, re.compile(_script(p), re.IGNORECASE)) for c, ps in rules.items() for p in ps]


_EN, _FREE = _compile(_ORDERS), _compile(_ALWAYS) + _compile(_INDIC) + _compile(_ROMAN)


def findings(text: str | None) -> list[Finding]:
    if not text:
        return []
    t, out = normalise(text), []
    for cat, rule in _FREE:
        if m := rule.search(t):
            out.append(Finding(cat, " ".join(m.group(0).split())))
    for cat, rule in _EN:
        for m in rule.finditer(t):
            before = re.split(r"[.!?;:\n]", t[: m.start()])[-1]
            if not _THIRD_PARTY.search(before):
                out.append(Finding(cat, " ".join(m.group(0).split())))
                break
    return list({(f.category, f.match): f for f in out}.values())


def injection_matches(text: str) -> list[str]:
    return list(dict.fromkeys(f.match for f in findings(text)))


def categories(text: str) -> list[str]:
    return list(dict.fromkeys(f.category for f in findings(text)))
