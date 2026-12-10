
"""Add index for dead-lettered outbox events.

Revision ID: f2c8a6d91b34
Revises: e7b4c91a2d60
"""

from typing import Sequence, Union

from alembic import op


revision: str = "f2c8a6d91b34"
down_revision: Union[str, Sequence[str], None] = "e7b4c91a2d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_outbox_events_dead_lettered_at",
        "outbox_events",
        ["dead_lettered_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_outbox_events_dead_lettered_at",
        table_name="outbox_events",
    )
