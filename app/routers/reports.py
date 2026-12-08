import csv
import io
from uuid import uuid4

from fastapi import APIRouter, Depends, Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import inspector_user
from app.models import AuditLog, Challan, User

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/dashboard/stats")
def dashboard_stats(_user: User = Depends(inspector_user), db: Session = Depends(get_db)):
    active = Challan.status == "Active"
    total = db.scalar(select(func.count()).select_from(Challan).where(active)) or 0
    cancelled = db.scalar(select(func.count()).select_from(Challan).where(Challan.status == "Cancelled")) or 0
    pending = db.scalar(select(func.count()).select_from(Challan).where(active, Challan.payment_status == "Pending")) or 0
    paid = db.scalar(select(func.count()).select_from(Challan).where(active, Challan.payment_status == "Paid")) or 0
    outstanding = db.scalar(select(func.coalesce(func.sum(Challan.fine_amount_paise), 0)).where(
        active, Challan.payment_status == "Pending"
    )) or 0
    recent = db.execute(
        select(Challan, User.name).join(User, Challan.inspector_id == User.id)
        .where(active).order_by(Challan.created_at.desc()).limit(5)
    ).all()
    types = db.execute(
        select(Challan.violation_type, func.count())
        .where(active).group_by(Challan.violation_type).order_by(func.count().desc())
    ).all()
    return {
        "total": total, "pending": pending, "paid": paid, "cancelled": cancelled,
        "outstanding_amount": outstanding // 100,
        "violation_types": [{"type": name, "count": count} for name, count in types],
        "recent": [
            {
                "id": challan.id, "challan_number": challan.challan_number,
                "vehicle_number": challan.vehicle.registration_number,
                "violation_type": challan.violation_type, "violation_date": challan.violation_date,
                "fine_amount": challan.fine_amount_paise // 100, "payment_status": challan.payment_status,
            }
            for challan, _name in recent
        ],
    }


@router.get("/audit")
def audit_history(limit: int = 100, _user: User = Depends(inspector_user), db: Session = Depends(get_db)):
    if not 1 <= limit <= 500:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 500.")
    entries = db.execute(
        select(AuditLog, User.username).outerjoin(User, AuditLog.actor_id == User.id)
        .order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return [{
        "id": log.id, "actor": actor, "action": log.action, "record_type": log.record_type,
        "record_id": log.record_id, "summary": log.summary, "created_at": log.created_at,
    } for log, actor in entries]


@router.get("/audit/export.csv")
def audit_export(_user: User = Depends(inspector_user), db: Session = Depends(get_db)):
    entries = db.execute(
        select(AuditLog, User.username).outerjoin(User, AuditLog.actor_id == User.id)
        .order_by(AuditLog.created_at.desc()).limit(10_000)
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["timestamp_utc", "actor", "action", "record_type", "record_id", "summary"])
    for log, actor in entries:
        writer.writerow([log.created_at.isoformat(), actor or "", log.action, log.record_type, log.record_id, log.summary])
    return Response(
        output.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=traffic-audit.csv"},
    )
