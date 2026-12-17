# CLAUDE.md

This file guides Claude Code when working in this repository.

## Project

`oura-assistant`: a multi-user analytics platform for Oura Ring owners. It offers sign in with Oura (OAuth2), per-user data sync, a dashboard, per-user ML models, research-backed suggestions and a research-paper library. See README.md for the full architecture.

## Commands

- Backend deps: `cd backend && uv sync`
- Run app (serves API and built dashboard): `cd backend && uv run uvicorn app.main:app --port 8000`
- Frontend dev server (proxies /api to :8000): `cd frontend && npm run dev`
- Frontend build (type-checks too): `cd frontend && npm run build`
- Tests: `cd backend && uv run pytest`
- New migration after changing `app/models.py`: `cd backend && uv run alembic revision --autogenerate -m "..."` (migrations run automatically on startup)

## Conventions

- All user data is scoped by `user_id`; every data route depends on `current_user`. Never add a route that reads records without it.
- Raw Oura documents live in `oura_records.data` (JSON). Derived columns are computed in `dataset.py`. Add new metrics there and to `METRICS`.
- Suggestions cite papers by slug. Every slug must exist in `app/data/papers.json`, and every paper there needs a DOI verified against Crossref (`https://api.crossref.org/works/<doi>`). Never invent citations.
- Oura dates a night by the morning it ends: row D's sleep is the night before D, and activity is during D.
- Oura API reference: https://cloud.ouraring.com/v2/docs (OpenAPI spec at /v2/static/json/openapi-<version>.json) and https://cloud.ouraring.com/docs/authentication. Personal access tokens were retired in Dec 2025, so OAuth (with PKCE) is the only sign-in. Every request must send a `User-Agent`. Refresh tokens are single-use.
- Windows dev machine: use `uv` for Python (system `python` is a Store alias).

## Repository

- Remote: https://github.com/saeid00065/oura-assistant
- Default branch: `main`
