// Citizens see six simple picture groups. The 30 official categories stay on the server; this file only chooses the
// picture and the Marathi / Hindi name for a category name the server sends.
import type { Lang } from "./api";

export type Family = "garbage" | "water" | "drain" | "road" | "light" | "safety" | "other";
type T = Record<Lang, string>;
const L = (mr: string, hi: string, en: string): T => ({ mr, hi, en });

export const FAMILY: Record<Family, { name: T; tile: string }> = {
  garbage: { name: L("कचरा", "कचरा", "Garbage"), tile: "bg-cat-garbage" },
  water: { name: L("पाणी", "पानी", "Water"), tile: "bg-cat-water" },
  drain: { name: L("गटार", "नाली", "Drain"), tile: "bg-cat-drain" },
  road: { name: L("रस्ता", "सड़क", "Road"), tile: "bg-cat-road" },
  light: { name: L("पथदिवा", "स्ट्रीट लाइट", "Streetlight"), tile: "bg-cat-light" },
  safety: { name: L("सुरक्षा", "सुरक्षा", "Safety"), tile: "bg-cat-safety" },
  other: { name: L("इतर", "अन्य", "Other"), tile: "bg-brand-50" },
};
export const SHORTCUTS = ["garbage", "water", "drain", "road", "light", "safety"] as const;

/** One tap on a picture asks "what exactly?". Each answer is an ordinary first sentence for the normal intake. */
export const COMMON: Record<(typeof SHORTCUTS)[number], T[]> = {
  garbage: [
    L("कचरा उचलला जात नाही.", "कचरा नहीं उठाया जा रहा है।", "Garbage is not being collected."),
    L("उघड्यावर कचरा टाकला जात आहे.", "खुले में कचरा फेंका जा रहा है।", "Garbage is being dumped in the open."),
  ],
  water: [
    L("पाण्याची पाईपलाईन गळत आहे.", "पानी की पाइपलाइन से रिसाव हो रहा है।", "The water pipeline is leaking."),
    L("पाणी नियमित येत नाही.", "पानी नियमित नहीं आता।", "The water supply is irregular."),
    L("नळाला घाण पाणी येते.", "नल से गंदा पानी आता है।", "Dirty water comes from the tap."),
  ],
  drain: [
    L("गटार तुंबले आहे.", "नाली जाम है।", "The drain is blocked."),
    L("पावसाचे पाणी साचून पूर आला आहे.", "बारिश का पानी भरकर बाढ़ आ गई है।", "Rain water has flooded the area."),
  ],
  road: [
    L("रस्त्यावर मोठा खड्डा आहे.", "सड़क पर बड़ा गड्ढा है।", "There is a big pothole on the road."),
    L("पदपथ तुटला आहे.", "फुटपाथ टूटा हुआ है।", "The footpath is broken."),
  ],
  light: [
    L("पथदिवा बंद आहे.", "स्ट्रीट लाइट बंद है।", "The streetlight is not working."),
    L("विजेची तार उघडी पडली आहे.", "बिजली का तार खुला पड़ा है।", "An electric wire is exposed."),
  ],
  safety: [
    L("एका महिलेला त्रास दिला जात आहे.", "एक महिला को परेशान किया जा रहा है।", "A woman is being harassed."),
    L("एका मुलाच्या सुरक्षेची काळजी वाटते.", "एक बच्चे की सुरक्षा की चिंता है।", "I am worried about a child's safety."),
    L("मला धमकी दिली जात आहे.", "मुझे धमकी दी जा रही है।", "I am being threatened."),
  ],
};

/** Marathi and Hindi names of the official subcategories. A category added by a later policy shows its own name. */
const NAMES: Record<string, [Family, string, string]> = {
  "Potholes / damaged roads": ["road", "खड्डे / खराब रस्ता", "गड्ढे / खराब सड़क"],
  "Footpath / sidewalk damage": ["road", "तुटलेला पदपथ", "टूटा फुटपाथ"],
  "Pipeline leakage": ["water", "पाईपलाईन गळती", "पाइपलाइन रिसाव"],
  "Irregular water supply": ["water", "अनियमित पाणीपुरवठा", "अनियमित जल आपूर्ति"],
  "Water quality concern": ["water", "पाण्याची गुणवत्ता", "पानी की गुणवत्ता"],
  "Missed waste collection": ["garbage", "कचरा उचलला नाही", "कचरा नहीं उठा"],
  "Open dumping / litter": ["garbage", "उघड्यावर कचरा", "खुले में कचरा"],
  "Blocked drainage": ["drain", "तुंबलेले गटार", "जाम नाली"],
  "Streetlight not working": ["light", "बंद पथदिवा", "बंद स्ट्रीट लाइट"],
  "Exposed wire / electrical hazard": ["safety", "उघडी वीजतार / विजेचा धोका", "खुला तार / बिजली का खतरा"],
  "Public health centre facility issue": ["other", "आरोग्य केंद्रातील सुविधा", "स्वास्थ्य केंद्र की सुविधा"],
  "Unsafe public sanitation condition": ["garbage", "अस्वच्छ सार्वजनिक जागा", "अस्वच्छ सार्वजनिक स्थान"],
  "Delayed certificate / record service": ["other", "दाखल्यास उशीर", "प्रमाणपत्र में देरी"],
  "Land record correction request": ["other", "जमीन नोंदीत दुरुस्ती", "भूमि अभिलेख सुधार"],
  "Gram panchayat service issue": ["other", "ग्रामपंचायत सेवा", "ग्राम पंचायत सेवा"],
  "Public park / public space maintenance": ["other", "उद्यान / सार्वजनिक जागा", "उद्यान / सार्वजनिक स्थान"],
  "Women safety / harassment concern": ["safety", "महिला सुरक्षा", "महिला सुरक्षा"],
  "Child safety / protection concern": ["safety", "बाल सुरक्षा", "बाल सुरक्षा"],
  "Welfare scheme application delay": ["other", "योजनेच्या अर्जास उशीर", "योजना आवेदन में देरी"],
  "Government school infrastructure issue": ["other", "शासकीय शाळेतील सुविधा", "सरकारी स्कूल की सुविधा"],
  "Bus stop / public transport facility issue": ["other", "बस थांबा / वाहतूक सुविधा", "बस स्टॉप / परिवहन सुविधा"],
  "Agricultural extension service request": ["other", "कृषी सेवा", "कृषि सेवा"],
  "Irrigation support / canal maintenance": ["water", "सिंचन / कालवा दुरुस्ती", "सिंचाई / नहर रखरखाव"],
  "Veterinary service access issue": ["other", "पशुवैद्यकीय सेवा", "पशु चिकित्सा सेवा"],
  "Ration shop service grievance": ["other", "रेशन दुकान सेवा", "राशन दुकान सेवा"],
  "Threat / immediate public safety concern": ["safety", "धमकी / सार्वजनिक सुरक्षा", "धमकी / सार्वजनिक सुरक्षा"],
  "Localised flooding / storm damage": ["drain", "पूर / वादळाचे नुकसान", "बाढ़ / तूफ़ान से नुकसान"],
  "Complaint routed to wrong department": ["other", "चुकीच्या विभागाकडे गेलेली तक्रार", "गलत विभाग को गई शिकायत"],
  "Repeated unresolved civic issue": ["other", "वारंवार न सुटलेली समस्या", "बार-बार अनसुलझी समस्या"],
  "Confidential medical-service access concern": ["safety", "गोपनीय वैद्यकीय सेवा", "गोपनीय चिकित्सा सेवा"],
};

const WORDS: [Family, RegExp][] = [
  ["safety", /harass|threat|child|women|woman|exposed|electrical hazard|confidential|safety/i],
  ["drain", /drain|sewer|gutter|flood/i],
  ["garbage", /garbage|waste|litter|dump|sanitation/i],
  ["water", /water|pipe|leak|canal|irrigation/i],
  ["light", /street ?light|lamp/i],
  ["road", /road|pothole|footpath|sidewalk/i],
];

/** The offline assistant answers with the official id (C001 to C030, the order of the list above). */
const official = (name: string) => (/^C0\d\d$/.test(name) ? Object.keys(NAMES)[Number(name.slice(1)) - 1] ?? name : name);

/** Picture group for an official name or for the assistant's short English guess. */
export function familyOf(name: string | null | undefined): Family {
  if (!name) return "other";
  return NAMES[official(name)]?.[0] ?? WORDS.find(([, re]) => re.test(name))?.[0] ?? "other";
}

export function categoryName(name: string | null | undefined, lang: Lang): string {
  if (!name) return FAMILY.other.name[lang];
  const o = official(name);
  const n = NAMES[o];
  return lang === "en" || !n ? o : lang === "mr" ? n[1] : n[2];
}
