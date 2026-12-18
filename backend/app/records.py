"""Per-user storage of raw Oura documents."""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import OuraRecord, User


def upsert(db: Session, user: User, kind: str, docs: Iterable[dict[str, Any]]) -> int:
    docs = [d for d in docs if d.get("id")]
    if not docs:
        return 0
    existing = {
        r.oura_id: r
        for r in db.scalars(select(OuraRecord).where(
            OuraRecord.user_id == user.id, OuraRecord.kind == kind,
            OuraRecord.oura_id.in_([str(d["id"]) for d in docs])))
    }
    changed = False
    for d in docs:
        rec = existing.get(str(d["id"]))
        if rec:
            if rec.data != d:
                rec.data, rec.day, changed = d, d.get("day"), True
        else:
            db.add(OuraRecord(user_id=user.id, kind=kind, oura_id=str(d["id"]), day=d.get("day"), data=d))
            changed = True
    # Only new or revised documents invalidate the user's cached models.
    if changed:
        user.data_version += 1
    return len(docs)


def load(db: Session, user_id: int, kind: str) -> list[dict[str, Any]]:
    return list(db.scalars(
        select(OuraRecord.data).where(OuraRecord.user_id == user_id, OuraRecord.kind == kind)
        .order_by(OuraRecord.day)))


def clear(db: Session, user: User) -> None:
    db.execute(delete(OuraRecord).where(OuraRecord.user_id == user.id))
    user.data_version += 1
