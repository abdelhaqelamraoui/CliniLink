"""SQLAlchemy 2.0 table definitions (infrastructure only; the domain never imports this).

All constraints carry explicit names so migrations and models stay identical.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

_TZ = sa.DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'DEACTIVATED', 'PENDING')", name="ck_users_status"
        ),
        sa.CheckConstraint("version >= 1", name="ck_users_version_positive"),
        sa.Index("ix_users_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(sa.String(254), nullable=False)
    first_name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    anonymised_at: Mapped[datetime | None] = mapped_column(_TZ, nullable=True)


class RoleModel(Base):
    __tablename__ = "roles"
    __table_args__ = (
        sa.CheckConstraint(
            "name IN ('PATIENT', 'DOCTOR', 'STAFF', 'ADMIN', 'SUPER_ADMIN')",
            name="ck_roles_name",
        ),
    )

    name: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    description: Mapped[str] = mapped_column(sa.String(255), nullable=False)


class PermissionModel(Base):
    __tablename__ = "permissions"
    __table_args__ = (
        sa.CheckConstraint(
            "code ~ '^[a-z][a-z_]*:[a-z][a-z_]*(:[a-z][a-z_]*)?$'",
            name="ck_permissions_code_format",
        ),
    )

    code: Mapped[str] = mapped_column(sa.String(64), primary_key=True)


class RolePermissionModel(Base):
    __tablename__ = "role_permissions"

    role_name: Mapped[str] = mapped_column(
        sa.ForeignKey("roles.name", ondelete="CASCADE", name="fk_role_permissions_role_name"),
        primary_key=True,
    )
    permission_code: Mapped[str] = mapped_column(
        sa.ForeignKey(
            "permissions.code", ondelete="CASCADE", name="fk_role_permissions_permission_code"
        ),
        primary_key=True,
    )


class UserRoleModel(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT", name="fk_user_roles_user_id"),
        primary_key=True,
    )
    role_name: Mapped[str] = mapped_column(
        sa.ForeignKey("roles.name", ondelete="RESTRICT", name="fk_user_roles_role_name"),
        primary_key=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid, nullable=True)


class StaffAssignmentSetModel(Base):
    """One row per staff user: carries the StaffAssignment aggregate version."""

    __tablename__ = "staff_assignment_sets"
    __table_args__ = (sa.CheckConstraint("version >= 0", name="ck_staff_assignment_sets_version"),)

    staff_user_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT", name="fk_staff_assignment_sets_user_id"),
        primary_key=True,
    )
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)


class StaffAssignmentModel(Base):
    """One row per (staff user, target). target_id is an EXTERNAL reference, never a FK."""

    __tablename__ = "staff_assignments"
    __table_args__ = (
        sa.CheckConstraint(
            "target_kind IN ('DOCTOR', 'FACILITY')", name="ck_staff_assignments_target_kind"
        ),
        sa.Index("ix_staff_assignments_target", "target_kind", "target_id"),
    )

    staff_user_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey(
            "staff_assignment_sets.staff_user_id",
            ondelete="CASCADE",
            name="fk_staff_assignments_staff_user_id",
        ),
        primary_key=True,
    )
    target_kind: Mapped[str] = mapped_column(sa.String(16), primary_key=True)
    target_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    assigned_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid, nullable=True)


class OutboxEventModel(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        sa.UniqueConstraint(
            "aggregate_type",
            "aggregate_id",
            "aggregate_version",
            name="uq_outbox_events_aggregate_stream",
        ),
        sa.CheckConstraint(
            "aggregate_type IN ('user', 'staff_assignment')",
            name="ck_outbox_events_aggregate_type",
        ),
        sa.Index(
            "ix_outbox_events_pending",
            "created_at",
            postgresql_where=sa.text("published_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)  # = event_id
    aggregate_type: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    aggregate_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    event_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("1")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(postgresql.JSONB, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        _TZ, nullable=False, server_default=sa.text("now()")
    )
    published_at: Mapped[datetime | None] = mapped_column(_TZ, nullable=True)
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("0"))
    last_error: Mapped[str | None] = mapped_column(sa.Text, nullable=True)


class ProcessedEventModel(Base):
    __tablename__ = "processed_events"

    consumer: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        _TZ, nullable=False, server_default=sa.text("now()")
    )


class IdempotencyKeyModel(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        sa.CheckConstraint(
            "state IN ('IN_PROGRESS', 'COMPLETED')", name="ck_idempotency_keys_state"
        ),
        sa.Index("ix_idempotency_keys_expires_at", "expires_at"),
    )

    actor_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    key: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True)
    method: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    path: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    state: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    response_status: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(postgresql.JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        _TZ, nullable=False, server_default=sa.text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)


class AdminAuditLogModel(Base):
    """Append-only (enforced by triggers). No foreign keys: rows outlive anonymised users."""

    __tablename__ = "admin_audit_log"
    __table_args__ = (
        sa.Index("ix_admin_audit_log_occurred_at", "occurred_at"),
        sa.Index("ix_admin_audit_log_target_id", "target_id"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(_TZ, nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    action: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(sa.String(32), nullable=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
    )
