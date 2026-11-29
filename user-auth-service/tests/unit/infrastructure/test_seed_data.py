from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from uuid import UUID

import pytest
import yaml

from src.domain.value_objects import RoleName
from src.infrastructure.seed_data import (
    SeedDataError,
    load_dev_accounts,
    load_role_policy,
    parse_dev_accounts,
    parse_role_policy,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
POLICY_FILE = REPO_ROOT / "shared" / "policy" / "role-permissions.yaml"
DEV_ACCOUNTS_FILE = REPO_ROOT / "shared" / "dev" / "dev-accounts.json"

SELF_SERVICE = {"profile:read:self", "profile:update:self"}
ADMIN_CODES = SELF_SERVICE | {
    "user:read:any",
    "user:create:privileged",
    "user:deactivate",
    "role:assign",
    "staff:assign",
    "dlq:inspect",
    "dlq:replay",
}
EXPECTED_MATRIX = {
    RoleName.PATIENT: SELF_SERVICE,
    RoleName.DOCTOR: SELF_SERVICE,
    RoleName.STAFF: SELF_SERVICE,
    RoleName.ADMIN: ADMIN_CODES,
    RoleName.SUPER_ADMIN: ADMIN_CODES | {"audit:read"},
}


# real files


def test_real_policy_matches_the_permission_matrix() -> None:
    policy = load_role_policy(POLICY_FILE)
    actual = {role.name: {p.code for p in role.permissions} for role in policy.roles}
    assert actual == EXPECTED_MATRIX


def test_real_policy_lists_every_role_once_in_enum_order() -> None:
    policy = load_role_policy(POLICY_FILE)
    assert [role.name for role in policy.roles] == list(RoleName)


def test_only_super_admin_reads_the_audit_log() -> None:
    policy = load_role_policy(POLICY_FILE)
    holders = {
        role.name for role in policy.roles if any(p.code == "audit:read" for p in role.permissions)
    }
    assert holders == {RoleName.SUPER_ADMIN}


def test_real_dev_accounts_cover_every_role_with_fixed_ids() -> None:
    data = load_dev_accounts(DEV_ACCOUNTS_FILE)
    assert [spec.role for spec in data.accounts] == list(RoleName)
    assert data.accounts[0].user_id == UUID("00000000-0000-4000-8000-000000000001")
    assert {spec.user_id.version for spec in data.accounts} == {4}
    assert all(spec.email.value.endswith("@clinilink.test") for spec in data.accounts)


def test_real_dev_assignment_links_staff_to_doctor() -> None:
    data = load_dev_accounts(DEV_ACCOUNTS_FILE)
    by_role = {spec.role: spec.user_id for spec in data.accounts}
    assert data.staff_assignments == ((by_role[RoleName.STAFF], by_role[RoleName.DOCTOR]),)


# invalid policy


def valid_policy() -> dict[str, Any]:
    return {
        "version": 1,
        "roles": {
            role.value: {"description": "d", "permissions": ["profile:read:self"]}
            for role in RoleName
        },
    }


def dump(document: Any) -> str:
    return cast(str, yaml.safe_dump(document))


def mutate(change: Callable[[dict[str, Any]], None]) -> str:
    document = copy.deepcopy(valid_policy())
    change(document)
    return dump(document)


def test_valid_policy_parses() -> None:
    assert len(parse_role_policy(dump(valid_policy())).roles) == 5


@pytest.mark.parametrize(
    "text",
    [
        "roles: [unclosed",
        "- just\n- a list",
        mutate(lambda d: d.update(version=2)),
        mutate(lambda d: d.update(extra=1)),
        mutate(lambda d: d["roles"].pop("STAFF")),
        mutate(lambda d: d["roles"].update(ROOT={"description": "d", "permissions": []})),
        mutate(lambda d: d["roles"]["ADMIN"].update(extra=True)),
        mutate(lambda d: d["roles"]["ADMIN"].update(description="  ")),
        mutate(lambda d: d["roles"]["ADMIN"].update(permissions="profile:read:self")),
        mutate(lambda d: d["roles"]["ADMIN"].update(permissions=["Bad:Code"])),
        mutate(lambda d: d["roles"]["ADMIN"].update(permissions=["a:b", "a:b"])),
        mutate(lambda d: d["roles"]["ADMIN"].pop("permissions")),
    ],
)
def test_invalid_policies_are_rejected(text: str) -> None:
    with pytest.raises(SeedDataError):
        parse_role_policy(text)


def test_missing_policy_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(SeedDataError):
        load_role_policy(tmp_path / "missing.yaml")


# invalid dev accounts


def valid_dev_accounts() -> dict[str, Any]:
    return json.loads(DEV_ACCOUNTS_FILE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def mutate_dev(change: Callable[[dict[str, Any]], None]) -> str:
    document = copy.deepcopy(valid_dev_accounts())
    change(document)
    return json.dumps(document)


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[]",
        mutate_dev(lambda d: d.update(version=9)),
        mutate_dev(lambda d: d.update(accounts=[])),
        mutate_dev(lambda d: d["accounts"][0].update(id="not-a-uuid")),
        mutate_dev(lambda d: d["accounts"][0].update(email="nope")),
        mutate_dev(lambda d: d["accounts"][0].update(role="ROOT")),
        mutate_dev(lambda d: d["accounts"][0].pop("last_name")),
        mutate_dev(lambda d: d["accounts"][1].update(email=d["accounts"][0]["email"])),
        mutate_dev(lambda d: d["accounts"][1].update(id=d["accounts"][0]["id"])),
        mutate_dev(lambda d: d["accounts"][1].update(key=d["accounts"][0]["key"])),
        mutate_dev(lambda d: d.update(staff_assignments=[{"staff": "ghost", "doctor": "doctor"}])),
        mutate_dev(
            lambda d: d.update(staff_assignments=[{"staff": "patient", "doctor": "doctor"}])
        ),
        mutate_dev(lambda d: d.update(staff_assignments=[{"staff": "staff"}])),
    ],
)
def test_invalid_dev_accounts_are_rejected(text: str) -> None:
    with pytest.raises(SeedDataError):
        parse_dev_accounts(text)
