"""no overlapping active appointments

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-30 14:40:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The active appointments of a doctor never overlap."""
    overlap = op.get_bind().execute(sa.text("""
        SELECT a.id, b.id
        FROM appointments a
        JOIN appointments b
          ON b.doctor_id = a.doctor_id AND b.id > a.id
         AND b.start_at < a.end_at AND a.start_at < b.end_at
        WHERE a.status IN ('CONFIRMED', 'CHECKED_IN')
          AND b.status IN ('CONFIRMED', 'CHECKED_IN')
        LIMIT 20
    """)).all()
    if overlap:
        pairs = ", ".join(f"{a} and {b}" for a, b in overlap)
        raise RuntimeError(
            f"These active appointments overlap, cancel or move one of each pair first: {pairs}"
        )
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        ALTER TABLE appointments
        ADD CONSTRAINT ex_appointments_active_overlap
        EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&)
        WHERE (status IN ('CONFIRMED', 'CHECKED_IN'))
    """)


def downgrade() -> None:
    # The extension stays: something else in the database may use it.
    op.drop_constraint('ex_appointments_active_overlap', 'appointments')
