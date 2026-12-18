"""Pull a user's data from the Oura API into the database."""

import logging
import threading
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth, records
from .config import DEFAULT_SYNC_DAYS
from .database import SessionLocal
from .models import OuraConnection, SyncRun, User
from .oura_client import COLLECTIONS, OuraAuthError, OuraClient

log = logging.getLogger(__name__)

# Re-fetch a few recent days on every sync: Oura revises scores after the fact.
OVERLAP_DAYS = 3


# One sync at a time per user, so a button press and the background job never overlap.
_user_locks: dict[int, threading.Lock] = {}
_user_locks_guard = threading.Lock()


def sync_user(db: Session, user: User, days: int | None = None) -> SyncRun:
    with _user_locks_guard:
        lock = _user_locks.setdefault(user.id, threading.Lock())
    with lock:
        return _sync(db, user, days)


def _sync(db: Session, user: User, days: int | None) -> SyncRun:
    token = auth.access_token(db, user)
    if not token:
        raise OuraAuthError("Your Oura connection has expired. Please sign in with Oura again.")

    conn = user.connection
    today = date.today()
    if days is not None:
        start = today - timedelta(days=days)
    elif conn.last_synced_day:
        start = date.fromisoformat(conn.last_synced_day) - timedelta(days=OVERLAP_DAYS)
    else:
        start = today - timedelta(days=DEFAULT_SYNC_DAYS)
    end = today + timedelta(days=1)  # end_date is exclusive for some collections

    run = SyncRun(user_id=user.id)
    db.add(run)
    db.commit()

    counts: dict[str, int] = {}
    errors: dict[str, str] = {}
    try:
        with OuraClient(token) as client:
            for collection in COLLECTIONS:
                try:
                    counts[collection] = records.upsert(db, user, collection, client.fetch(collection, start, end))
                except OuraAuthError as exc:
                    # A missing scope only affects that collection; keep going with the rest.
                    errors[collection] = str(exc)
        if len(errors) == len(COLLECTIONS):
            raise OuraAuthError(next(iter(errors.values())))
    except Exception as exc:
        db.rollback()
        run.status, run.error, run.finished_at = "failed", str(exc)[:2000], datetime.now(timezone.utc)
        conn.last_sync_error = str(exc)[:2000]
        db.commit()
        raise

    now = datetime.now(timezone.utc)
    run.status = "partial" if errors else "ok"
    run.counts, run.error, run.finished_at = counts, ("; ".join(errors.values()) or None), now
    conn.last_sync_at, conn.last_synced_day, conn.last_sync_error = now, today.isoformat(), run.error
    db.commit()
    return run


def sync_stale_users(max_age: timedelta) -> int:
    """Sync every connected user whose last sync is older than max_age. Returns how many were synced."""
    cutoff = datetime.now(timezone.utc) - max_age
    with SessionLocal() as db:
        user_ids = [uid for uid, last in db.execute(
            select(OuraConnection.user_id, OuraConnection.last_sync_at)
            .join(User, User.id == OuraConnection.user_id).where(User.is_demo.is_(False)))
            if last is None or last.replace(tzinfo=timezone.utc) < cutoff]
    synced = 0
    for uid in user_ids:
        with SessionLocal() as db:
            user = db.get(User, uid)
            try:
                sync_user(db, user)
                synced += 1
            except Exception as exc:  # one user's expired token must not stop the others
                log.warning("Background sync failed for user %s: %s", uid, exc)
    return synced
