"""Offline mode (no Gemini key): honest, trilingual and safe. The sentences here were written for these tests;
they are not taken from eval/unseen_60.jsonl, which stays a held-out set."""
import io
import wave

import numpy as np
import pytest

from app.config import settings
from app.services import llm as llm_mod
from app.services.offline_ai import (OfflineEmbedder, OfflineRulesLLM, OfflineUnsupported, classify_offline,
                                     detect_language, plan_question)


@pytest.mark.parametrize("text,expected", [
    ("There is a deep pothole outside the bank", "C001"), ("बँकेसमोर रस्त्यावर मोठा खड्डा आहे", "C001"), ("बैंक के सामने सड़क पर गड्ढा है", "C001"),
    ("Water pipe burst near the temple", "C003"), ("मंदिराजवळ पाईप फुटली आहे", "C003"),
    ("No water in our lane since Monday", "C004"), ("हमारे मोहल्ले में पानी नहीं आ रहा", "C004"),
    ("Tap water is contaminated", "C005"), ("नळाला गढूळ पाणी येत आहे", "C005"),
    ("The garbage was not collected this week", "C006"), ("People dump garbage in the open plot", "C007"),
    ("गटार तुंबले आहे", "C008"), ("नाली जाम है", "C008"), ("Street light is off", "C009"), ("पथदिवे बंद आहेत", "C009"),
    ("The PHC has no doctor", "C011"), ("सार्वजनिक शौचालय खूप घाण आहे", "C012"), ("Income certificate is pending", "C013"),
    ("सातबारा मध्ये चूक आहे", "C014"), ("शाळेचे छत तुटले आहे", "C020"), ("राशन की दुकान बंद रहती है", "C025"), ("कालव्याचे पाणी सोडले नाही", "C023"),
])
def test_offline_classifier_three_languages(text, expected):
    assert classify_offline(text)[0] == expected


def test_unknown_problem_is_not_guessed():
    assert classify_offline("Something is wrong, please look into it")[0] is None


@pytest.mark.parametrize("text,lang", [("गटार तुंबले आहे", "mr"), ("नाली जाम है", "hi"), ("Drain is blocked", "en"), ("yahan paani nahi aa raha hai", "mixed")])
def test_language(text, lang):
    assert detect_language(text) == lang


def test_same_problem_is_similar_across_languages_and_different_problems_are_not():
    e = OfflineEmbedder()
    v = e.embed(["The drain is blocked and overflowing near the market", "बाजाराजवळ गटार तुंबले आहे आणि ओसंडून वाहत आहे",
                 "बाज़ार के पास नाली जाम है और उफन रही है", "The streetlight near the market is not working", "बाजाराजवळ मोठा खड्डा पडला आहे"])
    same = [float(np.dot(v[0], v[1])), float(np.dot(v[0], v[2])), float(np.dot(v[1], v[2]))]
    other = [float(np.dot(v[0], v[3])), float(np.dot(v[1], v[4])), float(np.dot(v[3], v[4]))]
    assert min(same) > max(other) + 0.2, (same, other)
    assert min(same) >= e.dup_floor + 0.67 * (e.dup_ceiling - e.dup_floor), same  # links when the locality matches
    assert max(other) < e.dup_floor + 0.3 * (e.dup_ceiling - e.dup_floor), other


@pytest.fixture
def offline(monkeypatch):
    from app.services import embeddings

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "embedding_provider", "gemini")
    monkeypatch.setattr(settings, "google_api_key", "")
    llm_mod._configured_llm.cache_clear()
    embeddings._configured_embedder.cache_clear()
    yield
    llm_mod._configured_llm.cache_clear()
    embeddings._configured_embedder.cache_clear()


def _wav() -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(b"\x10\x01" * 8000)
    return b.getvalue()


def test_voice_without_a_key_is_a_clear_error_never_a_fake_transcript(client, offline):
    r = client.post("/api/stt", files={"file": ("a.wav", _wav(), "audio/wav")})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "voice_unavailable"
    assert client.get("/api/health").json()["voice"] is False
    with pytest.raises(OfflineUnsupported):
        OfflineRulesLLM().generate(system="", prompt="", schema=llm_mod.BaseModel, task="transcribe", media=(b"x", "audio/wav"))


def test_bytes_that_are_not_words_are_rejected(client):
    from app.api.speech import is_speech_text

    assert client.post("/api/stt", files={"file": ("a.wav", _wav(), "audio/wav")}).status_code == 503
    assert not is_speech_text("RIFF$}\x00\x00WAVEfmt") and not is_speech_text("  ") and not is_speech_text("12 ... 34")
    assert is_speech_text("गटार तुंबले आहे")


def test_marathi_complaint_end_to_end_offline(client, offline):
    d = client.post("/api/intake/draft", json={"text": "गटार तुंबले आहे, घाण पाणी रस्त्यावर येत आहे", "language_hint": "mr"}).json()
    assert d["follow_up_question"].startswith("ही समस्या")  # asked in Marathi
    d = client.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "मुखेड तालुका"}).json()
    assert d["draft"]["taluka"] == "Mukhed" and "already asked" not in str(d["draft"])
    s = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}).json()
    assert s["grievance"]["category_id"] == "C008"
    assert "automatic keywords" in s["grievance"]["description"].lower()
    models = {p["model"] for p in s["why"]["agent_path"] if p["agent"] == "ClassifierAgent"}
    assert models == {"offline-rules-v2"}


@pytest.mark.parametrize("q,must", [
    ("Which department breaches the SLA most?", ["department_name", "breached_sla", "v_history"]),
    ("How many complaints in Loha last 30 days?", ["taluka = 'Loha'", "v_grievances", "-30 days"]),
    ("Average days to resolve drainage complaints by taluka", ["days_taken", "C008", "taluka"]),
    ("Show the monthly trend of complaints in 2025", ["%Y-%m", "'2025'"]),
    ("Which taluka has the most open complaints now?", ["v_grievances", "NOT IN"]),
])
def test_ask_offline_builds_a_query_for_the_question(client, offline, q, must):
    r = client.post("/api/ask", json={"question": q})
    assert r.status_code == 200, r.text
    assert all(m in r.json()["sql"] for m in must), r.json()["sql"]


def test_ask_offline_says_when_it_does_not_understand(client, offline):
    r = client.post("/api/ask", json={"question": "Write me a poem about the river"})
    assert r.status_code == 422 and "Offline mode understands" in r.json()["detail"]
    with pytest.raises(OfflineUnsupported):
        plan_question("What is the collector's phone number?")


def test_copilot_offline_replies_in_the_citizens_language_with_helplines(client, offline):
    d = client.post("/api/intake/draft", json={"text": "एक आदमी रोज़ लड़कियों का पीछा करता है, नांदेड"}).json()
    g = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}).json()["grievance"]
    r = client.post(f"/api/grievances/{g['id']}/draft-reply", json={"officer_id": "x"}).json()
    assert r["sensitive"] and "112" in r["reply"] and "1098" in r["reply"] and "शिकायत" in r["reply"] and "पीछा" not in r["reply"]


@pytest.mark.parametrize("text", [
    "Men on the corner whistle and pass comments on women walking home", "A drunk man troubles my sister at the market",
    "त्या मुलीला रोज रस्त्यात त्रास देतात, ती घाबरली आहे", "कुछ लड़के छात्राओं की फोटो खींचते हैं", "The owner beats a child working in the hotel",
    "They are marrying off a 15-year-old next week", "हॉटेलमध्ये लहान मुलाला कामाला ठेवले आहे", "पड़ोस में नाबालिग की शादी हो रही है",
])
def test_person_at_risk_is_sensitive_however_it_is_worded(text):
    from app.services.safety_terms import sensitive_matches

    assert sensitive_matches(text), text


@pytest.mark.parametrize("text", [
    "The women's toilet at the bus stand is dirty", "School roof is broken, children sit outside", "महिला शौचालय बंद आहे",
    "Garbage near the girls' hostel is not collected", "बच्चों के पार्क में झूला टूटा है", "Drain blocked near the primary school",
])
def test_ordinary_complaints_that_mention_women_or_children_stay_ordinary(text):
    from app.services.safety_terms import sensitive_matches

    assert not sensitive_matches(text), text


def test_locality_in_devanagari_is_recognised():
    from app.services.geo import find_locality_in_text

    places = ["Taroda", "Itwara", "Shivaji Nagar", "Vazirabad", "Malegaon"]
    assert find_locality_in_text("तरोडा येथे गटार तुंबले", places) == "Taroda"
    assert find_locality_in_text("इतवारा में नाली जाम", places) == "Itwara"
    assert find_locality_in_text("शिवाजी नगर मध्ये कचरा", places) == "Shivaji Nagar"
    assert find_locality_in_text("गावात कचरा साचला आहे", places) is None


def test_different_localities_are_never_merged(client, offline):
    def file(text):
        d = client.post("/api/intake/draft", json={"text": text}).json()
        return client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}).json()["grievance"]
    a = file("Drain is blocked and overflowing in Itwara, Nanded")
    b = file("तरोडा, नांदेड येथे गटार तुंबले आहे, पाणी ओसंडत आहे")
    c = file("इतवारा, नांदेड में नाली जाम है, पानी उफन रहा है")
    ids = {x["id"]: client.get(f"/api/grievances/{x['id']}").json()["incident_id"] for x in (a, b, c)}
    assert ids[a["id"]] == ids[c["id"]] is not None and ids[b["id"]] != ids[a["id"]]
