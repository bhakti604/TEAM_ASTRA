"""Live policy updates (administrator only): see, check, activate, and test against the supplied cases."""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import require_admin, require_officer
from app.db.models import PolicyVersion
from app.db.session import get_db
from app.services import policy
from app.services.access import Who
from app.services.audit_chain import append_audit
from app.services.policy_pack import MAX_FILE_BYTES, build, evaluate_case, parse_files
from app.utils import iso

router = APIRouter(prefix="/api/policy", tags=["policy"])


class ActivateIn(BaseModel):
    version: str = Field(pattern=r"^V[1-9]\d{0,3}$")
    bad_master: str | None = Field(default=None, max_length=60)  # one of the supplied invalid_V3 files, to test the refusal
    dry_run: bool = False


@router.get("", dependencies=[Depends(require_officer)])
def overview(db: Session = Depends(get_db)):
    pack = policy.active(db)
    rows = db.scalars(select(PolicyVersion).order_by(PolicyVersion.id.desc()).limit(50))
    return {
        "active": pack.version, "categories": len(pack.categories), "departments": len(pack.departments), "local_rules": len(pack.rules),
        "fields": [{"field_id": f.field_id, "prompt": f.prompt, "type": f.type, "constraint": f.constraint} for f in pack.fields.values()],
        "supplied": policy.supplied_versions(), "bad_files": policy.invalid_names(),
        "log": [{"id": r.id, "version": r.version, "status": r.status, "actor": r.actor, "at": iso(r.created_at), "report": r.report, "errors": r.errors}
                for r in rows],
    }


def _apply(db: Session, version: str, files: dict[str, bytes], dry_run: bool, who: Who) -> dict:
    try:
        if dry_run:
            pack, _, _ = policy.check(db, version, files)
            return {"result": "valid", "version": version, "message": f"{version} is valid. Nothing was changed.", "categories": len(pack.categories),
                    "departments": len(pack.departments), "local_rules": len(pack.rules), "fields": len(pack.fields)}
        return policy.activate(db, version, files, who.username)
    except policy.PolicyError as e:
        raise HTTPException(422, {"message": f"{version} was refused. {policy.active(db).version} stays active.", "active": policy.active(db).version,
                                  "errors": e.errors[:50]})
    except policy.PolicyConflict as e:
        append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="activate_policy", outcome="BLOCKED", policy_rule="POLICY_ORDER",
                     summary=str(e)[:300])
        raise HTTPException(409, str(e))


@router.post("/activate")
def activate_supplied(body: ActivateIn, db: Session = Depends(get_db), who: Who = Depends(require_admin)):
    """Activate a supplied version. With bad_master, the V3 folder is used with that faulty master instead (it must be refused)."""
    try:
        files = policy.supplied_files(body.version, body.bad_master)
    except policy.PolicyConflict as e:
        raise HTTPException(404, str(e))
    return _apply(db, body.version, files, body.dry_run, who)


@router.post("/upload")
def activate_upload(version: str = Form(pattern=r"^V[1-9]\d{0,3}$"), dry_run: bool = Form(True), categories: UploadFile = File(),
                    departments: UploadFile = File(), rules: UploadFile = File(), fields: UploadFile = File(),
                    db: Session = Depends(get_db), who: Who = Depends(require_admin)):
    files = {k: f.file.read(MAX_FILE_BYTES + 1) for k, f in
             (("categories", categories), ("departments", departments), ("rules", rules), ("fields", fields))}
    return _apply(db, version, files, dry_run, who)


def _cases(version: str) -> tuple:
    try:
        pack = build(version, parse_files(policy.supplied_files(version)))
    except policy.PolicyConflict as e:
        raise HTTPException(404, str(e))
    with open(policy.SUPPLIED / version / "policy_cases.csv", encoding="utf-8-sig", newline="") as fh:
        return pack, list(csv.DictReader(fh))


@router.get("/cases", dependencies=[Depends(require_admin)])
def run_cases(version: str, q: str = "", limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0), fmt: Literal["json", "csv"] = "json"):
    """Run the supplied policy_cases.csv through the same engine as live cases. Test data only: nothing is stored."""
    pack, rows = _cases(version)
    results = [{**{k: r[k] for k in ("test_id", "state", "submitted_on", "category_id", "taluka")}, **evaluate_case(pack, r)} for r in rows]
    if fmt == "csv":
        from fastapi.responses import Response

        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows({k: "|".join(map(str, v)) if isinstance(v, list) else v for k, v in r.items()} for r in results)
        return Response("\ufeff" + out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="policy_results_{version}.csv"'})
    needle = q.strip().lower()
    shown = [r for r in results if not needle or needle in f"{r['test_id']} {r['category_id']} {r['taluka']} {r['department_id']}".lower()]
    return {"version": version, "total": len(results), "matching": len(shown),
            "summary": {"review_required": sum(r["review_required"] for r in results), "protected": sum(r["protected"] for r in results),
                        "missing_answers": sum(bool(r["missing"]) for r in results), "invalid_answers": sum(bool(r["invalid"]) for r in results)},
            "rows": shown[offset:offset + limit]}
