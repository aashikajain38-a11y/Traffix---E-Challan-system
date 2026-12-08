from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import AuditLog, Base, Challan, User, Vehicle


def new_challan(**overrides):
    data = {
        "vehicle_number": "mh12 ab 4582",
        "violation_type": "No Helmet",
        "fine_amount": 1000,
        "violation_date": "2026-10-20T11:30:00+05:30",
        "location": "College Road, Pune",
        "description": "Demonstration record",
    }
    data.update(overrides)
    return data


def test_database_initializes_with_required_tables(app, client):
    names = set(inspect(app.state.engine).get_table_names())
    assert {"users", "vehicles", "challans", "payments", "audit_logs"} <= names


def test_sqlite_connections_have_busy_timeout(app):
    with app.state.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 30_000


def test_default_inspector_is_available_without_login(client):
    identity = client.get("/api/demo/inspector")
    assert identity.status_code == 200
    assert identity.json()["username"] == "demo-inspector"
    assert client.get("/api/challans").status_code == 200
    assert client.post("/api/challans", json=new_challan()).status_code == 201


def test_locked_challan_commit_rolls_back_and_returns_retryable_error(client, app, monkeypatch):
    def locked_commit(_session):
        raise OperationalError("COMMIT", {}, Exception("database is locked"))

    monkeypatch.setattr(Session, "commit", locked_commit)
    response = client.post("/api/challans", json=new_challan())

    assert response.status_code == 503
    assert response.json()["detail"] == "The database is busy. Please retry the request."
    with app.state.session_factory() as db:
        assert db.scalar(select(Vehicle).where(Vehicle.registration_number == "MH12AB4582")) is None
        assert db.scalar(select(AuditLog).where(AuditLog.action == "challan.created")) is None


def test_create_read_normalized_lookup_and_public_privacy(inspector):
    created = inspector.post("/api/challans", json=new_challan())
    assert created.status_code == 201
    record = created.json()
    assert record["vehicle_number"] == "MH12AB4582"
    assert record["payment_status"] == "Pending"
    assert record["clearance_status"] == "Pending"
    assert inspector.get("/api/challans/" + record["id"]).json()["challan_number"] == record["challan_number"]
    listing = inspector.get("/api/challans?q=mh12%20ab%204582").json()
    assert listing["total"] == 1
    public = inspector.get("/api/public/vehicles/MH12%20AB%204582/challans").json()
    assert public["items"][0]["challan_number"] == record["challan_number"]
    assert "owner_name" not in public["items"][0]
    assert public["total_outstanding"] == 1000


@pytest.mark.parametrize("payload", [
    {"vehicle_number": "INVALID", "violation_type": "No Helmet", "fine_amount": 100,
     "violation_date": "2026-10-20T11:00:00Z", "location": "Pune"},
    {"vehicle_number": "MH12AB4582", "violation_type": "Unknown violation", "fine_amount": 100,
     "violation_date": "2026-10-20T11:00:00Z", "location": "Pune"},
    {"vehicle_number": "MH12AB4582", "violation_type": "No Helmet", "fine_amount": 0,
     "violation_date": "2026-10-20T11:00:00Z", "location": "Pune"},
])
def test_create_validation_errors(inspector, payload):
    assert inspector.post("/api/challans", json=payload).status_code == 422


def test_update_and_reject_invalid_payment_clearance_transition(inspector):
    record = inspector.post("/api/challans", json=new_challan()).json()
    changed = inspector.patch("/api/challans/" + record["id"], json={
        "fine_amount": 1500, "location": "Updated Main Road"
    })
    assert changed.status_code == 200
    assert changed.json()["fine_amount"] == 1500
    assert inspector.patch("/api/challans/" + record["id"] + "/clearance").status_code == 409
    assert inspector.patch("/api/challans/" + record["id"], json={"payment_status": "Paid"}).status_code == 422


def test_demo_payment_and_clearance_are_separate(inspector):
    record = inspector.post("/api/challans", json=new_challan()).json()
    paid = inspector.post("/api/challans/" + record["id"] + "/payments/demo")
    assert paid.status_code == 201
    assert paid.json()["payment_status"] == "Paid"
    assert paid.json()["clearance_status"] == "Pending"
    cleared = inspector.patch("/api/challans/" + record["id"] + "/clearance")
    assert cleared.status_code == 200
    assert cleared.json()["clearance_status"] == "Cleared"
    assert inspector.post("/api/challans/" + record["id"] + "/payments/demo").status_code == 409


def test_cancellation_is_reasoned_and_retained(inspector):
    record = inspector.post("/api/challans", json=new_challan()).json()
    response = inspector.post("/api/challans/" + record["id"] + "/cancel", json={"reason": "Issued in error"})
    assert response.status_code == 200
    assert response.json()["status"] == "Cancelled"
    assert response.json()["cancellation_reason"] == "Issued in error"
    assert inspector.post("/api/challans/" + record["id"] + "/cancel", json={"reason": "Again cancelled"}).status_code == 409
    assert inspector.get("/api/public/vehicles/MH12AB4582/challans").json()["items"] == []


def test_dashboard_stats_filters_and_pagination(inspector):
    for number in ("MH12AB4582", "DL8CAF2219", "KA05MJ7731"):
        inspector.post("/api/challans", json=new_challan(vehicle_number=number))
    page = inspector.get("/api/challans?page=1&page_size=2&sort=fine-desc&status=Active").json()
    assert page["total"] == 3
    assert len(page["items"]) == 2
    filtered = inspector.get("/api/challans?violation_type=No%20Helmet&payment_status=Pending").json()
    assert filtered["total"] == 3
    stats = inspector.get("/api/dashboard/stats").json()
    assert stats["total"] == 3
    assert stats["pending"] == 3
    assert stats["outstanding_amount"] == 3000


def test_audit_events_and_csv_export(inspector):
    record = inspector.post("/api/challans", json=new_challan()).json()
    inspector.post("/api/challans/" + record["id"] + "/payments/demo")
    logs = inspector.get("/api/audit").json()
    assert {item["action"] for item in logs} >= {"challan.created", "payment.demo_recorded"}
    csv_response = inspector.get("/api/audit/export.csv")
    assert csv_response.status_code == 200
    assert "text/csv" in csv_response.headers["content-type"]
    assert "challan.created" in csv_response.text


def test_mutations_work_without_csrf_or_session(client):
    assert client.post("/api/challans", json=new_challan()).status_code == 201


def test_duplicate_challan_number_database_constraint(inspector, app):
    record = inspector.post("/api/challans", json=new_challan()).json()
    with app.state.session_factory() as db:
        original = db.get(Challan, record["id"])
        duplicate = Challan(
            id=str(uuid4()), challan_number=original.challan_number,
            vehicle_id=original.vehicle_id, violation_type=original.violation_type,
            fine_amount_paise=original.fine_amount_paise, violation_date=original.violation_date,
            location=original.location, description="", inspector_id=original.inspector_id,
        )
        db.add(duplicate)
        with pytest.raises(Exception):
            db.commit()
        db.rollback()


def test_database_persistence_after_application_restart(tmp_path):
    database_url = "sqlite:///" + str(tmp_path / "persistent.db").replace("\\", "/")
    app_one = create_app(database_url)
    with TestClient(app_one) as first:
        created = first.post("/api/challans", json=new_challan()).json()
    app_two = create_app(database_url)
    with TestClient(app_two) as second:
        assert second.get("/api/challans/" + created["id"]).status_code == 200
