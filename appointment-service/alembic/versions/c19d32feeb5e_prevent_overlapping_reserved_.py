
"""prevent overlapping reserved appointments

Revision ID: c19d32feeb5e
Revises: 09d5e6990e26
"""

from typing import Sequence, Union

from alembic import op


revision: str = "c19d32feeb5e"
down_revision: Union[str, Sequence[str], None] = "09d5e6990e26"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Prevent overlapping reserved appointments for the same doctor."""

    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.execute(
        """
        ALTER TABLE appointments
        ADD CONSTRAINT ex_appointments_no_overlapping_reserved_slots
        EXCLUDE USING gist (
            doctor_id WITH =,
            tstzrange(start_at, end_at, '[)') WITH &&
        )
        WHERE (status = 'RESERVED')
        """
    )


def downgrade() -> None:
    """Remove the appointment overlap constraint."""

    op.drop_constraint(
        "ex_appointments_no_overlapping_reserved_slots",
        "appointments",
        type_="exclude",
    )
