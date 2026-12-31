"""The last step before an officer sees anything: personal data is masked in every free-text field of the answer, whatever
code produced it and however old the row is. The database rows themselves are not changed.

Names of staff stay readable ("Asha Patil (supervisor) must step in"): they act in public office."""
import re
import time

from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.services.pii import mask_pii

TEXT_KEYS = {"raw_text", "description", "description_en", "note", "message", "summary", "reason", "resolution_text", "title", "progress_note", "instructions", "details", "explanation",
             "completion_note", "excerpt", "text", "finding", "summary_en", "previous_resolution", "last_reason", "decision_note", "hypothesis", "rationale", "value", "latest_message", "policy_rule",
             "checklist", "action", "cause", "instruction", "reply"}
_staff_names: tuple[float, re.Pattern | None] = (0.0, None)


def _staff() -> re.Pattern | None:
    global _staff_names
    if time.monotonic() - _staff_names[0] > 30 or _staff_names[0] == 0:
        from app.db.models import Officer
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            names = [n for n in db.scalars(select(Officer.name)) if n and len(n) > 3]
        _staff_names = (time.monotonic(), re.compile("|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))) if names else None)
    return _staff_names[1]


def mask_text(text: str) -> str:
    if len(text) < 4:
        return text
    if not (staff := _staff()) or not staff.search(text):
        return mask_pii(text)[0]
    out, last = [], 0
    for m in staff.finditer(text):
        out += [mask_pii(text[last:m.start()])[0], m.group(0)]
        last = m.end()
    return "".join([*out, mask_pii(text[last:])[0]])


def clean(value, key: str | None = None):
    if isinstance(value, dict):
        return {k: clean(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v, key) for v in value]
    return mask_text(value) if isinstance(value, str) and key in TEXT_KEYS else value


class CleanJSON(JSONResponse):
    def render(self, content) -> bytes:
        return super().render(clean(content))
