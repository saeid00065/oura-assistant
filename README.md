# Oura Assistant

An analytics platform for Oura Ring owners. Each user signs in with their Oura account and gets:

- **A professional dashboard** covering sleep, recovery (HRV, resting heart rate, temperature, breathing), activity and stress.
- **Personal machine-learning models** trained only on that user's data:
  - **Readiness forecast**: predicts tomorrow's readiness score. Gradient boosting and ridge regression are compared with time-series cross-validation and checked against a naive baseline.
  - **Sleep drivers**: which daytime behaviours explain your sleep score (permutation importance).
  - **Anomaly detection**: an Isolation Forest compares each night with your rolling 30-day personal baseline, which can give early warning of illness or overreaching.
  - **Day types**: K-means clustering of your days into Peak / Balanced / Below par / Run-down.
- **Research-backed suggestions**: every recommendation combines evidence from your own data with peer-reviewed studies.
- **Research library**: a searchable database of 33 studies on sleep, HRV, training, illness detection and activity. Every DOI has been checked against Crossref.

> Not affiliated with Oura Health Oy. Suggestions are general wellness information, not medical advice.

## Architecture

```
frontend/   React 19 + TypeScript + Vite + Tailwind CSS 4 + Recharts
backend/    FastAPI + SQLAlchemy 2 + Alembic + pandas + scikit-learn
  app/
    main.py          API routes, sessions, per-user model cache
    auth.py          Sign in with Oura (OAuth2), token refresh
    security.py      Signed session cookies, Fernet encryption of tokens at rest
    models.py        users, user_profiles, oura_connections, oura_records, sync_runs, research_papers
    sync.py          Incremental per-user sync from the Oura API v2
    dataset.py       Raw Oura documents -> one analysis row per day
    analysis.py      KPIs, trends, sleep stats, weekday patterns, correlations
    ml.py            Forecast, sleep drivers, anomalies, day types
    suggestions.py   Rules that combine user data, model output and research thresholds
    research.py      Paper library: seeding, search, lookup
    data/papers.json Curated research papers (seeded into the database on startup)
    demo.py          Synthetic data for the "Explore with demo data" mode
  migrations/        Alembic migrations (applied automatically on startup)
```

Raw Oura API documents are stored verbatim (JSON), so new fields from Oura are never lost. Analytics are computed from them on demand and cached per user until that user's data changes.

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 20+.

```bash
cp backend/.env.example backend/.env       # then fill in your Oura app credentials
cd frontend && npm install && npm run build && cd ..
cd backend && uv sync && uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000. The backend serves the built dashboard.

To work on the frontend with hot reload, run `npm run dev` in `frontend/` (http://localhost:5173, which proxies `/api` to port 8000) and set `FRONTEND_URL=http://localhost:5173`.

### Connecting Oura

1. Create an OAuth application at https://cloud.ouraring.com/oauth/applications.
2. Set its redirect URI to `http://localhost:8000/api/auth/callback` (or your production URL).
3. Put the client ID and secret in `backend/.env` as `OURA_CLIENT_ID` and `OURA_CLIENT_SECRET`.

Users click **Sign in with Oura**. After they sign in, the app downloads their history automatically (365 days by default).

Oura retired personal access tokens in December 2025, so an OAuth application is required, even for personal use. Sign-in follows Oura's [authentication guide](https://cloud.ouraring.com/docs/authentication): an authorization-code flow with PKCE, rotating single-use refresh tokens, and a `User-Agent` on every request.

## Deploy with Docker

```bash
cp backend/.env.example .env   # fill in OAuth credentials, SECRET_KEY, TOKEN_ENCRYPTION_KEY, POSTGRES_PASSWORD
docker compose up -d --build
```

This runs the app with PostgreSQL. Put it behind HTTPS and set `COOKIE_SECURE=true` and `APP_ENV=production`.

## Tests

```bash
cd backend && uv run pytest
```

## Adding research papers

Add an entry to `backend/app/data/papers.json` (slug, authors, year, title, journal, citation, DOI, study type, sample size, evidence level, topics, finding). It is upserted into the database on the next start. Reference the slug from a rule in `suggestions.py` to cite it.

## Privacy

- Oura access and refresh tokens are encrypted at rest.
- Models are trained per user. Data is never pooled across users.
- Users can delete their account and all of their data from the Account page.
- Demo accounts are removed automatically after 24 hours.

## Growing the research library

The Research Library holds the curated sources (hand-verified, cited by the plan) plus thousands of papers imported straight from PubMed: meta-analyses, systematic reviews, randomized controlled trials and practice guidelines across 23 health topics.

```bash
cd backend && uv run python -m app.pubmed --per-topic 120      # add --api-key <NCBI key> for faster imports
```

Re-running the import refreshes existing papers. Edit the topic queries in `backend/app/pubmed.py`.

## Evidence engine

The evidence engine reads the research library and turns it into graded evidence for every recommendation:

```bash
cd backend
uv run python -m app.pubmed --per-topic 120     # import papers + NIH iCite impact data + retraction flags
uv run python -m app.evidence_engine            # extract claims, train the stance classifier, grade evidence
```

- **Claim extraction:** only results and conclusion sentences that name a behaviour *and* a health outcome. Aims, hypotheses, background, predictor and "future work" sentences are excluded.
- **Stance model:** transparent rules label the effect (improves, worsens, no effect). A TF-IDF + logistic-regression classifier learns from them, with behaviour words masked so it judges effect wording rather than topic. A claim is kept if the rules and the model agree with ≥70% confidence, or if it is a direct statement ("Caffeine decreased sleep efficiency…") that the model does not veto. **Contrary** claims need both a direct statement and ≥85% model confidence: genuine findings against established guidance are rare, so they need stronger proof.
- **Targeted recall:** thin topics (caffeine, screens, sleep timing, sleep duration, regularity, alcohol, steps) also import observational cohorts. Behaviours mentioned as covariates ("adjusted for alcohol intake"), as populations ("adolescents with an evening chronotype") or as outcomes ("associated with earlier sleep timing") are ignored.
- **Measured precision:** nine hand audits (474 claims read in full). Latest: 69/71 claims on the thin topics (full census) and 38/40 on the main topics, so **96%**. Every audited error is a regression test in `backend/tests/test_evidence_engine.py`.
- **Ranking:** quality = study design (guideline/meta-analysis 3, RCT 2, other 1) × sample size × citation impact (NIH iCite Relative Citation Ratio, log scale) × recency. Retracted papers score 0. Searches rank by TF-IDF relevance × √quality.
- **Grades:** A, B, C, Mixed or Insufficient per recommendation. "Insufficient" means too few extracted findings, not evidence of no effect.
