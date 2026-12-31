"""A policy version as data: parse the four files, validate them, and answer "what does this policy say about this
case?". Pure code, no database, so the same function serves live cases, the import check and the supplied test cases.

Files (one folder = one complete version):
  grievance_category_master.csv   categories, default department, SLA, safety flags, required questions, evidence mode
  department_directory.csv        departments and their webhook ids
  local_rules.csv                 at most one row per (category, taluka): replaces department and SLA, may ADD review
  fields.csv                      extra intake questions
policy_cases.csv is test data: read_folder never opens it.
"""
import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from app.services.geo import TALUKA_COORDS

FILES = {"categories": "grievance_category_master.csv", "departments": "department_directory.csv",
         "rules": "local_rules.csv", "fields": "fields.csv"}
COLUMNS = {
    "categories": ["category_id", "category", "subcategory", "responsible_department_id", "responsible_department", "default_assignee",
                   "sla_days", "sensitive", "identity_hiding", "default_priority", "auto_resolution_allowed", "policy_note", "required_fields"],
    "departments": ["department_id", "department_name", "service_scope", "jurisdiction_type", "jurisdiction_mapping", "contact_email_demo",
                    "contact_channel", "mock_webhook_id", "is_real_contact", "notes"],
    "rules": ["category_id", "taluka", "department_id", "sla_days", "require_review"],
    "fields": ["field_id", "prompt", "type", "constraint"],
}
KEYS = {"categories": ("category_id",), "departments": ("department_id",), "rules": ("category_id", "taluka"), "fields": ("field_id",)}
PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
FIELD_TYPES = {"text", "integer", "boolean", "enum"}
EVIDENCE_MODES = {"before_after", "officer_note"}
DEFAULT_ESCALATION = (24, 12)  # hours for the supervisor and the senior officer, before V4 states them
MAX_FILE_BYTES = 2_000_000


class PolicyError(ValueError):
    """The import cannot be used. `errors` = [{file, row, column, message}]; never contains citizen data."""

    def __init__(self, errors: list[dict]):
        super().__init__("; ".join(e["message"] for e in errors[:3]))
        self.errors = errors


def version_number(version: str) -> int:
    m = re.fullmatch(r"V([1-9]\d{0,3})", version or "")
    if not m:
        raise PolicyError([{"file": None, "row": None, "column": None, "message": "The version must look like V2, V3 or V4"}])
    return int(m.group(1))


def read_csv(kind: str, data: bytes) -> list[dict]:
    """Rows as {column: text}, plus "_row" = line number in the file (the header is row 1)."""
    name = FILES[kind]

    def bad(message, row=None, column=None):
        raise PolicyError([{"file": name, "row": row, "column": column, "message": message}])

    if len(data) > MAX_FILE_BYTES:
        bad(f"{name} is too large to be a policy file")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        bad(f"{name} is not UTF-8 text")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = [h.strip() for h in reader.fieldnames or []]
    if missing := [c for c in COLUMNS[kind] if c not in header]:
        bad(f"{name} is missing the column(s): {', '.join(missing)}", 1)
    if len(set(header)) != len(header):
        bad(f"{name} repeats a column name", 1)
    rows = []
    for r in reader:
        if None in r or any(v is None for v in r.values()):
            bad(f"{name} row {reader.line_num}: the number of columns does not match the header", reader.line_num)
        rows.append({k.strip(): v.strip() for k, v in r.items()} | {"_row": reader.line_num})
    if not rows and kind != "rules":
        bad(f"{name} has no rows")
    return rows


def read_folder(folder: Path, replace: dict[str, Path] | None = None) -> dict[str, bytes]:
    return {kind: (replace or {}).get(kind, folder / name).read_bytes() for kind, name in FILES.items()}


def parse_files(files: dict[str, bytes]) -> dict[str, list[dict]]:
    if missing := [FILES[k] for k in FILES if k not in files]:
        raise PolicyError([{"file": m, "row": None, "column": None, "message": f"{m} is missing: the four files are activated together"}
                           for m in missing])
    raw, errors = {}, []
    for kind in FILES:
        try:
            raw[kind] = read_csv(kind, files[kind])
        except PolicyError as e:
            errors += e.errors
    if errors:
        raise PolicyError(errors)
    return raw


def checksum(raw: dict[str, list[dict]]) -> str:
    """Of the content, not the bytes: line endings or row order do not make it a different policy."""
    norm = {k: sorted(json.dumps({c: v for c, v in r.items() if c != "_row"}, sort_keys=True) for r in rows) for k, rows in raw.items()}
    return hashlib.sha256(json.dumps(norm, sort_keys=True).encode()).hexdigest()


def talukas_of(mapping: str) -> list[str]:
    tail = mapping.split(":", 1)[1] if ":" in mapping else mapping
    return [t.strip() for t in tail.split(";") if t.strip()]


# ---------- the parsed policy ----------
@dataclass(frozen=True)
class Field:
    field_id: str
    prompt: str
    type: str
    constraint: str = ""

    @property
    def options(self) -> list[str]:
        return self.constraint.split("|") if self.type == "enum" else []

    @property
    def bounds(self) -> tuple[int, int] | None:
        m = re.fullmatch(r"(-?\d+)\.\.(-?\d+)", self.constraint)
        return (int(m.group(1)), int(m.group(2))) if self.type == "integer" and m else None

    def problem(self, answers: dict) -> str | None:
        """None when the answer is fine, else "missing" or "invalid"."""
        v = answers.get(self.field_id)
        if v is None or (isinstance(v, str) and not v.strip()):
            return "missing"
        if self.type == "text":
            ok = isinstance(v, str)
        elif self.type == "integer":
            ok = isinstance(v, int) and not isinstance(v, bool) and (self.bounds is None or self.bounds[0] <= v <= self.bounds[1])
        elif self.type == "boolean":
            ok = isinstance(v, bool)
        else:
            ok = isinstance(v, str) and v in self.options
        return None if ok else "invalid"


@dataclass(frozen=True)
class Cat:
    category_id: str
    department_id: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    auto_resolution_allowed: bool
    default_priority: str
    required_fields: tuple[str, ...] = ()
    evidence_mode: str | None = None
    escalation_hours: tuple[int, int] = DEFAULT_ESCALATION


@dataclass(frozen=True)
class Effective:
    """What the policy says about one (category, taluka)."""

    department_id: str
    sla_days: int
    review_required: bool
    local_review: bool      # the review comes from a local rule (the master flags alone would not need it)
    protected: bool         # identity and exact place are hidden
    required_fields: tuple[str, ...]
    evidence_mode: str | None
    escalation_hours: tuple[int, int]
    local_rule: bool

    def due(self, submitted: datetime | date) -> datetime | date:
        return submitted + timedelta(days=self.sla_days)


@dataclass
class Pack:
    version: str
    categories: dict[str, Cat]
    departments: dict[str, str]                       # id -> name
    rules: dict[tuple[str, str], tuple[str, int, bool]] = field(default_factory=dict)
    fields: dict[str, Field] = field(default_factory=dict)

    def effective(self, category_id: str | None, taluka: str | None) -> Effective | None:
        c = self.categories.get(category_id or "")
        if c is None:
            return None
        dept, sla, local_review = c.department_id, c.sla_days, False
        rule = self.rules.get((c.category_id, taluka or ""))
        if rule:
            dept, sla, local_review = rule
        master_review = c.sensitive or c.identity_hiding or not c.auto_resolution_allowed
        # A local rule can only ADD review. require_review=False never removes a protection of the master.
        return Effective(dept, sla, master_review or local_review, local_review and not master_review, c.sensitive or c.identity_hiding,
                         c.required_fields, c.evidence_mode, c.escalation_hours, rule is not None)

    def field_problems(self, category_id: str | None, answers: dict | None) -> list[dict]:
        c = self.categories.get(category_id or "")
        out = []
        for fid in c.required_fields if c else ():
            if p := self.fields[fid].problem(answers or {}):
                out.append({"field_id": fid, "problem": p})
        return out


def _int(v: str) -> int | None:
    return int(v) if re.fullmatch(r"-?\d+", v) else None


def build(version: str, raw: dict[str, list[dict]], *, must_keep: dict[str, set[str]] | None = None) -> Pack:
    """Validate everything, then return the policy. Raises PolicyError with EVERY problem found (file, row, cause).
    must_keep: ids that existing cases or history still refer to, so a new version may not drop them."""
    version_number(version)
    errors: list[dict] = []

    def err(kind: str, r: dict | None, column: str | None, message: str) -> None:
        row = r.get("_row") if r else None
        errors.append({"file": FILES[kind], "row": row, "column": column,
                       "message": f"{FILES[kind]}{f' row {row}' if row else ''}: {message}"})

    def boolean(kind, r, col):
        if r[col] not in ("True", "False"):
            err(kind, r, col, f"{col} must be True or False, not '{r[col][:20]}'")
        return r[col] == "True"

    def days(kind, r, col="sla_days"):
        n = _int(r[col])
        if n is None or n <= 0:
            err(kind, r, col, f"{col} must be a whole number of days above 0, not '{r[col][:20]}'")
            return 1
        return n

    for kind, keys in KEYS.items():
        seen: dict[tuple, int] = {}
        for r in raw[kind]:
            key = tuple(r[k] for k in keys)
            if not all(key):
                err(kind, r, keys[0], f"{' and '.join(keys)} must not be empty")
            elif key in seen:
                err(kind, r, keys[0], f"duplicate {' + '.join(keys)} {' / '.join(key)} (first used in row {seen[key]})")
            seen.setdefault(key, r.get("_row"))

    departments, hooks = {}, {}
    for r in raw["departments"]:
        if not r["department_name"] or not r["mock_webhook_id"]:
            err("departments", r, "department_name", "department_name and mock_webhook_id must not be empty")
        elif hooks.setdefault(r["mock_webhook_id"], r["department_id"]) != r["department_id"]:
            err("departments", r, "mock_webhook_id", f"{r['mock_webhook_id']} is already used by {hooks[r['mock_webhook_id']]}")
        boolean("departments", r, "is_real_contact")
        departments[r["department_id"]] = r["department_name"]

    fields = {}
    for r in raw["fields"]:
        f = Field(r["field_id"], r["prompt"], r["type"], r["constraint"])
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", f.field_id):
            err("fields", r, "field_id", f"field_id '{f.field_id[:40]}' must be lower-case letters, digits and _")
        if not f.prompt:
            err("fields", r, "prompt", f"{f.field_id} has no question text")
        if f.type not in FIELD_TYPES:
            err("fields", r, "type", f"{f.field_id} has the unknown type '{f.type[:20]}' (allowed: {', '.join(sorted(FIELD_TYPES))})")
        elif f.type == "integer" and (f.bounds is None or f.bounds[0] > f.bounds[1]):
            err("fields", r, "constraint", f"{f.field_id} needs a range like 1..500, not '{f.constraint[:30]}'")
        elif f.type == "enum" and (len(f.options) < 2 or not all(f.options) or len(set(f.options)) != len(f.options)):
            err("fields", r, "constraint", f"{f.field_id} needs different choices separated by |, not '{f.constraint[:60]}'")
        fields[f.field_id] = f

    categories = {}
    for r in raw["categories"]:
        cid = r["category_id"]
        if r["responsible_department_id"] not in departments:
            err("categories", r, "responsible_department_id", f"{cid} names the department {r['responsible_department_id'] or '(empty)'}, which is not in {FILES['departments']}")
        elif r["responsible_department"] != departments[r["responsible_department_id"]]:
            err("categories", r, "responsible_department", f"{cid}: the department name does not match {r['responsible_department_id']}")
        if not r["category"] or not r["subcategory"]:
            err("categories", r, "subcategory", f"{cid} has no name")
        sla = days("categories", r)
        sens, hide, auto = (boolean("categories", r, c) for c in ("sensitive", "identity_hiding", "auto_resolution_allowed"))
        if (sens or hide) and auto:
            err("categories", r, "auto_resolution_allowed", f"{cid} is protected (sensitive or identity-hiding), so auto_resolution_allowed must be False: "
                                                            "a protected case may never be closed automatically")
        if r["default_priority"] not in PRIORITIES:
            err("categories", r, "default_priority", f"{cid} has the unknown priority '{r['default_priority'][:20]}'")
        req = tuple(x.strip() for x in r["required_fields"].split("|")) if r.get("required_fields") else ()
        for x in req:
            if x not in fields:
                err("categories", r, "required_fields", f"{cid} asks for the field '{x[:40]}', which is not in {FILES['fields']}")
        if len(set(req)) != len(req):
            err("categories", r, "required_fields", f"{cid} lists the same field twice")
        mode = None
        if "evidence_mode" in r:
            mode = r["evidence_mode"]
            if mode not in EVIDENCE_MODES:
                err("categories", r, "evidence_mode", f"{cid} has the unknown evidence_mode '{mode[:20]}' (allowed: before_after, officer_note)")
        hours = DEFAULT_ESCALATION
        if "escalation_hours" in r:
            parts = [_int(x) for x in r["escalation_hours"].split("|")]
            if len(parts) != 2 or any(x is None or x <= 0 for x in parts):
                err("categories", r, "escalation_hours", f"{cid} needs escalation_hours like 24|12 (hours above 0), not '{r['escalation_hours'][:20]}'")
            else:
                hours = (parts[0], parts[1])
        categories[cid] = Cat(cid, r["responsible_department_id"], sla, sens, hide, auto, r["default_priority"], req, mode, hours)

    rules = {}
    for r in raw["rules"]:
        if r["category_id"] not in categories:
            err("rules", r, "category_id", f"unknown category {r['category_id']}")
        if r["taluka"] not in TALUKA_COORDS:
            err("rules", r, "taluka", f"unknown taluka '{r['taluka'][:40]}'")
        if r["department_id"] not in departments:
            err("rules", r, "department_id", f"unknown department {r['department_id']}")
        rules[(r["category_id"], r["taluka"])] = (r["department_id"], days("rules", r), boolean("rules", r, "require_review"))

    for kind, have in (("categories", categories), ("departments", departments)):
        if gone := sorted((must_keep or {}).get(kind, set()) - set(have)):
            err(kind, None, KEYS[kind][0], f"{', '.join(gone)} is missing, but existing cases or history still use it")

    if errors:
        raise PolicyError(errors)
    return Pack(version, categories, departments, rules, fields)


# ---------- the supplied test cases ----------
def evaluate_case(pack: Pack, row: dict) -> dict:
    """One row of policy_cases.csv -> what the policy decides."""
    e = pack.effective(row["category_id"], row["taluka"])
    problems = pack.field_problems(row["category_id"], json.loads(row["answers_json"]))
    return {"department_id": e.department_id, "due_date": e.due(date.fromisoformat(row["submitted_on"])).isoformat(),
            "review_required": e.review_required, "protected": e.protected,
            "missing": [p["field_id"] for p in problems if p["problem"] == "missing"],
            "invalid": [p["field_id"] for p in problems if p["problem"] == "invalid"],
            "evidence_mode": e.evidence_mode, "escalation_hours": list(e.escalation_hours)}
