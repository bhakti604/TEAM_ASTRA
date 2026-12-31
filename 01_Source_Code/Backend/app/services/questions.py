"""The extra intake questions of the active policy, and the citizen's answers.

The question text comes from fields.csv. Known questions also have a Marathi and Hindi wording; a question we have never
seen is shown exactly as the policy wrote it, so a new field works without a code change."""
from sqlalchemy.orm import Session

from app.db.models import Grievance
from app.services import policy
from app.services.audit_chain import append_audit
from app.services.pii import mask_pii
from app.services.policy_pack import Field
from app.services.security import log_refused
from app.services.untrusted import split_instructions
from app.utils import utcnow

# field_id -> (the English prompt this wording belongs to, Marathi, Hindi)
PROMPTS = {
    "landmark": ("Nearest public landmark", "जवळचे सार्वजनिक ठिकाण (खूण)", "पास की सार्वजनिक जगह (पहचान)"),
    "affected_sites": ("How many sites are affected?", "किती ठिकाणी ही समस्या आहे?", "कितनी जगहों पर यह समस्या है?"),
    "recurring": ("Has this happened before?", "असे आधी झाले आहे का?", "क्या ऐसा पहले हुआ है?"),
    "impact": ("How widespread is the issue?", "समस्या किती भागात आहे?", "समस्या कितने इलाके में है?"),
    "time_band": ("When did it occur?", "हे कधी घडले?", "यह कब हुआ?"),
    "access_blocked": ("Is access blocked?", "रस्ता किंवा प्रवेश बंद आहे का?", "क्या रास्ता या प्रवेश बंद है?"),
    "days_seen": ("How many days has it persisted?", "किती दिवसांपासून ही समस्या आहे?", "कितने दिनों से यह समस्या है?"),
    "channel": ("Preferred reply channel", "उत्तर कसे हवे?", "जवाब कैसे चाहिए?"),
}
OPTIONS = {
    "single": ("Single place", "एकच ठिकाण", "एक ही जगह"), "street": ("Street", "रस्ता / गल्ली", "गली"), "area": ("Whole area", "संपूर्ण परिसर", "पूरा इलाका"),
    "district": ("District", "जिल्हा", "ज़िला"), "morning": ("Morning", "सकाळी", "सुबह"), "afternoon": ("Afternoon", "दुपारी", "दोपहर"),
    "night": ("Night", "रात्री", "रात"), "portal": ("This portal", "हे पोर्टल", "यह पोर्टल"), "sms": ("SMS", "SMS", "SMS"), "email": ("Email", "ईमेल", "ईमेल"),
}
_L = {"mr": 1, "hi": 2}


def _text(f: Field, lang: str) -> str:
    known = PROMPTS.get(f.field_id)
    return known[_L[lang]] if known and lang in _L and known[0] == f.prompt else f.prompt


def question(f: Field, lang: str = "en", problem: str | None = None) -> dict:
    return {"field_id": f.field_id, "prompt": _text(f, lang), "type": f.type, "problem": problem,
            "min": f.bounds[0] if f.bounds else None, "max": f.bounds[1] if f.bounds else None,
            "options": [{"value": o, "label": OPTIONS.get(o, (o, o, o))[_L.get(lang, 0)]} for o in f.options]}


def pending(db: Session, g: Grievance, lang: str = "en") -> list[dict]:
    fields = policy.active(db).fields
    return [question(fields[p["field_id"]], lang, p["problem"]) for p in g.pending_fields or [] if p["field_id"] in fields]


def save_answers(db: Session, g: Grievance, answers: dict, *, by: str = "CITIZEN", officer: str | None = None) -> list[dict]:
    """Store the valid answers; returns what is still missing or invalid. Text answers are masked like a complaint."""
    pack = policy.active(db)
    required = pack.categories[g.category_id].required_fields if g.category_id in pack.categories else ()
    clean, rejected = {}, []
    for fid in required:
        if fid not in answers:
            continue
        v = answers[fid]
        if isinstance(v, str) and pack.fields[fid].type == "text":
            v, refused = split_instructions(mask_pii(v.strip()[:300])[0])
            log_refused(db, g, refused, f"answer to {fid}")
        if problem := pack.fields[fid].problem({fid: v}):
            rejected.append({"field_id": fid, "problem": problem})
        else:
            clean[fid] = v
    if clean:
        g.answers = {**(g.answers or {}), **clean}
        g.pending_fields = pack.field_problems(g.category_id, g.answers) or None
        policy.add_event(db, g, "ANSWERS", f"answers:{g.id}:{utcnow().isoformat()}", f"Answered: {', '.join(clean)}", {"fields": list(clean), "by": by})
        append_audit(db, actor=by, agent=officer, tool="answer_questions", record_id=g.id, trace_id=g.trace_id,
                     summary=f"Answered {', '.join(clean)}; still open: {', '.join(p['field_id'] for p in g.pending_fields or []) or 'none'}")
    return rejected
