"""Everything the intake conversation says in fixed words, in English, Hindi and Marathi. {name} etc. are filled by the agent."""
Lang3 = dict[str, str]


def _t(en: str, hi: str, mr: str) -> Lang3:
    return {"en": en, "hi": hi, "mr": mr}


SAY: dict[str, Lang3] = {
    # --- what is wrong
    "ask_problem": _t("What problem would you like to report? Please tell me what is wrong and where.",
                      "आप कौन-सी समस्या बताना चाहते हैं? कृपया बताइए क्या खराब है और कहाँ।", "तुम्हाला कोणती समस्या सांगायची आहे? काय बिघडले आहे आणि कुठे, ते सांगा."),
    "ask_kind": _t("Could you tell me what is wrong with {name}? For example: {examples}.", "कृपया बताइए, {name} में क्या समस्या है? जैसे: {examples}।",
                   "{name}: नेमकी काय समस्या आहे ते सांगाल का? उदाहरणार्थ: {examples}."),
    "ask_kind_open": _t("Could you tell me what exactly is wrong with {name}?", "कृपया बताइए, {name} के बारे में ठीक-ठीक क्या समस्या है?", "{name}: नेमकी काय समस्या आहे ते सांगाल का?"),
    "ask_detail": _t("I want to write this correctly. What exactly is wrong there?", "मैं इसे सही लिखना चाहता हूँ। वहाँ ठीक-ठीक क्या समस्या है?", "मला हे बरोबर लिहायचे आहे. तिथे नेमकी काय समस्या आहे?"),
    "own_words": _t("Please describe the problem in your own words.", "कृपया समस्या अपने शब्दों में बताइए।", "कृपया समस्या तुमच्या शब्दांत सांगा."),
    # --- danger
    "keep_away": _t("Please stay away from the wire and keep others away too. Do not touch it.", "कृपया तार से दूर रहें और दूसरों को भी दूर रखें। उसे छुएँ नहीं।",
                    "कृपया तारेपासून दूर राहा आणि इतरांनाही दूर ठेवा. तिला हात लावू नका."),
    "keep_away_any": _t("Please stay at a safe distance and keep others away too.", "कृपया सुरक्षित दूरी पर रहें और दूसरों को भी दूर रखें।", "कृपया सुरक्षित अंतरावर राहा आणि इतरांनाही दूर ठेवा."),
    "ask_danger": _t("Is anyone in immediate danger right now?", "क्या अभी कोई तुरंत खतरे में है?", "आत्ता कोणाला तातडीचा धोका आहे का?"),
    "emergency": _t("If anyone is hurt or in danger, call 112 now. Do not wait for this complaint.", "अगर कोई घायल है या खतरे में है, तो अभी 112 पर कॉल करें। इस शिकायत का इंतज़ार न करें।",
                    "कोणी जखमी किंवा धोक्यात असेल तर आत्ताच 112 वर कॉल करा. या तक्रारीची वाट पाहू नका."),
    # --- place
    "ask_place": _t("Where is this happening? Please tell me the village or area and its taluka, or a nearby landmark.", "यह समस्या कहाँ है? कृपया गाँव या इलाका और तालुका, या पास की कोई पहचान बताइए।",
                    "ही समस्या कुठे आहे? कृपया गाव किंवा भाग आणि तालुका, किंवा जवळची खूण सांगा."),
    "ask_since": _t("How long has this been going on?", "यह समस्या कब से है?", "ही समस्या कधीपासून आहे?"),
    "same_topic": _t("Yes, this is about {name}. I still need to know what exactly is wrong. Please choose below, or say it in your own words.",
                     "जी, बात {name} की है। अब बताइए, ठीक-ठीक क्या समस्या है। नीचे चुनिए या अपने शब्दों में बताइए।",
                     "हो, विषय {name} हा आहे. आता नेमके काय बिघडले आहे ते सांगा. खाली निवडा किंवा तुमच्या शब्दांत सांगा."),
    "ask_place_wire": _t("Where is the wire? Please tell me the village or area, or a nearby landmark.", "तार कहाँ है? कृपया गाँव या इलाका, या पास की कोई पहचान बताइए।",
                         "तार कुठे आहे? कृपया गाव किंवा भाग, किंवा जवळची खूण सांगा."),
    "ask_taluka": _t("Which taluka is {place} in?", "{place} किस तालुका में है?", "{place} कोणत्या तालुक्यात आहे?"),
    "ask_which_taluka": _t("I heard more than one taluka. Which one is the problem in?", "मैंने एक से ज़्यादा तालुका सुने। समस्या किसमें है?", "मला एकापेक्षा जास्त तालुके ऐकू आले. समस्या कोणत्या तालुक्यात आहे?"),
    # --- unclear answers (one more helpful each time)
    "bad_problem": _t("I couldn't understand that. Please describe the problem in a few words.", "मैं यह समझ नहीं पाया। कृपया समस्या कुछ शब्दों में बताइए।", "मला हे समजले नाही. कृपया समस्या थोडक्यात सांगा."),
    "bad_place": _t("I couldn't understand that location. Could you please tell me the name of your village, area or a nearby landmark?",
                    "मैं यह जगह समझ नहीं पाया। कृपया अपने गाँव, इलाके या पास की किसी पहचान का नाम बताइए।", "मला हे ठिकाण समजले नाही. कृपया तुमच्या गावाचे, भागाचे किंवा जवळच्या खुणेचे नाव सांगा."),
    "bad_danger": _t("I couldn't understand that.", "मैं यह समझ नहीं पाया।", "मला हे समजले नाही."),
    "example_problem": _t("For example: \"Garbage has not been collected for 3 days\" or \"There is a pothole on the road\". You can also choose below or press the microphone and speak.",
                          "जैसे: \"3 दिन से कचरा नहीं उठाया गया\" या \"सड़क पर गड्ढा है\"। आप नीचे चुन सकते हैं या माइक दबाकर बोल सकते हैं।",
                          "उदाहरणार्थ: \"3 दिवसांपासून कचरा उचलला नाही\" किंवा \"रस्त्यावर खड्डा आहे\". तुम्ही खाली निवडू शकता किंवा माइक दाबून बोलू शकता."),
    "example_place": _t("For example: \"Near the bus stand, Itwara, Nanded\". You can also choose your taluka below or press the microphone and speak.",
                        "जैसे: \"बस स्टैंड के पास, इतवारा, नांदेड\"। आप नीचे अपना तालुका चुन सकते हैं या माइक दबाकर बोल सकते हैं।",
                        "उदाहरणार्थ: \"बस स्थानकाजवळ, इतवारा, नांदेड\". तुम्ही खाली तालुका निवडू शकता किंवा माइक दाबून बोलू शकता."),
    "saved_later": _t("What you have told me so far is saved. You can also continue later from \"Unfinished complaints\".", "अब तक की जानकारी सुरक्षित है। आप बाद में \"अधूरी शिकायतें\" से जारी रख सकते हैं।",
                      "आतापर्यंतची माहिती जतन केली आहे. तुम्ही नंतर \"अपूर्ण तक्रारी\" मधून पुढे सुरू ठेवू शकता."),
    "verify_problem": _t("I am not sure I understood. Should an officer read these exact words? \"{words}\"", "मुझे पक्का नहीं कि मैं समझा। क्या अधिकारी को यही शब्द भेजूँ? \"{words}\"",
                         "मला नीट समजले की नाही याची खात्री नाही. अधिकाऱ्यांना हेच शब्द पाठवू का? \"{words}\""),
    "verify_place": _t("Is \"{words}\" the name of the place?", "क्या \"{words}\" उस जगह का नाम है?", "\"{words}\" हे ठिकाणाचे नाव आहे का?"),
    # --- acknowledgements
    "got_duration": _t("Thank you. I have noted: {duration}.", "धन्यवाद। मैंने लिख लिया: {duration}।", "धन्यवाद. मी नोंदवले: {duration}."),
    "back_to": _t("I can help you report this problem.", "मैं यह समस्या दर्ज करने में आपकी मदद कर सकता हूँ।", "ही समस्या नोंदवण्यासाठी मी तुम्हाला मदत करू शकतो."),
    "updated": _t("I have corrected it.", "मैंने इसे ठीक कर दिया है।", "मी दुरुस्ती केली आहे."),
    "added": _t("I have added that.", "मैंने यह जोड़ दिया है।", "मी हे जोडले आहे."),
    "what_change": _t("What should I correct: the problem or the place? Tell me the right details.", "क्या ठीक करूँ: समस्या या जगह? सही जानकारी बताइए।", "काय दुरुस्त करू: समस्या की ठिकाण? बरोबर माहिती सांगा."),
    "press_send": _t("Please press \"Yes, send it\" to register the complaint.", "शिकायत दर्ज करने के लिए \"हाँ, भेजें\" दबाएँ।", "तक्रार नोंदवण्यासाठी \"होय, पाठवा\" दाबा."),
    "not_an_order": _t("I can only write down a problem for the district office. I cannot follow other instructions.", "मैं केवल ज़िला कार्यालय के लिए समस्या लिख सकता हूँ। दूसरे निर्देश नहीं मान सकता।",
                       "मी फक्त जिल्हा कार्यालयासाठी समस्या लिहू शकतो. इतर सूचना पाळू शकत नाही."),
    "left_out": _t("I wrote down your problem. I left out the other request, because I can only register complaints.", "मैंने आपकी समस्या लिख ली है। दूसरी माँग छोड़ दी है, क्योंकि मैं केवल शिकायत दर्ज कर सकता हूँ।",
                   "मी तुमची समस्या लिहून घेतली आहे. दुसरी मागणी वगळली आहे, कारण मी फक्त तक्रार नोंदवू शकतो."),
    "hint_area": _t("Adding the village, area or a landmark helps the team find the spot.", "गाँव, इलाका या कोई पहचान जोड़ने से टीम को जगह जल्दी मिलेगी।", "गाव, भाग किंवा खूण सांगितल्यास पथकाला जागा लवकर सापडेल."),
    # --- ordinary conversation
    "greeting": _t("Hello! How can I help you today? You can describe your problem or track an existing complaint.", "नमस्ते! मैं आपकी क्या मदद करूँ? आप अपनी समस्या बता सकते हैं या पुरानी शिकायत की स्थिति देख सकते हैं।",
                   "नमस्कार! मी तुम्हाला कशी मदत करू? तुम्ही तुमची समस्या सांगू शकता किंवा आधीच्या तक्रारीची स्थिती पाहू शकता."),
    "thanks": _t("You're welcome. Is there anything else I can help you with?", "आपका स्वागत है। क्या मैं और कोई मदद कर सकता हूँ?", "आपले स्वागत आहे. आणखी काही मदत हवी आहे का?"),
    "who": _t("I am PRATISAAD, the automatic grievance assistant for Nanded district. Tell me your problem in your own words. I will ask only what is needed, show it to you, and register it after you agree.",
              "मैं प्रतिसाद हूँ, नांदेड ज़िले का स्वचालित शिकायत सहायक। अपनी समस्या अपने शब्दों में बताइए। मैं केवल ज़रूरी बातें पूछूँगा, आपको दिखाऊँगा और आपकी सहमति के बाद दर्ज करूँगा।",
              "मी प्रतिसाद, नांदेड जिल्ह्याचा स्वयंचलित तक्रार सहाय्यक आहे. तुमची समस्या तुमच्या शब्दांत सांगा. मी फक्त गरजेचे विचारेन, तुम्हाला दाखवेन आणि तुम्ही होकार दिल्यावरच नोंदवेन."),
    "offtopic": _t("I can help you with government grievances and complaint tracking. Is there a local problem you would like to report?", "मैं सरकारी शिकायतों और उनकी स्थिति में मदद कर सकता हूँ। क्या आप कोई स्थानीय समस्या बताना चाहते हैं?",
                   "मी शासकीय तक्रारी आणि त्यांच्या स्थितीबद्दल मदत करू शकतो. तुम्हाला एखादी स्थानिक समस्या सांगायची आहे का?"),
    "status": _t("Please share your complaint number (for example GRV-2026-00001), or open My complaints to check its status.", "कृपया अपना शिकायत क्रमांक बताइए (जैसे GRV-2026-00001), या स्थिति देखने के लिए \"मेरी शिकायतें\" खोलिए।",
                 "कृपया तुमचा तक्रार क्रमांक सांगा (उदा. GRV-2026-00001), किंवा स्थिती पाहण्यासाठी \"माझ्या तक्रारी\" उघडा."),
    "cancel_which": _t("Do you want to discard this unfinished complaint, or is it about a complaint you already registered?", "क्या आप यह अधूरी शिकायत हटाना चाहते हैं, या बात पहले से दर्ज शिकायत की है?",
                       "ही अपूर्ण तक्रार काढून टाकायची आहे का, की आधी नोंदवलेल्या तक्रारीबद्दल बोलत आहात?"),
    "cancel_none": _t("There is no unfinished complaint here. A registered complaint cannot be withdrawn in this chat; you can open it in My complaints.", "यहाँ कोई अधूरी शिकायत नहीं है। दर्ज शिकायत इस चैट से वापस नहीं ली जा सकती; उसे \"मेरी शिकायतें\" में खोलिए।",
                      "इथे कोणतीही अपूर्ण तक्रार नाही. नोंदवलेली तक्रार या चॅटमधून मागे घेता येत नाही; ती \"माझ्या तक्रारी\" मध्ये उघडा."),
    "cancel_filed": _t("A registered complaint cannot be withdrawn in this chat. Please open it in My complaints. This unfinished one is still saved.", "दर्ज शिकायत इस चैट से वापस नहीं ली जा सकती। कृपया उसे \"मेरी शिकायतें\" में खोलिए। यह अधूरी शिकायत सुरक्षित है।",
                       "नोंदवलेली तक्रार या चॅटमधून मागे घेता येत नाही. कृपया ती \"माझ्या तक्रारी\" मध्ये उघडा. ही अपूर्ण तक्रार जतन आहे."),
    "discarded": _t("The unfinished complaint is discarded. Nothing was registered.", "अधूरी शिकायत हटा दी गई है। कुछ भी दर्ज नहीं हुआ।", "अपूर्ण तक्रार काढून टाकली आहे. काहीही नोंदवलेले नाही."),
    "new_one": _t("Your unfinished complaint is saved. Now tell me the new problem.", "आपकी अधूरी शिकायत सुरक्षित है। अब नई समस्या बताइए।", "तुमची अपूर्ण तक्रार जतन केली आहे. आता नवीन समस्या सांगा."),
    "new_start": _t("Please tell me the problem.", "कृपया समस्या बताइए।", "कृपया समस्या सांगा."),
    "which_problem": _t("Is \"{words}\" part of the same complaint, or a different one?", "क्या \"{words}\" इसी शिकायत का हिस्सा है, या अलग शिकायत है?", "\"{words}\" हा याच तक्रारीचा भाग आहे की वेगळी तक्रार आहे?"),
    # --- only Nanded district
    "outside": _t("PRATISAAD currently accepts complaints only within Nanded district. {place} is outside our service area. If you entered the wrong location, you can correct it.",
                  "प्रतिसाद प्रणाली वर्तमान में केवल नांदेड़ जिले की शिकायतें स्वीकार करती है। आपके द्वारा बताया गया स्थान ({place}) नांदेड़ जिले के बाहर है। कृपया सही स्थान दर्ज करें।",
                  "प्रतिसाद प्रणाली सध्या फक्त नांदेड जिल्ह्यातील तक्रारी स्वीकारते. आपण नमूद केलेले ठिकाण ({place}) नांदेड जिल्ह्याच्या बाहेर आहे. कृपया योग्य ठिकाण नमूद करा."),
    "outside_unnamed": _t("PRATISAAD currently accepts complaints only within Nanded district. If you entered the wrong location, you can correct it.",
                          "प्रतिसाद प्रणाली वर्तमान में केवल नांदेड़ जिले की शिकायतें स्वीकार करती है। कृपया सही स्थान दर्ज करें।", "प्रतिसाद प्रणाली सध्या फक्त नांदेड जिल्ह्यातील तक्रारी स्वीकारते. कृपया योग्य ठिकाण नमूद करा."),
    "outside_service": _t("These official services take complaints from other places. Nothing was sent to them for you.", "दूसरी जगहों की शिकायतें ये सरकारी सेवाएँ लेती हैं। हमने वहाँ कुछ नहीं भेजा है।",
                          "इतर ठिकाणच्या तक्रारी या शासकीय सेवा घेतात. आम्ही तिथे काहीही पाठवलेले नाही."),
    "ask_area": _t("You named {a} and {b}. Where is the problem?", "आपने {a} और {b} दोनों बताए। समस्या कहाँ है?", "तुम्ही {a} आणि {b} ही दोन्ही ठिकाणे सांगितली. समस्या कुठे आहे?"),
    "ask_in_nanded": _t("Is this {place} in Nanded district? Please mention the city, taluka or a nearby landmark.", "क्या यह {place} नांदेड़ जिले में है? कृपया शहर, तालुका या पास की कोई पहचान बताइए।",
                        "हे {place} नांदेड जिल्ह्यात आहे का? कृपया शहर, तालुका किंवा जवळची खूण सांगा."),
    "confirm_district": _t("That is all right. Is {place} in Nanded district?", "कोई बात नहीं। क्या {place} नांदेड़ जिले में है?", "हरकत नाही. {place} नांदेड जिल्ह्यात आहे का?"),
    "ask_place_again": _t("Where in Nanded district is the problem? Please tell me the village or area and its taluka.", "समस्या नांदेड़ जिले में कहाँ है? कृपया गाँव या इलाका और तालुका बताइए।",
                          "समस्या नांदेड जिल्ह्यात कुठे आहे? कृपया गाव किंवा भाग आणि तालुका सांगा."),
    # --- several problems in one message
    "issues": _t("I understand that you are reporting {n} different concerns{where}.", "मैं समझा कि आप {n} अलग-अलग बातें बता रहे हैं{where}।", "तुम्ही {n} वेगवेगळ्या गोष्टी सांगत आहात असे मला समजले{where}."),
    "issues_why": _t("These concerns need different departments.", "इनके लिए अलग-अलग विभाग हैं।", "यांसाठी वेगवेगळे विभाग आहेत."),
    "issues_same_dept": _t("Each one gets its own complaint number.", "हर एक का अपना शिकायत क्रमांक होगा।", "प्रत्येकाला स्वतःचा तक्रार क्रमांक मिळेल."),
    "issues_private": _t("The private concern will be handled separately and confidentially.", "निजी बात अलग से और गोपनीय रूप से देखी जाएगी।", "वैयक्तिक बाब स्वतंत्रपणे आणि गोपनीयपणे हाताळली जाईल."),
    "ask_issues": _t("Would you like to continue with both complaints?", "क्या आप दोनों शिकायतें जारी रखना चाहते हैं?", "तुम्हाला दोन्ही तक्रारी पुढे न्यायच्या आहेत का?"),
    "ask_issues_all": _t("Would you like to continue with all of them?", "क्या आप सभी शिकायतें जारी रखना चाहते हैं?", "तुम्हाला सर्व तक्रारी पुढे न्यायच्या आहेत का?"),
    "ask_related": _t("Are these problems happening because of the same incident, or are they separate problems?", "क्या ये समस्याएँ एक ही घटना के कारण हैं, या अलग-अलग समस्याएँ हैं?",
                      "या समस्या एकाच घटनेमुळे झाल्या आहेत, की त्या वेगवेगळ्या समस्या आहेत?"),
    "related_unsure": _t("That is all right. I will send it as one complaint, and an officer will check whether it needs two.", "कोई बात नहीं। मैं इसे एक शिकायत के रूप में भेजूँगा और अधिकारी देखेंगे कि दो चाहिए या नहीं।",
                         "हरकत नाही. मी ही एक तक्रार म्हणून पाठवेन आणि दोन हव्या आहेत का ते अधिकारी तपासतील."),
    "split_first": _t("I have made separate complaints. We start with this one; the next follows after it. You confirm each one yourself.", "मैंने अलग-अलग शिकायतें बनाई हैं। पहले यह, फिर अगली। हर एक की पुष्टि आप खुद करेंगे।",
                      "मी स्वतंत्र तक्रारी केल्या आहेत. आधी ही, नंतर पुढची. प्रत्येकीची पुष्टी तुम्ही स्वतः कराल."),
    "write_again": _t("Please write it again in your own words.", "कृपया इसे अपने शब्दों में फिर से लिखिए।", "कृपया ते तुमच्या शब्दांत पुन्हा लिहा."),
    "language": _t("Of course, we can continue in English.", "ज़रूर, हम हिंदी में बात करते हैं।", "नक्की, आपण मराठीत बोलू."),
}

CHOICE: dict[str, Lang3] = {
    "yes": _t("Yes", "हाँ", "होय"), "no": _t("No", "नहीं", "नाही"), "other": _t("Something else", "कुछ और", "दुसरे काही"),
    "s_today": _t("Today", "आज", "आज"), "s_days": _t("2 days", "2 दिन", "2 दिवस"), "s_week": _t("1 week", "1 हफ्ता", "1 आठवडा"), "s_month": _t("1 month", "1 महीना", "1 महिना"),
    "dunno": _t("I don't know", "पता नहीं", "माहीत नाही"),
    "discard": _t("Discard it", "इसे हटाएँ", "ही काढून टाका"), "keep": _t("Keep and continue", "रखें और जारी रखें", "ठेवा आणि पुढे चला"), "filed": _t("A registered complaint", "पहले से दर्ज शिकायत", "आधी नोंदवलेली तक्रार"),
    "fix_place": _t("Correct location", "स्थान ठीक करें", "ठिकाण दुरुस्त करा"), "start_new": _t("Start another complaint", "दूसरी शिकायत शुरू करें", "दुसरी तक्रार सुरू करा"),
    "cancel": _t("Cancel", "रद्द करें", "रद्द करा"), "find_service": _t("Find the right service", "सही सेवा खोजें", "योग्य सेवा शोधा"), "not_nanded": _t("Not in Nanded district", "नांदेड़ जिले में नहीं", "नांदेड जिल्ह्यात नाही"),
    "both": _t("Continue with both", "दोनों जारी रखें", "दोन्ही पुढे न्या"), "all": _t("Continue with all", "सभी जारी रखें", "सर्व पुढे न्या"),
    "only_private": _t("Continue with the private concern", "निजी बात जारी रखें", "वैयक्तिक बाब पुढे न्या"), "only": _t("Only: {label}", "केवल: {label}", "फक्त: {label}"),
    "one_private": _t("Keep it together as one private report", "एक ही निजी शिकायत रखें", "एकच खाजगी तक्रार ठेवा"), "edit": _t("Edit details", "जानकारी बदलें", "माहिती बदला"),
    "same_incident": _t("The same incident", "एक ही घटना", "एकच घटना"), "separate_problems": _t("Separate problems", "अलग-अलग समस्याएँ", "वेगवेगळ्या समस्या"), "not_sure": _t("I am not sure", "पक्का नहीं पता", "खात्री नाही"),
    "same": _t("Same complaint, add it", "इसी शिकायत में जोड़ें", "याच तक्रारीत जोडा"), "separate": _t("A different complaint", "अलग शिकायत", "वेगळी तक्रार"), "replace": _t("Replace the first one", "पहली की जगह यह", "पहिलीऐवजी ही"),
}
START: list[tuple[str, Lang3]] = [  # first choices when nothing is understood yet; each is an ordinary sentence
    ("garbage", _t("Garbage is not collected", "कचरा नहीं उठाया जाता", "कचरा उचलला जात नाही")), ("water", _t("No water supply", "पानी नहीं आता", "पाणी येत नाही")),
    ("road", _t("Pothole on the road", "सड़क पर गड्ढा है", "रस्त्यावर खड्डा आहे")), ("light", _t("The streetlight is off", "स्ट्रीट लाइट बंद है", "पथदिवा बंद आहे")),
    ("drain", _t("The drain is blocked", "नाली जाम है", "गटार तुंबले आहे"))]
DURATION = _t("Duration: {d}.", "अवधि: {d}।", "कालावधी: {d}.")
TALUKA_NAME = {"Nanded": "नांदेड", "Ardhapur": "अर्धापूर", "Mudkhed": "मुदखेड", "Bhokar": "भोकर", "Biloli": "बिलोली", "Degloor": "देगलूर", "Kandhar": "कंधार", "Loha": "लोहा", "Naigaon": "नायगाव",
               "Hadgaon": "हदगाव", "Kinwat": "किनवट", "Mahur": "माहूर", "Dharmabad": "धर्माबाद", "Umri": "उमरी", "Himayatnagar": "हिमायतनगर", "Mukhed": "मुखेड"}


def say(key: str, lang: str, **kw: str) -> str:
    text = SAY[key][lang if lang in ("mr", "hi") else "en"]
    for k, v in kw.items():  # not str.format: the values are the citizen's words
        text = text.replace("{" + k + "}", v)
    return text


def choice(key: str, lang: str) -> str:
    return CHOICE[key][lang if lang in ("mr", "hi") else "en"]
