"""Tests on real servers. They are skipped unless their address is given:

- TEST_DATABASE_URL: a PostgreSQL account that may create databases. Every test creates
  its own database, migrates it with Alembic and drops it; existing databases are not
  touched.
- TEST_RABBITMQ_URL: a RabbitMQ virtual host. Every test creates its own exchange and
  queue and deletes them; the platform's queues are not touched.
"""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker

SERVICE = Path(__file__).resolve().parents[2]


def alembic(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    """The command docker-entrypoint.sh runs."""
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=SERVICE,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )


def migrate(url: str, *args: str) -> None:
    done = alembic(url, *args)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.fixture
def database_url():
    """The address of a new, empty database."""
    server = os.environ.get("TEST_DATABASE_URL")
    if not server:
        pytest.skip("TEST_DATABASE_URL is not set")
    name = f"ms3_test_{uuid4().hex[:12]}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    yield make_url(server).set(database=name).render_as_string(hide_password=False)
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def sessions(database_url):
    """Sessions on a migrated database, set up like the service's own."""
    migrate(database_url, "upgrade", "head")
    engine = create_engine(database_url, pool_pre_ping=True)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def rabbitmq_url() -> str:
    url = os.environ.get("TEST_RABBITMQ_URL")
    if not url:
        pytest.skip("TEST_RABBITMQ_URL is not set")
    return url
