from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.config import DATABASE_URL
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.availability_change_operation_model import (
    AvailabilityChangeOperationModel,
)
from app.infrastructure.persistence.idempotency_record_model import (
    IdempotencyRecordModel,
)
from app.infrastructure.persistence.outbox_event_model import (
    OutboxEventModel,
)


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# Importing the models registers their tables in Base.metadata.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""

    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using a live database connection."""

    connectable = create_engine(
        DATABASE_URL,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()