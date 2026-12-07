"""Small, dependency-free authentication helpers for the ERPilot UI."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from backend.config import settings


PBKDF2_ITERATIONS = 600_000
PASSWORD_SCHEME = "pbkdf2_sha256"


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Create a versioned PBKDF2-SHA256 password hash for .env storage."""

    password_salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        password_salt,
        PBKDF2_ITERATIONS,
    )
    return "$".join(
        (
            PASSWORD_SCHEME,
            str(PBKDF2_ITERATIONS),
            _b64encode(password_salt),
            _b64encode(digest),
        )
    )


def verify_password(password: str, encoded_hash: str | None) -> bool:
    """Constant-time verification. Invalid configuration simply fails closed."""

    try:
        scheme, iterations_text, salt_text, digest_text = (
            encoded_hash or ""
        ).split("$", 3)
        if scheme != PASSWORD_SCHEME:
            return False
        iterations = int(iterations_text)
        if iterations < 100_000 or iterations > 2_000_000:
            return False
        expected = _b64decode(digest_text)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            _b64decode(salt_text),
            iterations,
        )
        return hmac.compare_digest(actual, expected)
    except (TypeError, ValueError, binascii.Error):
        return False


def authentication_is_configured() -> bool:
    return bool(
        settings.erpilot_auth_password_hash
        and settings.erpilot_session_secret
        and len(settings.erpilot_session_secret) >= 32
    )


def create_session_token(username: str) -> str:
    if not authentication_is_configured():
        raise RuntimeError("ERPilot login is not configured.")
    now = int(time.time())
    payload = {
        "sub": username.strip().lower(),
        "iat": now,
        "exp": now + max(settings.erpilot_session_hours, 1) * 3600,
        "nonce": secrets.token_urlsafe(12),
    }
    encoded_payload = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
    )
    signature = hmac.new(
        settings.erpilot_session_secret.encode("utf-8"),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{encoded_payload}.{_b64encode(signature)}"


def read_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or not authentication_is_configured():
        return None
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        expected_signature = hmac.new(
            settings.erpilot_session_secret.encode("utf-8"),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(
            expected_signature,
            _b64decode(encoded_signature),
        ):
            return None
        payload = json.loads(_b64decode(encoded_payload).decode("utf-8"))
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        if payload.get("sub") != settings.erpilot_auth_username.strip().lower():
            return None
        return payload
    except (
        AttributeError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        binascii.Error,
        json.JSONDecodeError,
    ):
        return None


def request_user(request: Request) -> dict[str, Any] | None:
    return read_session_token(
        request.cookies.get(settings.erpilot_auth_cookie_name)
    )


def _has_valid_api_key(request: Request) -> bool:
    configured_key = (settings.erpilot_api_key or "").strip()
    supplied_key = (request.headers.get("X-ERPilot-Key") or "").strip()
    return bool(
        configured_key
        and supplied_key
        and secrets.compare_digest(configured_key, supplied_key)
    )


class SessionAuthMiddleware(BaseHTTPMiddleware):
    """Protect API routes while preserving API-key integrations and login UI."""

    _PUBLIC_EXACT_PATHS = {
        "/",
        "/health",
        "/api/status",
        "/auth/login",
        "/auth/logout",
        "/auth/session",
        "/favicon.svg",
        "/icons.svg",
    }
    _PUBLIC_PREFIXES = ("/assets/",)

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        if (
            request.method == "OPTIONS"
            or path in self._PUBLIC_EXACT_PATHS
            or any(path.startswith(prefix) for prefix in self._PUBLIC_PREFIXES)
            or request_user(request)
            or _has_valid_api_key(request)
        ):
            response = await call_next(request)
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "same-origin")
            return response

        return JSONResponse(
            status_code=401,
            content={"detail": "Bu işlem için ERPilot oturumu gerekli."},
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
            },
        )
