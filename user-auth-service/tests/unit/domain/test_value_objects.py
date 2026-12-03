from __future__ import annotations

from datetime import date

import pytest

from src.domain.errors import InvalidValueError
from src.domain.value_objects import (
    DateOfBirth,
    Email,
    FullName,
    Permission,
    PhoneNumber,
    RoleName,
)


def test_email_is_trimmed_and_lowercased() -> None:
    assert Email("  Alice@Example.COM ").value == "alice@example.com"


def test_equal_emails_after_normalisation() -> None:
    assert Email("A@B.fr") == Email("a@b.fr")


@pytest.mark.parametrize(
    "raw",
    ["", "no-at-sign", "a@b", "a b@c.de", "@c.de", "a@.de", "x" * 250 + "@a.com"],
)
def test_invalid_email_is_rejected(raw: str) -> None:
    with pytest.raises(InvalidValueError):
        Email(raw)


def test_error_message_never_contains_the_rejected_value() -> None:
    with pytest.raises(InvalidValueError) as error:
        Email("secret-value-without-at")
    assert "secret-value" not in str(error.value)


def test_full_name_collapses_whitespace() -> None:
    name = FullName("  Jean   Pierre ", "  De  La Tour")
    assert name.first_name == "Jean Pierre"
    assert name.last_name == "De La Tour"
    assert name.display == "Jean Pierre De La Tour"


@pytest.mark.parametrize(
    ("first", "last"),
    [("", "Martin"), ("Alice", "   "), ("A" * 101, "Martin"), ("Al\x00ice", "Martin")],
)
def test_invalid_full_name_is_rejected(first: str, last: str) -> None:
    with pytest.raises(InvalidValueError):
        FullName(first, last)


def test_full_name_accepts_non_latin_scripts() -> None:
    assert FullName("بهيج", "غزال").display == "بهيج غزال"


def test_phone_is_normalised_to_e164() -> None:
    assert PhoneNumber("+33 6 12 34 56 78").value == "+33612345678"
    assert PhoneNumber("+1 (415) 555-0100").value == "+14155550100"


@pytest.mark.parametrize(
    "raw", ["0612345678", "+0123456789", "+1234", "+33abc", "", "+" + "1" * 16]
)
def test_invalid_phone_is_rejected(raw: str) -> None:
    with pytest.raises(InvalidValueError):
        PhoneNumber(raw)


def test_date_of_birth_accepts_today_and_past() -> None:
    today = date(2026, 11, 27)
    assert DateOfBirth.of(today, today=today).value == today
    assert DateOfBirth.of(date(1990, 5, 17), today=today).value == date(1990, 5, 17)


def test_date_of_birth_in_the_future_is_rejected() -> None:
    with pytest.raises(InvalidValueError):
        DateOfBirth.of(date(2026, 11, 28), today=date(2026, 11, 27))


def test_date_of_birth_before_1900_is_rejected() -> None:
    with pytest.raises(InvalidValueError):
        DateOfBirth(date(1899, 12, 31))


def test_role_name_parse_is_case_and_space_insensitive() -> None:
    assert RoleName.parse(" doctor ") is RoleName.DOCTOR
    assert RoleName.parse("super_admin") is RoleName.SUPER_ADMIN


def test_unknown_role_name_is_rejected() -> None:
    with pytest.raises(InvalidValueError):
        RoleName.parse("root")


@pytest.mark.parametrize(
    "code", ["profile:read:self", "user:deactivate", "dlq:inspect", "role:assign", "audit:read"]
)
def test_valid_permission_codes(code: str) -> None:
    assert Permission(code).code == code


@pytest.mark.parametrize(
    "code", ["", "profile", "User:read", "a:b:c:d", "profile:read:", ":read", "profile:1read"]
)
def test_invalid_permission_codes(code: str) -> None:
    with pytest.raises(InvalidValueError):
        Permission(code)


def test_permission_parts() -> None:
    scoped = Permission("user:read:any")
    assert (scoped.resource, scoped.action, scoped.scope) == ("user", "read", "any")
    unscoped = Permission("audit:read")
    assert unscoped.scope is None
