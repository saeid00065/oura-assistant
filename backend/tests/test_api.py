import json
import os
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.research import SEED_FILE  # noqa: E402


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
        assert p["doi"] and p["finding"] and p["topics"], p["slug"]
        assert p["evidence_level"] in {"high", "moderate", "low"}


def test_research_library_is_public(client):
    papers = client.get("/api/research").json()
    assert len(papers) >= 30
    assert all(p["url"].startswith("https://doi.org/") for p in papers)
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
        assert all(r["doi"] for r in t["references"])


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
