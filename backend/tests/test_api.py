import json
import os
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["AUTO_SYNC_MINUTES"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app import demo as demo_data  # noqa: E402
from app.main import app  # noqa: E402
from app.research import SEED_FILE  # noqa: E402

# Demo accounts get a random seed in the app; tests need the same data every run.
demo_data.rng_seed = lambda: 7


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def demo(client):
    c = TestClient(app)
    assert c.post("/api/auth/demo").status_code == 200
    return c


def test_seed_papers_are_complete():
    papers = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    slugs = [p["slug"] for p in papers]
    assert len(slugs) == len(set(slugs))
    for p in papers:
        assert p["finding"] and p["topics"], p["slug"]
        if p["source_type"] == "peer_reviewed":
            assert p["doi"] and p["evidence_level"] in {"high", "moderate", "low"}, p["slug"]
        else:
            assert p["source_type"] == "expert_protocol" and p["url"] and p["evidence_level"] == "expert", p["slug"]


def test_research_library_is_public(client):
    papers = client.get("/api/research").json()
    assert len(papers) >= 30
    assert all(p["url"].startswith("https://doi.org/") for p in papers if p["source_type"] == "peer_reviewed")
    assert any(p["source_type"] == "expert_protocol" for p in papers)
    assert [p["slug"] for p in client.get("/api/research", params={"topic": "caffeine"}).json()]


def test_data_requires_sign_in(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/dashboard").status_code == 401


def test_demo_dashboard(demo):
    me = demo.get("/api/me").json()
    assert me["is_demo"] and me["days"] >= 150
    dash = demo.get("/api/dashboard", params={"days": 30}).json()
    assert len(dash["timeseries"]) == 30
    assert dash["kpis"] and dash["correlations"]["insights"]


def test_models_beat_baseline(demo):
    fc = demo.get("/api/models").json()["forecast"]
    assert fc["available"]
    assert fc["mae"] < fc["baseline_mae"]
    assert 0 <= fc["prediction"] <= 100


def test_suggestions_cite_papers(demo):
    tips = demo.get("/api/suggestions").json()
    assert tips
    for t in tips:
        assert t["references"], t["title"]
        assert all(r["doi"] or r["source_type"] == "expert_protocol" for r in t["references"])


def test_users_are_isolated(demo):
    other = TestClient(app)
    assert other.get("/api/dashboard").status_code == 401
    other.post("/api/auth/demo")
    assert other.get("/api/me").json()["id"] != demo.get("/api/me").json()["id"]


def test_delete_account(client):
    c = TestClient(app)
    c.post("/api/auth/demo")
    assert c.delete("/api/me").status_code == 200
    assert c.get("/api/me").status_code == 401


def test_pkce_pair_matches_rfc7636():
    import base64
    import hashlib

    from app.auth import new_pkce_pair

    verifier, challenge = new_pkce_pair()
    assert 43 <= len(verifier) <= 128
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert challenge == expected


def test_oauth_login_redirect(client, monkeypatch):
    from urllib.parse import parse_qs, urlparse

    from app import config

    monkeypatch.setattr(config, "OURA_CLIENT_ID", "test-client")
    monkeypatch.setattr(config, "OURA_CLIENT_SECRET", "test-secret")
    resp = client.get("/api/auth/login", follow_redirects=False)
    assert resp.status_code in (302, 307)
    url = urlparse(resp.headers["location"])
    q = parse_qs(url.query)
    assert url.netloc == "cloud.ouraring.com" and url.path == "/oauth/authorize"
    assert q["response_type"] == ["code"] and q["client_id"] == ["test-client"]
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"][0]
    assert q["redirect_uri"] == [config.OURA_REDIRECT_URI]
    assert "scope" not in q  # empty scope requests every scope enabled on the Oura app
    assert "oura_pkce" in resp.headers.get("set-cookie", "")


def test_oauth_callback_rejects_missing_pkce(client):
    resp = TestClient(app).get("/api/auth/callback", params={"code": "x", "state": "y"}, follow_redirects=False)
    assert "auth_error=" in resp.headers["location"]


def test_new_collections_appear_in_dashboard(demo):
    kpis = {k["key"] for k in demo.get("/api/dashboard").json()["kpis"]}
    assert {"resilience_level", "vascular_age", "vo2_max"} <= kpis


def test_personal_report(demo):
    rep = demo.get("/api/report").json()
    assert rep["headline"] and rep["scorecard"]
    assert rep["findings"], "expected statistically tested findings on demo data"
    for f in rep["findings"]:
        assert f["confidence"] in {"high", "medium", "low"}
    ranks = [p["rank"] for p in rep["plan"]]
    assert ranks == sorted(ranks)
    for p in rep["plan"]:
        assert p["steps"] and p["target"] and p["references"]


def test_pubmed_parser():
    from app.pubmed import parse_articles

    xml = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>
      <Journal><JournalIssue><Volume>9</Volume><Issue>2</Issue><PubDate><Year>2020</Year></PubDate></JournalIssue>
      <Title>Sleep Journal</Title></Journal><ArticleTitle>Sleep and things.</ArticleTitle>
      <Pagination><MedlinePgn>1-10</MedlinePgn></Pagination>
      <Abstract><AbstractText Label="RESULTS">It helped.</AbstractText></Abstract>
      <AuthorList><Author><LastName>Doe</LastName><Initials>J</Initials></Author></AuthorList>
      <PublicationTypeList><PublicationType>Meta-Analysis</PublicationType></PublicationTypeList>
      </Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/x</ArticleId></ArticleIdList>
      </PubmedData></PubmedArticle></PubmedArticleSet>"""
    [p] = parse_articles(xml)
    assert p["pmid"] == "123" and p["title"] == "Sleep and things" and p["year"] == 2020
    assert p["doi"] == "10.1/x" and p["evidence_level"] == "high" and p["citation"] == "9(2), 1-10"
    assert p["abstract"] == "RESULTS: It helped."


def test_research_pagination(client):
    page = client.get("/api/research", params={"limit": 5}).json()
    assert len(page) == 5 and page[0]["curated"]


def test_unchanged_documents_do_not_invalidate_models(client):
    from app import records
    from app.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        user = User(is_demo=True)
        db.add(user)
        db.commit()
        doc = {"id": "x1", "day": "2026-01-01", "score": 80}
        records.upsert(db, user, "daily_sleep", [doc])
        db.commit()
        version = user.data_version
        records.upsert(db, user, "daily_sleep", [dict(doc)])
        assert user.data_version == version
        records.upsert(db, user, "daily_sleep", [{**doc, "score": 82}])
        assert user.data_version == version + 1


def test_background_sync_skips_demo_and_fresh_users(client):
    from datetime import timedelta

    from app.sync import sync_stale_users

    # The test database only holds demo users, so nothing is synced or contacted.
    assert sync_stale_users(timedelta(minutes=60)) == 0


def test_report_findings_cite_research_and_plan_has_quoted_studies(demo):
    rep = demo.get("/api/report").json()
    assert any(f["references"] for f in rep["findings"])
    for item in rep["plan"]:
        for paper in item["top_papers"]:
            assert paper["title"] and paper["quality"] >= 0
    assert all(not (f["confidence"] == "low" and abs(f["effect_size"] or 0) < 0.2) for f in rep["findings"])


def test_today_gives_at_most_three_personal_actions(demo):
    t = demo.get("/api/today").json()
    assert t["status"]["advice"] and 1 <= len(t["actions"]) <= 3
    for a in t["actions"]:
        assert a["title"] and a["why"] and a["source"]["url"]
    assert len(t["week"]) in (0, 7)
