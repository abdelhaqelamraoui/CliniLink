from __future__ import annotations

from src.application.idempotency import request_fingerprint

BODY = {"email": "a@b.fr", "role": "DOCTOR", "phone": None}


def test_fingerprint_ignores_key_order() -> None:
    reordered = {"phone": None, "role": "DOCTOR", "email": "a@b.fr"}
    assert request_fingerprint("POST", "/p", BODY) == request_fingerprint("POST", "/p", reordered)


def test_fingerprint_changes_with_method_path_or_payload() -> None:
    base = request_fingerprint("POST", "/p", BODY)
    assert request_fingerprint("PUT", "/p", BODY) != base
    assert request_fingerprint("POST", "/q", BODY) != base
    assert request_fingerprint("POST", "/p", {**BODY, "role": "STAFF"}) != base


def test_fingerprint_is_case_insensitive_for_the_method() -> None:
    assert request_fingerprint("post", "/p", BODY) == request_fingerprint("POST", "/p", BODY)


def test_fingerprint_is_a_sha256_hex_digest() -> None:
    assert len(request_fingerprint("POST", "/p", BODY)) == 64
