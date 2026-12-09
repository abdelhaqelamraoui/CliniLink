"""add affected-period availability requests

Revision ID: e7b4c91a2d60
Revises: d7458972e4ef
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7b4c91a2d60"
down_revision: Union[str, Sequence[str], None] = "d7458972e4ef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "availability_requests",
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=False),
        sa.Column("affected_periods", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("operation_id"),
    )

    op.create_index(
        op.f("ix_availability_requests_doctor_id"),
        "availability_requests",
        ["doctor_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_availability_requests_doctor_id"),
        table_name="availability_requests",
    )
    op.drop_table("availability_requests")