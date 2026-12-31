"""Does a department cover a taluka? The mapping comes from department_directory.csv (jurisdiction_mapping)."""
from app.db.models import Department


def jurisdiction_problem(dept: Department | None, taluka: str | None) -> str | None:
    """A readable reason when the department may not take this case, else None. An unknown place, or a department
    without a mapping, is not treated as a conflict (the low-confidence and location rules handle those)."""
    if dept is None or not taluka or not dept.jurisdiction_talukas:
        return None
    if taluka in dept.jurisdiction_talukas:
        return None
    return f"{dept.department_id} {dept.department_name} does not cover {taluka} taluka."
