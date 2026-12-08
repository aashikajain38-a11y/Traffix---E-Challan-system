from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('inspector', 'citizen')", name="ck_users_role"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="inspector")
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    challans: Mapped[list["Challan"]] = relationship(back_populates="inspector")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    challans: Mapped[list["Challan"]] = relationship(back_populates="vehicle")


class Challan(Base):
    __tablename__ = "challans"
    __table_args__ = (
        CheckConstraint("fine_amount_paise > 0", name="ck_challans_fine_positive"),
        CheckConstraint("payment_status IN ('Pending', 'Paid')", name="ck_challans_payment_status"),
        CheckConstraint("clearance_status IN ('Pending', 'Cleared')", name="ck_challans_clearance_status"),
        CheckConstraint("status IN ('Active', 'Cancelled')", name="ck_challans_record_status"),
        Index("ix_challans_vehicle_status", "vehicle_id", "status"),
        Index("ix_challans_date_number", "violation_date", "challan_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    challan_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    violation_type: Mapped[str] = mapped_column(String(80), nullable=False)
    fine_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    violation_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    payment_status: Mapped[str] = mapped_column(String(20), default="Pending", nullable=False)
    clearance_status: Mapped[str] = mapped_column(String(20), default="Pending", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="Active", nullable=False)
    inspector_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))

    vehicle: Mapped[Vehicle] = relationship(back_populates="challans")
    inspector: Mapped[User] = relationship(back_populates="challans")
    payments: Mapped[list["Payment"]] = relationship(back_populates="challan", cascade="all, delete-orphan")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_payments_amount_positive"),
        CheckConstraint("status IN ('Recorded')", name="ck_payments_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    challan_id: Mapped[str] = mapped_column(ForeignKey("challans.id"), index=True, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String(30), default="Demo/manual", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="Recorded", nullable=False)
    transaction_reference: Mapped[str | None] = mapped_column(String(80))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    challan: Mapped[Challan] = relationship(back_populates="payments")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_created_at", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    record_type: Mapped[str] = mapped_column(String(40), nullable=False)
    record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
