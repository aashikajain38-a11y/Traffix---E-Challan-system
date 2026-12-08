import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import HTTPException, Request, status

from app.config import APP_SECRET_KEY, SESSION_MAX_AGE_SECONDS


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    salt_text = base64.urlsafe_b64encode(salt).decode().rstrip("=")
    hash_text = base64.urlsafe_b64encode(derived).decode().rstrip("=")
    return f"pbkdf2_sha256$310000${salt_text}${hash_text}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_text, hash_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(hash_text + "=" * (-len(hash_text) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def make_ticket(user_id: str) -> tuple[str, str]:
    csrf_token = secrets.token_urlsafe(32)
    payload = {
        "sub": user_id,
        "csrf": csrf_token,
        "exp": int(time.time()) + SESSION_MAX_AGE_SECONDS,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(APP_SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
    return body + "." + signature, csrf_token


def read_ticket(value: str | None) -> dict | None:
    if not value or "." not in value:
        return None
    body, signature = value.rsplit(".", 1)
    expected = hmac.new(APP_SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (ValueError, json.JSONDecodeError):
        return None
    if payload.get("exp", 0) < int(time.time()):
        return None
    return payload


def current_ticket(request: Request) -> dict | None:
    from app.config import SESSION_COOKIE_NAME

    return read_ticket(request.cookies.get(SESSION_COOKIE_NAME))


def require_csrf(request: Request, ticket: dict | None) -> None:
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to continue.")
    supplied = request.headers.get("X-CSRF-Token", "")
    if not hmac.compare_digest(supplied, ticket.get("csrf", "")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your session token is missing or expired. Refresh and try again.")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-origin requests are not allowed.")
