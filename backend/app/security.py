"""Session cookies and encryption of Oura tokens at rest."""

import base64
import hashlib

from cryptography.fernet import Fernet
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from . import config

SESSION_COOKIE = "oura_session"

_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="session")
_state_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="oauth-state")

if config.TOKEN_ENCRYPTION_KEY:
    _fernet = Fernet(config.TOKEN_ENCRYPTION_KEY)
else:
    if config.ENV == "production":
        raise RuntimeError("TOKEN_ENCRYPTION_KEY must be set in production")
    # Development fallback: derive a key from SECRET_KEY.
    _fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.SECRET_KEY.encode()).digest()))

if config.ENV == "production" and config.SECRET_KEY.startswith("dev-only"):
    raise RuntimeError("SECRET_KEY must be set in production")


def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet.decrypt(value.encode()).decode()


def make_session(user_id: int) -> str:
    return _serializer.dumps({"uid": user_id})


def read_session(token: str | None) -> int | None:
    if not token:
        return None
    try:
        return int(_serializer.loads(token, max_age=config.SESSION_MAX_AGE)["uid"])
    except (BadSignature, SignatureExpired, KeyError, ValueError):
        return None


PKCE_COOKIE = "oura_pkce"
_pkce_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="pkce")


def seal_pkce(verifier: str) -> str:
    return _pkce_serializer.dumps(verifier)


def open_pkce(sealed: str | None) -> str | None:
    if not sealed:
        return None
    try:
        return _pkce_serializer.loads(sealed, max_age=1800)
    except (BadSignature, SignatureExpired):
        return None


def make_state() -> str:
    """Signed OAuth state, so the callback can verify it without server-side storage."""
    return _state_serializer.dumps({"oauth": True})


def check_state(state: str | None) -> bool:
    if not state:
        return False
    try:
        return bool(_state_serializer.loads(state, max_age=1800).get("oauth"))
    except (BadSignature, SignatureExpired):
        return False
