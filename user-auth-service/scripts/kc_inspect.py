"""Compares the LIVE Keycloak realm with what keycloak/clinilink-realm.json must produce.

Run:   docker compose -f user-auth-service/compose.yaml run --rm kc-inspect
Exit:  0 = every check passed, 1 = at least one FAIL (or Keycloak unreachable).
Standard library only. Never prints tokens or secrets.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BASE_URL = os.environ.get("KEYCLOAK_URL", "http://keycloak:8080")
EXPECTED_ISSUER = os.environ["KEYCLOAK_PUBLIC_ISSUER"]
REALM = "clinilink"
ALL_ROLES = {"PATIENT", "DOCTOR", "STAFF", "ADMIN", "SUPER_ADMIN"}

EXPECTED_REALM: dict[str, Any] = {
    "enabled": True,
    "sslRequired": "external",
    "registrationAllowed": True,
    "registrationEmailAsUsername": True,
    "editUsernameAllowed": False,
    "duplicateEmailsAllowed": False,
    "resetPasswordAllowed": True,
    "rememberMe": True,
    "verifyEmail": True,
    "internationalizationEnabled": True,
    "defaultLocale": "en",
    "accessTokenLifespan": 300,
    "ssoSessionIdleTimeout": 1800,
    "ssoSessionMaxLifespan": 36000,
    "revokeRefreshToken": True,
    "refreshTokenMaxReuse": 0,
    "defaultSignatureAlgorithm": "RS256",
    "bruteForceProtected": True,
    "permanentLockout": False,
    "failureFactor": 5,
    "otpPolicyType": "totp",
    "otpPolicyDigits": 6,
    "otpPolicyPeriod": 30,
}
POLICY_TOKENS = ("length(12)", "digits(1)", "lowerCase(1)", "upperCase(1)", "specialChars(1)")

EXPECTED_CLIENTS: dict[str, dict[str, Any]] = {
    "clinilink-web": {
        "publicClient": True,
        "standardFlowEnabled": True,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": False,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
    "clinilink-dev-tools": {
        "publicClient": True,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": True,
        "serviceAccountsEnabled": False,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
    "user-auth-service-admin": {
        "publicClient": False,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
        "consentRequired": False,
        "fullScopeAllowed": True,
    },
    "notification-service": {
        "publicClient": False,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
    "appointment-service": {
        "publicClient": False,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
    "feedback-service": {
        "publicClient": False,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
    "medical-records-service": {
        "publicClient": False,
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
        "consentRequired": False,
        "fullScopeAllowed": False,
    },
}

results: list[bool] = []


def check(ok: bool, label: str, actual: object = None) -> None:
    results.append(ok)
    suffix = "" if ok or actual is None else f"   (actual: {actual!r})"
    print(f"{'PASS' if ok else 'FAIL'}  {label}{suffix}")


def call(
    method: str, url: str, *, token: str | None = None, form: dict[str, str] | None = None
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    try:
        parsed: Any = json.loads(body) if body else None
    except ValueError:
        parsed = None
    return status, parsed


def get_token(realm: str, form: dict[str, str]) -> str | None:
    status, body = call(
        "POST", f"{BASE_URL}/realms/{realm}/protocol/openid-connect/token", form=form
    )
    if status == 200 and isinstance(body, dict) and "access_token" in body:
        return str(body["access_token"])
    return None


def claims(token: str) -> dict[str, Any]:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    decoded: dict[str, Any] = json.loads(base64.urlsafe_b64decode(payload))
    return decoded


def admin_get(token: str, path: str) -> Any:
    status, body = call("GET", f"{BASE_URL}/admin/realms/{path}", token=token)
    if status != 200:
        raise RuntimeError(f"GET {path} returned HTTP {status}")
    return body


def audiences(token_claims: dict[str, Any]) -> set[str]:
    aud = token_claims.get("aud", [])
    return {aud} if isinstance(aud, str) else set(aud)


def check_realm(token: str) -> None:
    print("\n== Realm settings ==")
    realm = admin_get(token, REALM)
    for key, expected in EXPECTED_REALM.items():
        check(realm.get(key) == expected, f"realm {key} = {expected!r}", realm.get(key))
    check(set(realm.get("supportedLocales", [])) == {"en", "fr"}, "supported locales en, fr")
    check(realm.get("smtpServer", {}).get("host") == "mailpit", "SMTP host is mailpit")
    policy = str(realm.get("passwordPolicy", ""))
    check(
        all(item in policy for item in POLICY_TOKENS),
        "password policy has length/complexity rules",
        policy,
    )

    print("\n== Realm roles ==")
    names = {role["name"] for role in admin_get(token, f"{REALM}/roles")}
    check(names >= ALL_ROLES, "the five CliniLink roles exist")
    composites = {
        role["name"] for role in admin_get(token, f"{REALM}/roles/default-roles-{REALM}/composites")
    }
    check("PATIENT" in composites, "default-roles-clinilink grants PATIENT")
    check(
        not (composites & (ALL_ROLES - {"PATIENT"})),
        "default-roles-clinilink grants no privileged role",
        composites,
    )


def find_client(token: str, client_id: str) -> dict[str, Any] | None:
    found = admin_get(token, f"{REALM}/clients?clientId={urllib.parse.quote(client_id)}")
    return found[0] if found else None


def check_clients(token: str) -> None:
    print("\n== Clients ==")
    check(
        find_client(token, "clinilink-gateway") is None, "no clinilink-gateway client (not needed)"
    )
    for client_id, flags in EXPECTED_CLIENTS.items():
        client = find_client(token, client_id)
        check(client is not None, f"client {client_id} exists")
        if client is None:
            continue
        for key, expected in flags.items():
            check(
                client.get(key) == expected, f"{client_id}: {key} = {expected!r}", client.get(key)
            )
        scopes = set(client.get("defaultClientScopes", [])) | set(
            client.get("optionalClientScopes", [])
        )
        check("offline_access" not in scopes, f"{client_id}: no offline_access scope", scopes)
        check(
            "basic" in client.get("defaultClientScopes", []),
            f"{client_id}: basic scope (sub claim)",
        )

    web = find_client(token, "clinilink-web")
    if web:
        check(
            web.get("attributes", {}).get("pkce.code.challenge.method") == "S256",
            "clinilink-web: PKCE S256",
        )
        check(
            set(web.get("redirectUris", []))
            == {"http://localhost:5173/*", "http://localhost:3000/*", "http://localhost:3001/*"},
            "clinilink-web: DEV redirect URIs",
        )
    admin = find_client(token, "user-auth-service-admin")
    if admin:
        check(
            "kc-admin-api" in admin.get("defaultClientScopes", []),
            "user-auth-service-admin: kc-admin-api default scope",
        )
        management = find_client(token, "realm-management")
        service_user = admin_get(token, f"{REALM}/clients/{admin['id']}/service-account-user")
        if management:
            mapped = {
                role["name"]
                for role in admin_get(
                    token,
                    f"{REALM}/users/{service_user['id']}/role-mappings/clients/{management['id']}",
                )
            }
            check(
                mapped == {"manage-users", "view-realm"},
                "service account has exactly manage-users + view-realm",
                mapped,
            )


def check_service_account() -> None:
    print("\n== Service account (MS1 adapter) ==")
    token = get_token(
        REALM,
        {
            "grant_type": "client_credentials",
            "client_id": "user-auth-service-admin",
            "client_secret": os.environ["MS1_KC_ADMIN_CLIENT_SECRET"],
        },
    )
    check(token is not None, "client_credentials token obtained with the .env secret")
    if token is None:
        return
    token_claims = claims(token)
    check(
        "kc-admin-api" in str(token_claims.get("scope", "")).split(),
        "token carries scope kc-admin-api",
    )
    for path, expected, label in (
        (f"{REALM}/roles/DOCTOR", 200, "may read a realm role (view-realm)"),
        (f"{REALM}/users?max=1", 200, "may search users (manage-users)"),
        (f"{REALM}/clients", 403, "may NOT read clients (least privilege)"),
        ("master", 403, "may NOT read the master realm"),
    ):
        status, _ = call("GET", f"{BASE_URL}/admin/realms/{path}", token=token)
        check(status == expected, f"service account {label}", status)


def check_users_and_tokens(token: str) -> None:
    print("\n== Test users and their tokens ==")
    accounts = json.loads(Path(os.environ["DEV_ACCOUNTS_FILE"]).read_text(encoding="utf-8"))[
        "accounts"
    ]
    password = os.environ["KEYCLOAK_DEV_USER_PASSWORD"]
    for account in accounts:
        email, user_id, role = account["email"], account["id"], account["role"]
        user = admin_get(token, f"{REALM}/users/{user_id}")
        check(
            user.get("email") == email and user.get("enabled") is True,
            f"{email}: exists with the fixed id, enabled",
        )
        check(user.get("emailVerified") is True, f"{email}: email verified")
        direct = {
            r["name"] for r in admin_get(token, f"{REALM}/users/{user_id}/role-mappings/realm")
        }
        check(direct == {role}, f"{email}: exactly one realm role mapping ({role})", direct)
        effective = {
            r["name"]
            for r in admin_get(token, f"{REALM}/users/{user_id}/role-mappings/realm/composite")
        }
        check(
            effective & ALL_ROLES == {role},
            f"{email}: only {role} among CliniLink roles",
            effective & ALL_ROLES,
        )

        access = get_token(
            REALM,
            {
                "grant_type": "password",
                "client_id": "clinilink-dev-tools",
                "username": email,
                "password": password,
                "scope": "openid",
            },
        )
        check(access is not None, f"{email}: token via clinilink-dev-tools")
        if access is None:
            continue
        token_claims = claims(access)
        roles = set(token_claims.get("realm_access", {}).get("roles", []))
        check(
            token_claims.get("iss") == EXPECTED_ISSUER,
            f"{email}: iss = {EXPECTED_ISSUER}",
            token_claims.get("iss"),
        )
        check(
            "clinilink-api" in audiences(token_claims),
            f"{email}: aud contains clinilink-api",
            token_claims.get("aud"),
        )
        check(
            token_claims.get("sub") == user_id,
            f"{email}: sub = fixed user id",
            token_claims.get("sub"),
        )
        check(token_claims.get("email_verified") is True, f"{email}: email_verified claim")
        check(roles == {role}, f"{email}: realm_access.roles = [{role}]", roles)


def main() -> int:
    admin = get_token(
        "master",
        {
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": os.environ["KEYCLOAK_ADMIN_USER"],
            "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
        },
    )
    if admin is None:
        print(
            "FAIL  cannot obtain a master-realm admin token "
            "(is Keycloak up? are the .env credentials right?)"
        )
        return 1
    try:
        check_realm(admin)
        check_clients(admin)
        check_service_account()
        check_users_and_tokens(admin)
    except RuntimeError as error:
        print(f"FAIL  {error}")
        return 1
    failed = results.count(False)
    if failed == 0:
        summary = f"ALL {len(results)} CHECKS PASSED"
    else:
        summary = f"{failed} of {len(results)} CHECKS FAILED"

    print(f"\n{summary}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
