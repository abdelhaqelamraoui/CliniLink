
from __future__ import annotations

import json
from datetime import datetime
from typing import TypedDict
from uuid import UUID

from src.domain.events import (
    DomainEvent,
    StaffAssigned,
    StaffUnassigned,
    UserAccountCreated,
    UserDeactivated,
    UserProfileUpdated,
    UserReactivated,
    UserRoleChanged,
)
from tests.unit.domain.helpers import ACTOR_ID, DOCTOR_A, NOW, TARGET_ID


class CommonEventFields(TypedDict):
    aggregate_id: UUID
    aggregate_version: int
    occurred_at: datetime


COMMON: CommonEventFields = {
    "aggregate_id": TARGET_ID,
    "aggregate_version": 1,
    "occurred_at": NOW,
}


def all_events() -> list[DomainEvent]:
    return [
        UserAccountCreated(
            **COMMON,
            email="a@b.fr",
            first_name="A",
            last_name="B",
            role="PATIENT",
            created_by=None,
        ),
        UserProfileUpdated(**COMMON, changed_fields=("phone",)),
        UserRoleChanged(
            **COMMON,
            previous_role="PATIENT",
            new_role="DOCTOR",
            changed_by=ACTOR_ID,
        ),
        UserDeactivated(**COMMON, deactivated_by=ACTOR_ID),
        UserReactivated(**COMMON, reactivated_by=ACTOR_ID),
        StaffAssigned(
            **COMMON,
            target_kind="DOCTOR",
            target_id=DOCTOR_A,
            assigned_by=ACTOR_ID,
        ),
        StaffUnassigned(
            **COMMON,
            target_kind="DOCTOR",
            target_id=DOCTOR_A,
            unassigned_by=ACTOR_ID,
        ),
    ]


def test_event_types_match_the_contract() -> None:
    assert {event.event_type for event in all_events()} == {
        "UserAccountCreated",
        "UserProfileUpdated",
        "UserRoleChanged",
        "UserDeactivated",
        "UserReactivated",
        "StaffAssigned",
        "StaffUnassigned",
    }


def test_payloads_are_json_serialisable() -> None:
    for event in all_events():
        json.dumps(event.payload())


def test_every_event_gets_a_distinct_uuid() -> None:
    ids = [event.event_id for event in all_events()]
    assert len(set(ids)) == len(ids)
    assert all(isinstance(event_id, UUID) and event_id.version == 4 for event_id in ids)


def test_profile_updated_payload_carries_no_personal_values() -> None:
    payload = UserProfileUpdated(
        **COMMON,
        changed_fields=("phone", "full_name"),
    ).payload()

    assert payload == {
        "user_id": str(TARGET_ID),
        "changed_fields": ["phone", "full_name"],
    }
