import re
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, joinedload

from app.config import VIOLATIONS
from app.database import get_db
from app.dependencies import current_user, inspector_user
from app.models import AuditLog, Challan, Payment, User, Vehicle
from app.schemas import (
    CancelRequest,
    ChallanCreate,
    ChallanUpdate,
    challan_dict,
    normalize_vehicle,
)

router = APIRouter(prefix="/api", tags=["challans"])


def log_action(db: Session, actor_id: str, action: str, challan: Challan, summary: str) -> None:
    db.add(AuditLog(
        id=str(uuid4()), actor_id=actor_id, action=action, record_type="challan",
        record_id=challan.id, summary=summary,
    ))


def active_challan(db: Session, challan_id: str) -> Challan:
    challan = db.scalar(
        select(Challan).options(joinedload(Challan.vehicle)).where(Challan.id == challan_id)
    )
    if challan is None:
        raise HTTPException(status_code=404, detail="Challan not found.")
    return challan


@router.get("/meta")
def metadata():
    return {"violations": [{"type": name, "suggested_fine": amount} for name, amount in VIOLATIONS.items()]}


@router.get("/challans")
def list_challans(
    q: str = "",
    payment_status: str | None = None,
    clearance_status: str | None = None,
    violation_type: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: str = "date-desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    stmt = select(Challan).options(joinedload(Challan.vehicle))
    filters = []
    if q.strip():
        search = f"%{q.strip().lower()}%"
        compact = "".join(c for c in q.upper() if c.isalnum())
        filters.append(or_(
            func.lower(Challan.challan_number).like(search),
            func.lower(Vehicle.registration_number).like(search),
            Vehicle.registration_number == compact,
        ))
        stmt = stmt.join(Challan.vehicle)
    if payment_status:
        if payment_status not in ("Pending", "Paid"):
            raise HTTPException(status_code=422, detail="Invalid payment status filter.")
        filters.append(Challan.payment_status == payment_status)
    if clearance_status:
        if clearance_status not in ("Pending", "Cleared"):
            raise HTTPException(status_code=422, detail="Invalid clearance status filter.")
        filters.append(Challan.clearance_status == clearance_status)
    if violation_type:
        filters.append(Challan.violation_type == violation_type)
    if status:
        if status not in ("Active", "Cancelled"):
            raise HTTPException(status_code=422, detail="Invalid challan status filter.")
        filters.append(Challan.status == status)
    if date_from:
        filters.append(Challan.violation_date >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        filters.append(Challan.violation_date < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc))
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")
    stmt = stmt.where(*filters)
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = db.scalar(count_stmt) or 0
    sort_columns = {
        "date-desc": (Challan.violation_date.desc(), Challan.challan_number.desc()),
        "date-asc": (Challan.violation_date.asc(), Challan.challan_number.asc()),
        "fine-desc": (Challan.fine_amount_paise.desc(), Challan.violation_date.desc()),
        "fine-asc": (Challan.fine_amount_paise.asc(), Challan.violation_date.asc()),
        "number-asc": (Challan.challan_number.asc(),),
    }
    if sort not in sort_columns:
        raise HTTPException(status_code=422, detail="Unsupported sort order.")
    rows = db.scalars(stmt.order_by(*sort_columns[sort]).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [challan_dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/challans/{challan_id}")
def get_challan(challan_id: str, _user: User = Depends(inspector_user), db: Session = Depends(get_db)):
    return challan_dict(active_challan(db, challan_id))


@router.post("/challans", status_code=201)
def create_challan(
    payload: ChallanCreate,
    request: Request,
    user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    vehicle = db.scalar(select(Vehicle).where(Vehicle.registration_number == payload.vehicle_number))
    if vehicle is None:
        vehicle = Vehicle(id=str(uuid4()), registration_number=payload.vehicle_number)
        db.add(vehicle)
        db.flush()
    now_year = datetime.now(timezone.utc).year
    number = f"CH-{now_year}-{uuid4().hex[:8].upper()}"
    challan = Challan(
        id=str(uuid4()), challan_number=number, vehicle_id=vehicle.id,
        violation_type=payload.violation_type, fine_amount_paise=payload.fine_amount * 100,
        violation_date=payload.violation_date, location=payload.location, description=payload.description,
        inspector_id=user.id,
    )
    db.add(challan)
    log_action(db, user.id, "challan.created", challan, f"Created {number}.")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A challan with this identifier already exists.")
    except OperationalError as error:
        db.rollback()
        if "locked" in str(error.orig).lower():
            raise HTTPException(
                status_code=503, detail="The database is busy. Please retry the request."
            ) from error
        raise
    return challan_dict(active_challan(db, challan.id))


@router.patch("/challans/{challan_id}")
def update_challan(
    challan_id: str,
    payload: ChallanUpdate,
    request: Request,
    user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    challan = active_challan(db, challan_id)
    if challan.status != "Active":
        raise HTTPException(status_code=409, detail="Cancelled challans cannot be edited.")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")
    for key, value in changes.items():
        if key == "fine_amount":
            challan.fine_amount_paise = value * 100
        elif key == "location":
            value = " ".join(value.split())
            if len(value) < 3:
                raise HTTPException(status_code=422, detail="Location must contain at least 3 characters.")
            challan.location = value
        elif key == "description":
            challan.description = value.strip()
        else:
            setattr(challan, key, value)
    challan.updated_at = datetime.now(timezone.utc)
    log_action(db, user.id, "challan.updated", challan, "Updated: " + ", ".join(sorted(changes)))
    db.commit()
    return challan_dict(active_challan(db, challan.id))


@router.post("/challans/{challan_id}/payments/demo", status_code=201)
def record_demo_payment(
    challan_id: str,
    request: Request,
    user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    challan = active_challan(db, challan_id)
    if challan.status != "Active":
        raise HTTPException(status_code=409, detail="Cancelled challans cannot be paid.")
    if challan.payment_status == "Paid":
        raise HTTPException(status_code=409, detail="This challan is already marked paid.")
    db.add(Payment(
        id=str(uuid4()), challan_id=challan.id, amount_paise=challan.fine_amount_paise,
        method="Demo/manual (not gateway-verified)", status="Recorded",
    ))
    challan.payment_status = "Paid"
    challan.updated_at = datetime.now(timezone.utc)
    log_action(db, user.id, "payment.demo_recorded", challan, "Demo/manual payment recorded; not gateway-verified.")
    db.commit()
    return challan_dict(active_challan(db, challan.id))


@router.patch("/challans/{challan_id}/clearance")
def clear_challan(
    challan_id: str,
    request: Request,
    user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    challan = active_challan(db, challan_id)
    if challan.status != "Active" or challan.payment_status != "Paid":
        raise HTTPException(status_code=409, detail="Only active challans marked paid can be cleared.")
    if challan.clearance_status == "Cleared":
        raise HTTPException(status_code=409, detail="This challan is already cleared.")
    challan.clearance_status = "Cleared"
    challan.updated_at = datetime.now(timezone.utc)
    log_action(db, user.id, "challan.cleared", challan, "Clearance status changed to Cleared after demo payment record.")
    db.commit()
    return challan_dict(active_challan(db, challan.id))


@router.post("/challans/{challan_id}/cancel")
def cancel_challan(
    challan_id: str,
    payload: CancelRequest,
    request: Request,
    user: User = Depends(inspector_user),
    db: Session = Depends(get_db),
):
    challan = active_challan(db, challan_id)
    if challan.status == "Cancelled":
        raise HTTPException(status_code=409, detail="This challan has already been cancelled.")
    challan.status = "Cancelled"
    challan.cancelled_at = datetime.now(timezone.utc)
    challan.cancellation_reason = payload.reason
    challan.updated_at = datetime.now(timezone.utc)
    log_action(db, user.id, "challan.cancelled", challan, payload.reason)
    db.commit()
    return challan_dict(active_challan(db, challan.id))


@router.get("/public/vehicles/{vehicle_number}/challans")
def public_vehicle_lookup(vehicle_number: str, db: Session = Depends(get_db)):
    try:
        normalized = normalize_vehicle(vehicle_number)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    rows = db.scalars(
        select(Challan).join(Challan.vehicle).where(
            Vehicle.registration_number == normalized, Challan.status == "Active"
        ).order_by(Challan.violation_date.desc())
    ).all()
    return {
        "vehicle_number": format_vehicle(normalized),
        "items": [
            {
                "challan_number": row.challan_number,
                "violation_type": row.violation_type,
                "fine_amount": row.fine_amount_paise // 100,
                "violation_date": row.violation_date,
                "location": row.location,
                "payment_status": row.payment_status,
                "clearance_status": row.clearance_status,
            }
            for row in rows
        ],
        "total_outstanding": sum(row.fine_amount_paise for row in rows if row.payment_status == "Pending") // 100,
    }


def format_vehicle(value: str) -> str:
    standard = re.fullmatch(r"([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{4})", value)
    bharat = re.fullmatch(r"(\d{2})BH(\d{4})([A-Z]{1,2})", value)
    if standard:
        return f"{standard.group(1)}{standard.group(2)} {standard.group(3)} {standard.group(4)}"
    if bharat:
        return f"{bharat.group(1)} BH {bharat.group(2)} {bharat.group(3)}"
    return value
