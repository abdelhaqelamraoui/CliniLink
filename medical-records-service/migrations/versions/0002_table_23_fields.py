"""Fields of the architecture document's Table 23: follow_up_recommended, doctor_notes.

Both are nullable: reports written before have neither, and NULL means "not stated".

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reports", sa.Column("follow_up_recommended", sa.Boolean(), nullable=True))
    op.add_column("reports", sa.Column("doctor_notes", sa.Text(), nullable=True))


def downgrade() -> None:
    """Loses the values of both columns."""
    op.drop_column("reports", "doctor_notes")
    op.drop_column("reports", "follow_up_recommended")
