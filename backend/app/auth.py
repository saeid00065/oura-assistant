"""Sign in with Oura (OAuth2), token storage and refresh."""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import OuraConnection, User, UserProfile
from .oura_client import OuraClient
from .security import decrypt, encrypt

AUTHORIZE_URL = "https://cloud.ouraring.com/oauth/authorize"
TOKEN_URL = "https://api.ouraring.com/oauth/token"


def oauth_configured() -> bool:
    return bool(config.OURA_CLIENT_ID and config.OURA_CLIENT_SECRET)


def authorize_url(state: str) -> str:
    params = {
        "response_type": "code",
        "client_id": config.OURA_CLIENT_ID,
        "redirect_uri": config.OURA_REDIRECT_URI,
        "scope": config.OURA_SCOPES,
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _token_request(data: dict) -> dict:
    resp = httpx.post(
        TOKEN_URL,
        data={**data, "client_id": config.OURA_CLIENT_ID, "client_secret": config.OURA_CLIENT_SECRET},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _save_tokens(user: User, payload: dict) -> None:
    conn = user.connection or OuraConnection(user_id=user.id)
    conn.access_token_enc = encrypt(payload["access_token"])
    if payload.get("refresh_token"):
        conn.refresh_token_enc = encrypt(payload["refresh_token"])
    expires_in = payload.get("expires_in")
    conn.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in) - 60) if expires_in else None
    conn.scopes = payload.get("scope", conn.scopes)
    user.connection = conn


def _upsert_user(db: Session, access_token: str) -> User:
    """Identify the Oura account behind a token and create or update the matching user."""
    with OuraClient(access_token) as client:
        info = client.personal_info()
    user = db.scalar(select(User).where(User.oura_user_id == info["id"]))
    if not user:
        user = User(oura_user_id=info["id"])
        db.add(user)
        db.flush()
    user.email = info.get("email") or user.email
    user.last_login_at = datetime.now(timezone.utc)
    profile = user.profile or UserProfile(user_id=user.id)
    profile.age = info.get("age")
    profile.biological_sex = info.get("biological_sex")
    profile.weight_kg = info.get("weight")
    profile.height_m = info.get("height")
    user.profile = profile
    return user


def login_with_code(db: Session, code: str) -> User:
    payload = _token_request(
        {"grant_type": "authorization_code", "code": code, "redirect_uri": config.OURA_REDIRECT_URI})
    user = _upsert_user(db, payload["access_token"])
    _save_tokens(user, payload)
    db.commit()
    return user


def login_with_personal_token(db: Session) -> User:
    """Development shortcut using OURA_ACCESS_TOKEN from the server's .env."""
    user = _upsert_user(db, config.OURA_ACCESS_TOKEN)
    _save_tokens(user, {"access_token": config.OURA_ACCESS_TOKEN})
    db.commit()
    return user


def access_token(db: Session, user: User) -> str | None:
    conn = user.connection
    if not conn:
        return None
    if conn.expires_at is None or datetime.now(timezone.utc) < conn.expires_at.replace(tzinfo=timezone.utc):
        return decrypt(conn.access_token_enc)
    if not (conn.refresh_token_enc and oauth_configured()):
        return None
    _save_tokens(user, _token_request(
        {"grant_type": "refresh_token", "refresh_token": decrypt(conn.refresh_token_enc)}))
    db.commit()
    return decrypt(user.connection.access_token_enc)
