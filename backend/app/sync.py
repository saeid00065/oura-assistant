"""Pull a user's data from the Oura API into the database."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from . import auth, records
from .config import DEFAULT_SYNC_DAYS
from .models import SyncRun, User
from .oura_client import COLLECTIONS, OuraAuthError, OuraClient

# Re-fetch a few recent days on every sync: Oura revises scores after the fact.
OVERLAP_DAYS = 3


def sync_user(db: Session, user: User, days: int | None = None) -> SyncRun:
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
