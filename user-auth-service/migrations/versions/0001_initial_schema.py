"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-29 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    tz = sa.DateTime(timezone=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(16), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", tz, nullable=False),
        sa.Column("updated_at", tz, nullable=False),
        sa.Column("anonymised_at", tz, nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'DEACTIVATED', 'PENDING')", name="ck_users_status"
        ),
        sa.CheckConstraint("version >= 1", name="ck_users_version_positive"),
    )
    op.create_index("ix_users_status", "users", ["status"])

    op.create_table(
        "roles",
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("name"),
        sa.CheckConstraint(
            "name IN ('PATIENT', 'DOCTOR', 'STAFF', 'ADMIN', 'SUPER_ADMIN')",
            name="ck_roles_name",
        ),
    )

    op.create_table(
        "permissions",
        sa.Column("code", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("code"),
        sa.CheckConstraint(
            "code ~ '^[a-z][a-z_]*:[a-z][a-z_]*(:[a-z][a-z_]*)?$'",
            name="ck_permissions_code_format",
        ),
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_name", sa.String(32), nullable=False),
        sa.Column("permission_code", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("role_name", "permission_code"),
        sa.ForeignKeyConstraint(
            ["role_name"], ["roles.name"], name="fk_role_permissions_role_name", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name="fk_role_permissions_permission_code",
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_name", sa.String(32), nullable=False),
        sa.Column("assigned_at", tz, nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("user_id", "role_name"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_roles_user_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["role_name"], ["roles.name"], name="fk_user_roles_role_name", ondelete="RESTRICT"
        ),
    )

    op.create_table(
        "staff_assignment_sets",
        sa.Column("staff_user_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", tz, nullable=False),
        sa.PrimaryKeyConstraint("staff_user_id"),
        sa.ForeignKeyConstraint(
            ["staff_user_id"],
            ["users.id"],
            name="fk_staff_assignment_sets_user_id",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("version >= 0", name="ck_staff_assignment_sets_version"),
    )

    op.create_table(
        "staff_assignments",
        sa.Column("staff_user_id", sa.Uuid(), nullable=False),
        sa.Column("target_kind", sa.String(16), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_at", tz, nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("staff_user_id", "target_kind", "target_id"),
        sa.ForeignKeyConstraint(
            ["staff_user_id"],
            ["staff_assignment_sets.staff_user_id"],
            name="fk_staff_assignments_staff_user_id",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "target_kind IN ('DOCTOR', 'FACILITY')", name="ck_staff_assignments_target_kind"
        ),
    )
    op.create_index(
        "ix_staff_assignments_target", "staff_assignments", ["target_kind", "target_id"]
    )

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("aggregate_type", sa.String(32), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("aggregate_version", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("event_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column("occurred_at", tz, nullable=False),
        sa.Column("created_at", tz, nullable=False, server_default=sa.text("now()")),
        sa.Column("published_at", tz, nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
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
    )
    op.create_index(
        "ix_outbox_events_pending",
        "outbox_events",
        ["created_at"],
        postgresql_where=sa.text("published_at IS NULL"),
    )

    op.create_table(
        "processed_events",
        sa.Column("consumer", sa.String(64), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", tz, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("consumer", "event_id"),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("path", sa.String(255), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", tz, nullable=False, server_default=sa.text("now()")),
        sa.Column("expires_at", tz, nullable=False),
        sa.PrimaryKeyConstraint("actor_id", "key"),
        sa.CheckConstraint(
            "state IN ('IN_PROGRESS', 'COMPLETED')", name="ck_idempotency_keys_state"
        ),
    )
    op.create_index("ix_idempotency_keys_expires_at", "idempotency_keys", ["expires_at"])

    op.create_table(
        "admin_audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("occurred_at", tz, nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column(
            "details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_audit_log_occurred_at", "admin_audit_log", ["occurred_at"])
    op.create_index("ix_admin_audit_log_target_id", "admin_audit_log", ["target_id"])

    # Append-only guard. DELETE is allowed only inside a transaction that ran
    #   SET LOCAL clinilink.audit_purge = 'on'
    # (the retention purge job). UPDATE and TRUNCATE are never allowed.
    op.execute(
        """
        CREATE FUNCTION admin_audit_log_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND current_setting('clinilink.audit_purge', true) = 'on' THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'admin_audit_log is append-only' USING ERRCODE = '42501';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_admin_audit_log_guard_rows
        BEFORE UPDATE OR DELETE ON admin_audit_log
        FOR EACH ROW EXECUTE FUNCTION admin_audit_log_guard()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_admin_audit_log_guard_truncate
        BEFORE TRUNCATE ON admin_audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION admin_audit_log_guard()
        """
    )


def downgrade() -> None:
    op.drop_table("admin_audit_log")  # drops its triggers with it
    op.execute("DROP FUNCTION admin_audit_log_guard()")
    op.drop_table("idempotency_keys")
    op.drop_table("processed_events")
    op.drop_table("outbox_events")
    op.drop_table("staff_assignments")
    op.drop_table("staff_assignment_sets")
    op.drop_table("user_roles")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("users")
