"""Runtime configuration, read from environment variables / backend/.env."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

ENV = os.getenv("APP_ENV", "development")

# SQLite for local development; set a PostgreSQL URL in production, e.g.
# postgresql+psycopg://oura:secret@db:5432/oura
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'oura.db').as_posix()}")

# Signs session cookies. Must be a long random string in production.
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-insecure-secret-change-me")
# Fernet key that encrypts Oura tokens at rest. Generate with:
#   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
SESSION_MAX_AGE = 60 * 60 * 24 * 30

# OAuth2 application credentials (https://cloud.ouraring.com/oauth/applications).
OURA_CLIENT_ID = os.getenv("OURA_CLIENT_ID", "").strip()
OURA_CLIENT_SECRET = os.getenv("OURA_CLIENT_SECRET", "").strip()
OURA_REDIRECT_URI = os.getenv("OURA_REDIRECT_URI", "http://localhost:8000/api/auth/callback")
# Space-separated scopes. Empty (the default) requests every scope enabled on the Oura application,
# which avoids mismatches between scope names in Oura's docs (e.g. "spo2" vs "spo2Daily").
OURA_SCOPES = os.getenv("OURA_SCOPES", "").strip()

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

# How far back a user's first sync downloads.
DEFAULT_SYNC_DAYS = int(os.getenv("DEFAULT_SYNC_DAYS", "365"))
# Background sync: every connected user is refreshed once their last sync is this old (0 disables it).
AUTO_SYNC_MINUTES = int(os.getenv("AUTO_SYNC_MINUTES", "60"))
