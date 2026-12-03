"""Idempotency decisions and request fingerprints."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class IdempotencyOutcome(StrEnum):
    NEW = "new"  # first time (or an expired/abandoned record): go ahead
    REPLAY = "replay"  # same request already completed: return the stored result
    REUSED = "reused"  # same key, different request
    IN_PROGRESS = "in_progress"  # same request, still running


@dataclass(frozen=True, slots=True)
class IdempotencyDecision:
    outcome: IdempotencyOutcome
    response_status: int | None = None
    response_body: Mapping[str, Any] | None = None


def request_fingerprint(method: str, path: str, payload: Mapping[str, Any]) -> str:
    """Stable SHA-256 of method + path + body (key order does not matter)."""
    canonical = json.dumps(
        {"method": method.upper(), "path": path, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()
