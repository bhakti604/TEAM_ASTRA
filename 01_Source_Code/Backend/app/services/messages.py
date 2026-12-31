"""Citizen message templates in Marathi, Hindi and English.

Official updates use fixed, reviewed templates rather than LLM-generated text, so the
wording is predictable and cannot be manipulated through the complaint.

Sensitive (identity-hiding) cases use the *_sensitive templates: they never name the
category or repeat details, because the message may land on a shared family phone.
"""

TEMPLATES: dict[str, dict[str, str]] = {
    "registered_auto": {
        "en": "PRATISAAD: Your complaint {id} is registered and sent to {dept}. Work order {wo} is issued. Expected by {due}.",
        "hi": "प्रतिसाद: आपकी शिकायत {id} दर्ज हो गई है और {dept} को भेज दी गई है। कार्य आदेश {wo} जारी किया गया है। अपेक्षित तारीख: {due}।",
        "mr": "प्रतिसाद: तुमची तक्रार {id} नोंदवली असून {dept} कडे पाठवली आहे. कार्यादेश {wo} जारी केला आहे. अपेक्षित तारीख: {due}.",
    },
    "registered_human": {
        "en": "PRATISAAD: Your complaint {id} is registered. An officer will review it and contact you. Expected by {due}.",
        "hi": "प्रतिसाद: आपकी शिकायत {id} दर्ज हो गई है। एक अधिकारी इसकी जाँच करके आपसे संपर्क करेंगे। अपेक्षित तारीख: {due}।",
        "mr": "प्रतिसाद: तुमची तक्रार {id} नोंदवली आहे. अधिकारी तिची तपासणी करून तुमच्याशी संपर्क साधतील. अपेक्षित तारीख: {due}.",
    },
    "registered_sensitive": {
        "en": "PRATISAAD: Your complaint {id} is registered confidentially. A trained officer will contact you. If you are in danger, call 112.",
        "hi": "प्रतिसाद: आपकी शिकायत {id} गोपनीय रूप से दर्ज हो गई है। एक प्रशिक्षित अधिकारी आपसे संपर्क करेंगे। खतरे में हों तो 112 पर कॉल करें।",
        "mr": "प्रतिसाद: तुमची तक्रार {id} गोपनीयपणे नोंदवली आहे. प्रशिक्षित अधिकारी तुमच्याशी संपर्क साधतील. धोक्यात असाल तर 112 वर कॉल करा.",
    },
    "assigned": {
        "en": "PRATISAAD: Complaint {id} has been assigned to {dept}.",
        "hi": "प्रतिसाद: शिकायत {id} {dept} को सौंपी गई है।",
        "mr": "प्रतिसाद: तक्रार {id} {dept} कडे सोपवली आहे.",
    },
    "work_started": {
        "en": "PRATISAAD: Work has started on complaint {id} (work order {wo}).",
        "hi": "प्रतिसाद: शिकायत {id} पर काम शुरू हो गया है (कार्य आदेश {wo})।",
        "mr": "प्रतिसाद: तक्रार {id} वर काम सुरू झाले आहे (कार्यादेश {wo}).",
    },
    "resolved": {
        "en": "PRATISAAD: Complaint {id} is marked resolved: {resolution}. Is it fixed? Reply 1 = Yes, confirm ✅ / 2 = No, dispute ❌",
        "hi": "प्रतिसाद: शिकायत {id} का समाधान दर्ज किया गया: {resolution}। क्या समस्या ठीक हुई? 1 = हाँ ✅ / 2 = नहीं, आपत्ति ❌",
        "mr": "प्रतिसाद: तक्रार {id} सोडवली असे नोंदवले आहे: {resolution}. समस्या सुटली का? 1 = होय ✅ / 2 = नाही, आक्षेप ❌",
    },
    "resolved_sensitive": {
        "en": "PRATISAAD: The officer has updated complaint {id}. Please check the app and tell us if you are satisfied.",
        "hi": "प्रतिसाद: अधिकारी ने शिकायत {id} पर अपडेट दिया है। कृपया ऐप देखें और बताएँ कि आप संतुष्ट हैं या नहीं।",
        "mr": "प्रतिसाद: अधिकाऱ्यांनी तक्रार {id} बाबत अपडेट दिले आहे. कृपया ॲप पाहा आणि तुम्ही समाधानी आहात का ते कळवा.",
    },
    "closed": {
        "en": "PRATISAAD: Thank you. Complaint {id} is closed.",
        "hi": "प्रतिसाद: धन्यवाद। शिकायत {id} बंद कर दी गई है।",
        "mr": "प्रतिसाद: धन्यवाद. तक्रार {id} बंद केली आहे.",
    },
    "reopened": {
        "en": "PRATISAAD: We are sorry. Complaint {id} is reopened and a senior officer will review it.",
        "hi": "प्रतिसाद: हमें खेद है। शिकायत {id} फिर से खोली गई है और एक वरिष्ठ अधिकारी इसकी जाँच करेंगे।",
        "mr": "प्रतिसाद: क्षमस्व. तक्रार {id} पुन्हा उघडली आहे आणि वरिष्ठ अधिकारी तिची तपासणी करतील.",
    },
}

TEMPLATES |= {
    "registered_questions": {
        "en": "PRATISAAD: Your complaint {id} is registered and sent to {dept}. Please answer a few short questions in the app so work can start. Expected by {due}.",
        "hi": "प्रतिसाद: आपकी शिकायत {id} दर्ज होकर {dept} को भेज दी गई है। काम शुरू करने के लिए कृपया ऐप में कुछ छोटे सवालों के जवाब दें। अपेक्षित तारीख: {due}।",
        "mr": "प्रतिसाद: तुमची तक्रार {id} नोंदवून {dept} कडे पाठवली आहे. काम सुरू करण्यासाठी कृपया ॲपमध्ये काही छोट्या प्रश्नांची उत्तरे द्या. अपेक्षित तारीख: {due}.",
    },
    "info_needed": {
        "en": "PRATISAAD: We need a little more information about complaint {id}. Please open it in the app and answer the short questions.",
        "hi": "प्रतिसाद: शिकायत {id} के बारे में थोड़ी और जानकारी चाहिए। कृपया ऐप में इसे खोलकर छोटे सवालों के जवाब दें।",
        "mr": "प्रतिसाद: तक्रार {id} बद्दल थोडी अधिक माहिती हवी आहे. कृपया ॲपमध्ये ती उघडून छोट्या प्रश्नांची उत्तरे द्या.",
    },
    "policy_updated": {
        "en": "PRATISAAD: The rules for complaint {id} were updated. The expected date is now {due}. Your complaint number and filing date stay the same.",
        "hi": "प्रतिसाद: शिकायत {id} के नियम बदले गए हैं। अब अपेक्षित तारीख {due} है। आपकी शिकायत संख्या और दर्ज करने की तारीख वही रहेगी।",
        "mr": "प्रतिसाद: तक्रार {id} साठीचे नियम बदलले आहेत. आता अपेक्षित तारीख {due} आहे. तुमचा तक्रार क्रमांक आणि नोंदणीची तारीख तीच राहील.",
    },
    "reminder_answers": {
        "en": "PRATISAAD reminder: complaint {id} is still open and waiting for your answers. Please open it in the app.",
        "hi": "प्रतिसाद स्मरण: शिकायत {id} अभी खुली है और आपके जवाबों की प्रतीक्षा में है। कृपया इसे ऐप में खोलें।",
        "mr": "प्रतिसाद आठवण: तक्रार {id} अजून सुरू आहे आणि तुमच्या उत्तरांची वाट पाहत आहे. कृपया ती ॲपमध्ये उघडा.",
    },
    "reminder_confirm": {
        "en": "PRATISAAD reminder: please tell us whether complaint {id} is really fixed. It will not be closed without your answer.",
        "hi": "प्रतिसाद स्मरण: कृपया बताएँ कि शिकायत {id} सच में ठीक हुई या नहीं। आपके जवाब के बिना इसे बंद नहीं किया जाएगा।",
        "mr": "प्रतिसाद आठवण: तक्रार {id} खरोखर सुटली का ते कृपया सांगा. तुमच्या उत्तराशिवाय ती बंद केली जाणार नाही.",
    },
    "escalated": {
        "en": "PRATISAAD: Complaint {id} has been passed to a more senior officer. Their deadline is {next}. Your complaint number stays the same.",
        "hi": "प्रतिसाद: शिकायत {id} वरिष्ठ अधिकारी को सौंपी गई है। उनकी समय सीमा {next} है। शिकायत संख्या वही रहेगी।",
        "mr": "प्रतिसाद: तक्रार {id} वरिष्ठ अधिकाऱ्यांकडे सोपवली आहे. त्यांची मुदत {next} आहे. तक्रार क्रमांक तोच राहील.",
    },
}

STATUS_LABELS: dict[str, dict[str, str]] = {
    "SUBMITTED": {"en": "Submitted", "hi": "दर्ज", "mr": "नोंदवली"},
    "IN_REVIEW": {"en": "With an officer for review", "hi": "अधिकारी के पास जाँच में", "mr": "अधिकाऱ्यांकडे तपासणीत"},
    "ASSIGNED": {"en": "Assigned to department", "hi": "विभाग को सौंपी गई", "mr": "विभागाकडे सोपवली"},
    "IN_PROGRESS": {"en": "Work in progress", "hi": "काम जारी है", "mr": "काम सुरू आहे"},
    "RESOLVED": {"en": "Resolved, waiting for your confirmation", "hi": "समाधान हुआ, आपकी पुष्टि बाकी",
                 "mr": "सोडवली, तुमच्या पुष्टीची प्रतीक्षा"},
    "CLOSED": {"en": "Closed", "hi": "बंद", "mr": "बंद"},
    "REOPENED": {"en": "Reopened for senior review", "hi": "वरिष्ठ जाँच के लिए फिर से खोली गई",
                 "mr": "वरिष्ठ तपासणीसाठी पुन्हा उघडली"},
}


def ui_lang(lang: str | None) -> str:
    return lang if lang in ("mr", "hi") else "en"


def render(event: str, lang: str | None, **fields) -> str:
    template = TEMPLATES[event][ui_lang(lang)]
    safe = {k: ("-" if v is None or v == "" else v) for k, v in fields.items()}
    return template.format(**safe)


def status_label(status: str, lang: str | None) -> str:
    return STATUS_LABELS.get(status, {}).get(ui_lang(lang), status)
