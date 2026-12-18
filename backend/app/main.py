"""FastAPI application: multi-user Oura sync, analytics, ML, suggestions and research library."""

import asyncio
import logging
import threading
from collections import OrderedDict
from contextlib import asynccontextmanager, suppress
from datetime import timedelta, timezone
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import analysis, auth, config, demo, evidence_engine, ml, report, research, suggestions, today
from .database import SessionLocal, get_db
from .dataset import METRICS, build_daily_frame
from .models import SyncRun, User
from .oura_client import OuraAuthError
from .security import (PKCE_COOKIE, SESSION_COOKIE, check_state, make_session, make_state, open_pkce,
                       read_session, seal_pkce)
from .sync import sync_stale_users, sync_user

log = logging.getLogger(__name__)


def run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(config.BASE_DIR / "alembic.ini")), "head")


async def auto_sync_loop(minutes: int) -> None:
    """Keep every connected user's data fresh without them pressing Sync."""
    while True:
        try:
            n = await asyncio.to_thread(sync_stale_users, timedelta(minutes=minutes))
            if n:
                log.info("Background sync refreshed %d user(s)", n)
        except Exception:
            log.exception("Background sync failed")
        # Check often so a user is never more than a few minutes past their interval.
        await asyncio.sleep(min(minutes, 10) * 60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    run_migrations()
    with SessionLocal() as db:
        research.seed(db)
    task = asyncio.create_task(auto_sync_loop(config.AUTO_SYNC_MINUTES)) if config.AUTO_SYNC_MINUTES > 0 else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Oura Assistant API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB = Annotated[Session, Depends(get_db)]


# ------------------------------------------------------------------ sessions

def current_user(request: Request, db: DB) -> User:
    user_id = read_session(request.cookies.get(SESSION_COOKIE))
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(401, "Not signed in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def _set_session(response: Response, user: User) -> None:
    response.set_cookie(SESSION_COOKIE, make_session(user.id), max_age=config.SESSION_MAX_AGE,
                        httponly=True, samesite="lax", secure=config.COOKIE_SECURE)


# ------------------------------------------------------------------ analytics cache

# Per-user model results, recomputed only when that user's data changes.
_cache: "OrderedDict[int, dict[str, Any]]" = OrderedDict()
CACHE_USERS = 64


_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _state(db: Session, user: User) -> dict[str, Any]:
    # The dashboard fires several requests at once; train each user's models only once.
    with _locks_guard:
        lock = _locks.setdefault(user.id, threading.Lock())
    with lock:
        entry = _cache.get(user.id)
        if not entry or entry["version"] != user.data_version:
            df = build_daily_frame(db, user.id)
            entry = {"version": user.data_version, "df": df, "ml": ml.run_all(df) if len(df) else {}}
            _cache[user.id] = entry
        _cache.move_to_end(user.id)
        while len(_cache) > CACHE_USERS:
            evicted, _ = _cache.popitem(last=False)
            _locks.pop(evicted, None)
    return entry


def _require_data(db: Session, user: User) -> dict[str, Any]:
    state = _state(db, user)
    if state["df"].empty:
        raise HTTPException(404, "No data yet. Sync your Oura account to get started.")
    return state


# ------------------------------------------------------------------ auth

@app.get("/api/auth/config")
def auth_config() -> dict[str, bool]:
    return {"oauth": auth.oauth_configured()}


@app.get("/api/auth/login")
def oauth_login() -> RedirectResponse:
    if not auth.oauth_configured():
        raise HTTPException(400, "Oura OAuth is not configured on this server.")
    verifier, challenge = auth.new_pkce_pair()
    response = RedirectResponse(auth.authorize_url(make_state(), challenge))
    response.set_cookie(PKCE_COOKIE, seal_pkce(verifier), max_age=1800, httponly=True, samesite="lax",
                        secure=config.COOKIE_SECURE, path="/api/auth")
    return response


@app.get("/api/auth/callback")
def oauth_callback(request: Request, db: DB, code: str | None = None, state: str | None = None,
                   error: str | None = None):
    verifier = open_pkce(request.cookies.get(PKCE_COOKIE))
    if error or not code or not check_state(state) or not verifier:
        reason = error or ("expired" if not verifier else "invalid_state")
        return RedirectResponse(f"{config.FRONTEND_URL}/?auth_error={reason}")
    try:
        user = auth.login_with_code(db, code, verifier)
    except OuraAuthError:
        return RedirectResponse(f"{config.FRONTEND_URL}/?auth_error=token_exchange_failed")
    response = RedirectResponse(f"{config.FRONTEND_URL}/?connected=1")
    response.delete_cookie(PKCE_COOKIE, path="/api/auth")
    _set_session(response, user)
    return response


@app.post("/api/auth/demo")
def demo_login(db: DB, response: Response) -> dict[str, Any]:
    user = demo.create_demo_user(db)
    _set_session(response, user)
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.delete("/api/me")
def delete_account(user: CurrentUser, db: DB, response: Response) -> dict[str, bool]:
    """Permanently delete the user and all their Oura data."""
    _cache.pop(user.id, None)
    db.delete(user)
    db.commit()
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


# ------------------------------------------------------------------ data

@app.get("/api/me")
def me(user: CurrentUser, db: DB) -> dict[str, Any]:
    df = _state(db, user)["df"]
    conn = user.connection
    last_run = db.scalar(select(SyncRun).where(SyncRun.user_id == user.id).order_by(SyncRun.id.desc()))
    return {
        "id": user.id,
        "email": user.email,
        "is_demo": user.is_demo,
        "connected": conn is not None,
        "last_sync": (conn.last_sync_at.replace(tzinfo=timezone.utc).isoformat() if conn and conn.last_sync_at else None),
        "last_sync_status": last_run.status if last_run else None,
        "last_sync_error": conn.last_sync_error if conn else None,
        "days": int(len(df)),
        "first_day": df.index.min().date().isoformat() if len(df) else None,
        "last_day": df.index.max().date().isoformat() if len(df) else None,
        "age": user.profile.age if user.profile else None,
        "metrics": {k: {"label": v[0], "unit": v[1]} for k, v in METRICS.items()},
    }


@app.post("/api/sync")
def run_sync(user: CurrentUser, db: DB, days: int | None = Query(None, ge=1, le=3650)) -> dict[str, Any]:
    if user.is_demo:
        raise HTTPException(400, "Demo accounts use sample data. Sign in with Oura to sync real data.")
    try:
        run = sync_user(db, user, days)
    except OuraAuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    return {"status": run.status, "counts": run.counts, "error": run.error}


@app.get("/api/dashboard")
def dashboard(user: CurrentUser, db: DB, days: int = Query(90, ge=7, le=3650)) -> dict[str, Any]:
    df = _require_data(db, user)["df"]
    win = analysis.window(df, days)
    return {
        "kpis": analysis.overview(df),
        "timeseries": analysis.timeseries(win),
        "sleep": analysis.sleep_stats(win),
        "weekday": analysis.weekday_pattern(win),
        "correlations": analysis.correlations(win),
    }


@app.get("/api/models")
def models(user: CurrentUser, db: DB) -> dict[str, Any]:
    return _require_data(db, user)["ml"]


@app.get("/api/suggestions")
def get_suggestions(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    state = _require_data(db, user)
    df = state["df"]
    age = user.profile.age if user.profile else None
    tips = suggestions.generate(df, state["ml"], analysis.sleep_stats(analysis.window(df, 30)), age)
    papers = research.by_slugs(db, {slug for t in tips for slug in t["references"]})
    for t in tips:
        t["references"] = [papers[s] for s in t["references"] if s in papers]
    return tips


# Research question behind each plan lever, used by the relevance model to find the best papers.
LEVER_QUERIES = {
    "bedtime": "earlier bedtime sleep timing delayed sleep phase circadian light sleep quality",
    "duration": "sleep duration short sleep sleep extension health outcomes mortality",
    "regularity": "sleep regularity irregular sleep schedule social jetlag health",
    "steps": "daily steps walking step count mortality health",
    "recovery": "heart rate variability guided training recovery overtraining",
}


@app.get("/api/report")
def personal_report(user: CurrentUser, db: DB) -> dict[str, Any]:
    state = _require_data(db, user)
    rep = report.build_report(state["df"], state["ml"], user.profile.age if user.profile else None)
    slugs = {s for item in rep["plan"] + rep["findings"] for s in item.get("references", [])}
    papers = research.by_slugs(db, slugs)
    for item in rep["plan"] + rep["findings"]:
        item["references"] = [papers[s] for s in item.get("references", []) if s in papers]
    # What the wider literature says about each plan item (evidence engine + relevance model).
    by_lever = evidence_engine.evidence_for_levers(db)
    for item in rep["plan"]:
        item["literature"] = [s for s in by_lever.get(item["id"], []) if s["grade"] != "Insufficient"]
        # Prefer papers whose extracted findings back this lever; fall back to the relevance model,
        # still excluding patient and child populations.
        item["top_papers"] = evidence_engine.strongest_studies(db, item["id"]) or [
            {k: p[k] for k in ("title", "authors", "year", "journal", "url", "design", "quality", "rcr",
                               "citation_count", "pmid")}
            for p in research.search(db, q=LEVER_QUERIES.get(item["id"], item["title"]), source_type="peer_reviewed",
                                     limit=20)
            if not evidence_engine.SPECIAL_POPULATION.search(p["title"].lower())
        ][:4]
    return rep


@app.get("/api/today")
def get_today(user: CurrentUser, db: DB) -> dict[str, Any]:
    result = today.build_today(_require_data(db, user)["df"])
    papers = research.by_slugs(db, {a["source"] for a in result["actions"]})
    for a in result["actions"]:
        p = papers.get(a.pop("source"))
        a["source"] = {"label": f"{p['authors'].split(',')[0].split(' ')[0]} {p['year']}", "title": p["title"],
                       "url": p["url"]} if p else None
    return result


@app.get("/api/evidence")
def evidence_overview(db: DB) -> dict[str, Any]:
    return {"engine": evidence_engine.latest_run(db), "concepts": evidence_engine.all_summaries(db)}


# ------------------------------------------------------------------ research library (public)

@app.get("/api/research")
def research_papers(db: DB, q: str | None = None, topic: str | None = None, study_type: str | None = None,
                    source_type: str | None = None, limit: int = Query(50, ge=1, le=500),
                    offset: int = Query(0, ge=0)) -> list[dict[str, Any]]:
    return research.search(db, q, topic, study_type, source_type, limit, offset)


@app.get("/api/research/facets")
def research_facets(db: DB) -> dict[str, Any]:
    papers = research.search(db)
    topics: dict[str, int] = {}
    for p in papers:
        for t in p["topics"]:
            topics[t] = topics.get(t, 0) + 1
    return {
        "total": len(papers),
        "peer_reviewed": sum(p["source_type"] == "peer_reviewed" for p in papers),
        "expert_protocols": sum(p["source_type"] == "expert_protocol" for p in papers),
        "curated": sum(p["curated"] for p in papers),
        "topics": sorted(topics.items(), key=lambda kv: -kv[1]),
        "study_types": sorted({p["study_type"] for p in papers}),
    }


@app.get("/api/health")
def health(db: DB) -> dict[str, Any]:
    db.scalar(select(func.count(User.id)))  # proves the database is reachable
    return {"ok": True}


# Serve the built dashboard (frontend/dist) when present, so one server runs everything.
if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        file = config.FRONTEND_DIST / path
        return FileResponse(file if path and file.is_file() else config.FRONTEND_DIST / "index.html")
