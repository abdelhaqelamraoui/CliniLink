"""Tests run on SQLite in memory: no PostgreSQL, broker or Keycloak needed."""

import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["MESSAGING_ENABLED"] = "false"
os.environ["SEED_DEV_DATA"] = "false"
os.environ["AUTH_JWKS_URL"] = "http://keycloak.test/certs"
os.environ["AUTH_ISSUER"] = "http://keycloak.test/realms/clinilink"
