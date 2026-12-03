"""Loaders for the role policy (YAML) and the dev accounts (JSON). Strict validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from src.application.seeding import DevAccountSpec, DevSeedData
from src.domain.errors import InvalidValueError
from src.domain.role import Role
from src.domain.value_objects import Email, FullName, Permission, RoleName

_POLICY_VERSION = 1
_DEV_ACCOUNTS_VERSION = 1


class SeedDataError(Exception):
    """A policy or seed data file is malformed."""


@dataclass(frozen=True, slots=True)
class RolePolicy:
    version: int
    roles: tuple[Role, ...]


# policy


def load_role_policy(path: Path) -> RolePolicy:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SeedDataError(f"cannot read policy file {path}") from error
    return parse_role_policy(text)


def parse_role_policy(text: str) -> RolePolicy:
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise SeedDataError("the policy file is not valid YAML") from error
    if not isinstance(document, dict):
        raise SeedDataError("the policy file must contain a mapping")
    unknown = set(document) - {"version", "roles"}
    if unknown:
        raise SeedDataError(f"unknown top-level keys: {sorted(map(str, unknown))}")
    if document.get("version") != _POLICY_VERSION:
        raise SeedDataError(f"unsupported policy version (expected {_POLICY_VERSION})")

    raw_roles = document.get("roles")
    if not isinstance(raw_roles, dict):
        raise SeedDataError("'roles' must be a mapping")
    expected = {role.value for role in RoleName}
    found = {str(name) for name in raw_roles}
    if found != expected:
        raise SeedDataError(
            f"roles must be exactly {sorted(expected)}; "
            f"missing={sorted(expected - found)} unexpected={sorted(found - expected)}"
        )

    roles = tuple(_parse_role(role_name, raw_roles[role_name.value]) for role_name in RoleName)
    return RolePolicy(version=_POLICY_VERSION, roles=roles)


def _parse_role(role_name: RoleName, entry: Any) -> Role:
    label = f"role {role_name.value}"
    if not isinstance(entry, dict) or set(entry) != {"description", "permissions"}:
        raise SeedDataError(f"{label}: expected exactly 'description' and 'permissions'")
    description = entry["description"]
    codes = entry["permissions"]
    if not isinstance(description, str) or not description.strip():
        raise SeedDataError(f"{label}: description must be a non-empty string")
    if not isinstance(codes, list) or not all(isinstance(code, str) for code in codes):
        raise SeedDataError(f"{label}: permissions must be a list of strings")
    if len(set(codes)) != len(codes):
        raise SeedDataError(f"{label}: duplicate permission codes")
    try:
        permissions = frozenset(Permission(code) for code in codes)
        return Role(name=role_name, description=description.strip(), permissions=permissions)
    except InvalidValueError as error:
        raise SeedDataError(f"{label}: {error.message}") from error


# dev accounts


def load_dev_accounts(path: Path) -> DevSeedData:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SeedDataError(f"cannot read dev accounts file {path}") from error
    return parse_dev_accounts(text)


def parse_dev_accounts(text: str) -> DevSeedData:
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        raise SeedDataError("the dev accounts file is not valid JSON") from error
    if not isinstance(document, dict) or document.get("version") != _DEV_ACCOUNTS_VERSION:
        raise SeedDataError(
            f"dev accounts: expected an object with version {_DEV_ACCOUNTS_VERSION}"
        )

    raw_accounts = document.get("accounts")
    if not isinstance(raw_accounts, list) or not raw_accounts:
        raise SeedDataError("dev accounts: 'accounts' must be a non-empty list")
    accounts = tuple(_parse_account(entry) for entry in raw_accounts)

    for attribute in ("key", "user_id", "email"):
        values = [
            getattr(spec, attribute).value if attribute == "email" else getattr(spec, attribute)
            for spec in accounts
        ]
        if len(set(values)) != len(values):
            raise SeedDataError(f"dev accounts: duplicate {attribute}")

    by_key = {spec.key: spec for spec in accounts}
    raw_assignments = document.get("staff_assignments", [])
    if not isinstance(raw_assignments, list):
        raise SeedDataError("dev accounts: 'staff_assignments' must be a list")
    assignments: list[tuple[UUID, UUID]] = []
    for item in raw_assignments:
        if not isinstance(item, dict) or set(item) != {"staff", "doctor"}:
            raise SeedDataError("dev accounts: an assignment needs exactly 'staff' and 'doctor'")
        staff = by_key.get(item["staff"])
        doctor = by_key.get(item["doctor"])
        if staff is None or doctor is None:
            raise SeedDataError("dev accounts: an assignment refers to an unknown key")
        if staff.role is not RoleName.STAFF or doctor.role is not RoleName.DOCTOR:
            raise SeedDataError("dev accounts: assignments link a STAFF account to a DOCTOR")
        assignments.append((staff.user_id, doctor.user_id))

    return DevSeedData(accounts=accounts, staff_assignments=tuple(assignments))


def _parse_account(entry: Any) -> DevAccountSpec:
    required = {"key", "id", "email", "first_name", "last_name", "role"}
    if not isinstance(entry, dict) or set(entry) != required:
        raise SeedDataError(f"dev accounts: each account needs exactly {sorted(required)}")
    try:
        return DevAccountSpec(
            key=str(entry["key"]),
            user_id=UUID(str(entry["id"])),
            email=Email(str(entry["email"])),
            full_name=FullName(str(entry["first_name"]), str(entry["last_name"])),
            role=RoleName.parse(str(entry["role"])),
        )
    except (ValueError, InvalidValueError) as error:
        raise SeedDataError(f"dev accounts: invalid account '{entry.get('key')}'") from error
