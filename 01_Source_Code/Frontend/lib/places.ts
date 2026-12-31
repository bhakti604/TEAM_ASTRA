// The 16 talukas of the sample Nanded district (same list as the backend's services/geo.py).
export const TALUKAS: { value: string; mr: string; lat: number; lng: number }[] = [
  { value: "Nanded", mr: "नांदेड", lat: 19.15, lng: 77.31 },
  { value: "Ardhapur", mr: "अर्धापूर", lat: 19.28, lng: 77.38 },
  { value: "Mudkhed", mr: "मुदखेड", lat: 19.15, lng: 77.51 },
  { value: "Bhokar", mr: "भोकर", lat: 19.21, lng: 77.67 },
  { value: "Biloli", mr: "बिलोली", lat: 18.78, lng: 77.73 },
  { value: "Degloor", mr: "देगलूर", lat: 18.55, lng: 77.58 },
  { value: "Kandhar", mr: "कंधार", lat: 18.87, lng: 77.2 },
  { value: "Loha", mr: "लोहा", lat: 18.95, lng: 77.12 },
  { value: "Naigaon", mr: "नायगाव", lat: 18.95, lng: 77.55 },
  { value: "Hadgaon", mr: "हदगाव", lat: 19.5, lng: 77.66 },
  { value: "Kinwat", mr: "किनवट", lat: 19.62, lng: 78.2 },
  { value: "Mahur", mr: "माहूर", lat: 19.82, lng: 77.93 },
  { value: "Dharmabad", mr: "धर्माबाद", lat: 18.9, lng: 77.85 },
  { value: "Umri", mr: "उमरी", lat: 19.03, lng: 77.65 },
  { value: "Himayatnagar", mr: "हिमायतनगर", lat: 19.43, lng: 77.87 },
  { value: "Mukhed", mr: "मुखेड", lat: 18.7, lng: 77.37 },
];

export function talukaLabel(value: string | null, lang: "mr" | "hi" | "en"): string {
  if (!value) return "—";
  const t = TALUKAS.find((x) => x.value === value);
  return t && lang !== "en" ? `${t.mr} (${t.value})` : value;
}
