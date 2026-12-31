"""Positions that a citizen or officer chose to share. Always optional: without one, every step works with the written place.

    a phone's position or the position inside a photo -> locate() names the taluka -> the citizen confirms "the problem is here"
    -> attach() stores it with the complaint

Kept apart from the complaint row (table case_locations), so lists, maps, exports, live events and logs never contain it.
How much is kept depends on the privacy of the case:
    normal        the position
    confidential  rounded to about 1 km; also when a case becomes protected later (soften)
    anonymous     nothing, only that a position helped to find the taluka

locate() is arithmetic on this server: no map service hears about a position. The project has no boundary file of the district, so the
answer comes from the taluka centres (services/geo.py) and the nearest towns outside the district. Near a border it says "unsure" and the
citizen chooses; it never decides alone. The rule "only Nanded" is still applied to the place the citizen confirms (services/area.py)."""
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, object_session

from app.db.models import CaseLocation, Category, Grievance, Photo
from app.services import privacy
from app.services.evidence import metres
from app.services.geo import TALUKA_COORDS
from app.utils import iso, utcnow

# Towns around the district (approximate centres). A point nearer to one of them is probably not in Nanded.
OUTSIDE = {"Hingoli": (19.72, 77.15), "Basmat": (19.33, 77.16), "Kalamnuri": (19.67, 77.32), "Purna": (19.18, 77.03), "Parbhani": (19.27, 76.77), "Gangakhed": (18.97, 76.75),
           "Ahmadpur": (18.71, 76.93), "Jalkot": (18.63, 77.18), "Udgir": (18.39, 77.12), "Umarkhed": (19.60, 77.69), "Pusad": (19.91, 77.57), "Pandharkawada": (20.02, 78.53),
           "Adilabad": (19.67, 78.53), "Bhainsa": (19.11, 77.96), "Basar": (18.88, 77.95), "Nirmal": (19.10, 78.35), "Bodhan": (18.66, 77.90), "Nizamabad": (18.67, 78.09),
           "Madnoor": (18.50, 77.64)}
FAR_KM, MARGIN_KM, POOR_M, EXACT_M = 45, 5, 1000, 200
SOURCES = {"GPS": "GPS-assisted location", "PHOTO": "Citizen-confirmed location (from the photo)"}


class Spot(BaseModel):
    """What the citizen confirmed as the place of the problem."""
    source: Literal["GPS", "PHOTO"]
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    accuracy: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)
    at: datetime | None = None


def locate(lat: float, lng: float, accuracy: float | None = None) -> dict:
    """district: inside | unsure | outside. taluka only when one is clearly nearest; otherwise the nearest ones to choose from."""
    slack = MARGIN_KM + min(accuracy or 0, 20_000) / 1000
    near = sorted((metres((lat, lng), c) / 1000, t) for t, c in TALUKA_COORDS.items())
    out = min(metres((lat, lng), c) / 1000 for c in OUTSIDE.values())
    here = near[0][0]
    if here > FAR_KM or (here - out > slack and here > 10):
        district = "outside"
    elif out - here > slack and here <= 35:
        district = "inside"
    else:
        district = "unsure"
    sure = district == "inside" and near[1][0] - here > slack
    return {"district": district, "taluka": near[0][1] if sure else None, "talukas": [t for d, t in near if d - here <= 2 * slack][:4] if district != "outside" else [],
            "poor": (accuracy or 0) > POOR_M, "approximate": True}


def _naive(at: datetime | None) -> datetime | None:
    if at is None:
        return None
    at = at.replace(tzinfo=None) - (at.utcoffset() or timedelta(0))
    return at if datetime(2000, 1, 1) < at < utcnow() + timedelta(days=1) else None


def attach(db: Session, g: Grievance, spot: Spot | None, mode: str) -> None:
    """In the same transaction as the complaint. Never commits."""
    if spot is None:
        g.place_source = "MANUAL" if g.taluka or g.locality else None
        return
    g.place_source = spot.source
    if mode == privacy.ANONYMOUS:
        return
    found, coarse = locate(spot.lat, spot.lng, spot.accuracy), mode != privacy.NORMAL
    db.flush()  # the complaint first: the location points to it
    db.add(CaseLocation(grievance_id=g.id, source=spot.source, lat=round(spot.lat, 2 if coarse else 6), lng=round(spot.lng, 2 if coarse else 6), accuracy_m=max(spot.accuracy or 0, 1100) if coarse else spot.accuracy,
                        at=None if coarse else _naive(spot.at), by="citizen", differs=bool(g.taluka and found["taluka"] and found["taluka"] != g.taluka)))


def soften(db: Session, gid: str) -> None:
    """The case became protected: from now on only the rough area is kept, and nothing about where a photo was taken."""
    for x in db.scalars(select(CaseLocation).where(CaseLocation.grievance_id == gid, CaseLocation.source != "OFFICER")):
        x.lat, x.lng, x.accuracy_m, x.at = round(x.lat, 2), round(x.lng, 2), max(x.accuracy_m or 0, 1100), None
    db.execute(update(Photo).where(Photo.grievance_id == gid, Photo.uploaded_by == "citizen").values(lat=None, lng=None, accuracy_m=None))


def forget(db: Session, gid: str) -> None:
    """The citizen takes the shared position back. The written place stays."""
    db.execute(delete(CaseLocation).where(CaseLocation.grievance_id == gid, CaseLocation.source != "OFFICER"))
    db.execute(update(Photo).where(Photo.grievance_id == gid, Photo.uploaded_by == "citizen").values(lat=None, lng=None, accuracy_m=None))


def _last(db: Session, gid: str, officer: bool = False) -> CaseLocation | None:
    return db.scalar(select(CaseLocation).where(CaseLocation.grievance_id == gid, (CaseLocation.source == "OFFICER") == officer).order_by(CaseLocation.id.desc()).limit(1))


def exact(g: Grievance) -> tuple[float, float, float] | None:
    """(lat, lng, accuracy in m) of the confirmed place, only when it is good enough to compare two places."""
    db = object_session(g)
    if db is None or g.place_source not in SOURCES or privacy.is_private(g):
        return None
    x = _last(db, g.id)
    return (x.lat, x.lng, x.accuracy_m or 0.0) if x and not x.differs and (x.accuracy_m or 0) <= EXACT_M else None


def _point(x, hidden: bool, at, accuracy) -> dict | None:
    if x is None or x.lat is None:
        return None
    return {"lat": None if hidden else round(x.lat, 5), "lng": None if hidden else round(x.lng, 5), "hidden": hidden, "accuracy_m": round(accuracy) if accuracy else None, "at": iso(at)}


def view(db: Session, g: Grievance) -> dict:
    """For officers who lead the case. In a protected case nobody sees a position, not even the rough one: the taluka is enough."""
    cat = db.get(Category, g.category_id) if g.category_id else None
    hidden = privacy.is_protected(g, cat)
    mine, field = _last(db, g.id), _last(db, g.id, officer=True)
    photo = db.scalar(select(Photo).where(Photo.grievance_id == g.id, Photo.kind == "before", Photo.uploaded_by == "citizen", Photo.lat.is_not(None)).order_by(Photo.created_at.desc()).limit(1))
    points = {"complaint": mine, "photo": photo, "officer": field}
    apart = []
    if not hidden:
        for a, b in (("complaint", "photo"), ("complaint", "officer"), ("photo", "officer")):
            x, y = points[a], points[b]
            if x is not None and y is not None:
                m, slack = metres((x.lat, x.lng), (y.lat, y.lng)), (x.accuracy_m or 0) + (y.accuracy_m or 0)
                apart.append({"between": [a, b], "metres": round(m), "far": m - slack > 500})
    review = []
    if mine is not None and mine.differs:
        review.append("The shared position lies nearer to another taluka than the one in the complaint")
    review += [{"complaint-photo": "The photo was taken at another place than the confirmed one", "complaint-officer": "The officer was at another place than the confirmed one",
                "photo-officer": "The officer was at another place than where the photo was taken"}["-".join(x["between"])] for x in apart if x["far"]]
    status = "Requires location review" if review else SOURCES.get(g.place_source or "") or ("Manual location" if g.taluka or g.locality else "Location unavailable")
    return {"status": status, "source": g.place_source or ("MANUAL" if g.taluka or g.locality else None), "review": review, "hidden": hidden,
            "place": ", ".join(x for x in (None if privacy.hides_place(g, cat) else g.locality, g.taluka) if x) or None,
            "complaint": _point(mine, hidden, mine.at if mine else None, mine.accuracy_m if mine else None), "photo": _point(photo, hidden, photo.taken_at if photo else None, photo.accuracy_m if photo else None),
            "officer": {**_point(field, hidden, field.at or field.created_at, field.accuracy_m), "by": field.by} if field else None, "distances": apart,
            "note": "Sharing a position is optional. A missing or different position is no sign of a false complaint."}
