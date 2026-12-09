"""Resources (rooms, equipment, labs) managed by this service.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

RESOURCE_TYPE = sa.Enum("ROOM", "EQUIPMENT", "LAB", name="resource_type")
RESOURCE_STATUS = sa.Enum("AVAILABLE", "IN_USE", "MAINTENANCE", name="resource_status")


def upgrade() -> None:
    op.create_table(
        "resources",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("facility_id", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("type", RESOURCE_TYPE, nullable=False),
        sa.Column("status", RESOURCE_STATUS, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("facility_id", "name", name="uq_resource_facility_name"),
    )
    op.create_index("ix_resources_facility_id", "resources", ["facility_id"])


def downgrade() -> None:
    op.drop_index("ix_resources_facility_id", table_name="resources")
    op.drop_table("resources")
    RESOURCE_STATUS.drop(op.get_bind(), checkfirst=True)
    RESOURCE_TYPE.drop(op.get_bind(), checkfirst=True)
