"""Operational commands. Run inside a container:

  docker compose -f user-auth-service/compose.yaml run --rm ms1-cli sync-policy
  docker compose -f user-auth-service/compose.yaml run --rm ms1-cli seed-dev
  docker compose -f user-auth-service/compose.yaml run --rm ms1-cli bootstrap-super-admin \
      --email <email> --keycloak-sub <uuid>
  docker compose -f user-auth-service/compose.yaml run --rm ms1-cli relay-outbox --once

Exit codes: 0 ok | 1 invalid input or configuration | 2 refused (seed-dev outside dev)
            | 3 precondition failed (e.g. a SUPER_ADMIN already exists, email taken).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from src.application.seeding import (
    BootstrapRefused,
    SeedConflict,
    SeedRefused,
    bootstrap_super_admin,
    seed_dev_accounts,
    sync_role_policy,
)
from src.domain.errors import DomainError, InvalidValueError
from src.domain.value_objects import Email, FullName
from src.infrastructure.messaging.relay import AioPikaPublisher, OutboxRelay, RelayConfig
from src.infrastructure.persistence.database import create_engine, create_session_factory
from src.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from src.infrastructure.seed_data import SeedDataError, load_dev_accounts, load_role_policy
from src.infrastructure.settings import load_relay_settings

EXIT_FAILURE = 1
EXIT_REFUSED = 2
EXIT_PRECONDITION = 3


class CliError(Exception):
    """Configuration problem (missing environment variable)."""


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise CliError(f"environment variable {name} is required")
    return value


def _uuid(raw: str) -> UUID:
    try:
        return UUID(raw)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a UUID") from error


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ms1-cli", description="CliniLink MS1 operations")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync-policy", help="make roles/permissions equal shared/policy YAML")
    commands.add_parser("seed-dev", help="create dev accounts (refuses unless APP_ENV=dev)")
    bootstrap = commands.add_parser(
        "bootstrap-super-admin", help="create the FIRST SUPER_ADMIN (production bootstrap)"
    )
    bootstrap.add_argument("--email", required=True)
    bootstrap.add_argument("--keycloak-sub", required=True, type=_uuid)
    bootstrap.add_argument("--first-name", default="Super")
    bootstrap.add_argument("--last-name", default="Administrator")
    relay = commands.add_parser("relay-outbox", help="publish pending outbox events to RabbitMQ")
    relay.add_argument("--once", action="store_true", help="process one batch and exit")
    return parser


async def _run(args: argparse.Namespace) -> int:
    engine = create_engine(_require_env("MS1_DATABASE_URL"))
    session_factory = create_session_factory(engine)

    def uow_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    now = datetime.now(UTC)
    try:
        if args.command == "sync-policy":
            policy = load_role_policy(Path(_require_env("POLICY_FILE")))
            await sync_role_policy(uow_factory, policy.roles)
            permission_count = len({p.code for role in policy.roles for p in role.permissions})
            print(f"policy synced: {len(policy.roles)} roles, {permission_count} permissions")
        elif args.command == "seed-dev":
            data = load_dev_accounts(Path(_require_env("DEV_ACCOUNTS_FILE")))
            report = await seed_dev_accounts(
                uow_factory, app_env=os.environ.get("APP_ENV"), data=data, now=now
            )
            print(
                f"seed-dev: created={','.join(report.created) or '-'} "
                f"skipped={','.join(report.skipped) or '-'} "
                f"staff_assignments_created={report.assignments_created}"
            )
        elif args.command == "relay-outbox":
            relay_settings = load_relay_settings()
            publisher = AioPikaPublisher(relay_settings.rabbitmq_url)
            relay = OutboxRelay(
                session_factory=session_factory,
                publisher=publisher,
                config=RelayConfig(
                    exchange=relay_settings.outbox_exchange,
                    dlx_exchange=relay_settings.outbox_dlx_exchange,
                    batch_size=relay_settings.outbox_batch_size,
                    max_attempts=relay_settings.outbox_max_attempts,
                    retry_base_delay_seconds=relay_settings.outbox_retry_base_delay_seconds,
                    consumer_name=relay_settings.outbox_consumer_name,
                ),
            )
            try:
                if args.once:
                    published = await relay.publish_batch(now=now)
                    print(f"relay-outbox: published={published}")
                else:
                    await relay.run_forever(
                        poll_interval_seconds=relay_settings.outbox_poll_interval_seconds
                    )
            finally:
                await publisher.close()
        else:
            account_id = await bootstrap_super_admin(
                uow_factory,
                user_id=args.keycloak_sub,
                email=Email(args.email),
                full_name=FullName(args.first_name, args.last_name),
                now=now,
            )
            print(f"bootstrap: SUPER_ADMIN created with id {account_id}")
    finally:
        await engine.dispose()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except (SeedDataError, CliError, InvalidValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_FAILURE
    except SeedRefused as error:
        print(f"refused: {error}", file=sys.stderr)
        return EXIT_REFUSED
    except (BootstrapRefused, SeedConflict, DomainError) as error:
        print(f"precondition failed: {error}", file=sys.stderr)
        return EXIT_PRECONDITION


if __name__ == "__main__":
    raise SystemExit(main())