"""add transactional outbox

Revision ID: b7a3d9c1e204
Revises: 1e252a17a794
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7a3d9c1e204"
down_revision: Union[str, Sequence[str], None] = "1e252a17a794"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column(
            "event_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("event_version", sa.Integer(), nullable=False),
        sa.Column(
            "aggregate_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),
        sa.Column("aggregate_version", sa.Integer(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "correlation_id",
            sa.String(length=128),
            nullable=False,
        ),
        sa.Column("producer", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("event_id"),
    )

    op.create_index(
        "ix_outbox_events_published_at",
        "outbox_events",
        ["published_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_outbox_events_published_at",
        table_name="outbox_events",
    )
    op.drop_table("outbox_events")