"""Research paper library: seeding from data/papers.json, search, and lookup for suggestions."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from .models import ResearchPaper

SEED_FILE = Path(__file__).parent / "data" / "papers.json"


def to_dict(p: ResearchPaper) -> dict[str, Any]:
    return {
        "slug": p.slug, "title": p.title, "authors": p.authors, "year": p.year, "journal": p.journal,
        "citation": p.citation, "doi": p.doi, "url": p.url or (f"https://doi.org/{p.doi}" if p.doi else None),
        "study_type": p.study_type, "sample_size": p.sample_size, "evidence_level": p.evidence_level,
        "topics": p.topics, "finding": p.finding, "source_type": p.source_type, "curated": p.curated,
        "pmid": p.pmid,
    }


def seed(db: Session) -> int:
    """Insert or update every paper in the seed file. Safe to run repeatedly."""
    papers = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    existing = {p.slug: p for p in db.scalars(select(ResearchPaper))}
    for data in papers:
        paper = existing.get(data["slug"]) or ResearchPaper(slug=data["slug"], curated=True)
        for key, value in data.items():
            setattr(paper, key, value)
        db.add(paper)
    db.commit()
    return len(papers)


def search(db: Session, q: str | None = None, topic: str | None = None, study_type: str | None = None,
           source_type: str | None = None, limit: int | None = None, offset: int = 0) -> list[dict[str, Any]]:
    # Curated (hand-verified) sources first, then strongest evidence, then newest.
    level_rank = case((ResearchPaper.evidence_level == "high", 0), (ResearchPaper.evidence_level == "moderate", 1),
                      else_=2)
    stmt = select(ResearchPaper).order_by(ResearchPaper.curated.desc(), level_rank, ResearchPaper.year.desc(),
                                          ResearchPaper.slug)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(ResearchPaper.title.ilike(like), ResearchPaper.authors.ilike(like),
                              ResearchPaper.finding.ilike(like), ResearchPaper.journal.ilike(like),
                              ResearchPaper.abstract.ilike(like)))
    if study_type:
        stmt = stmt.where(ResearchPaper.study_type == study_type)
    if source_type:
        stmt = stmt.where(ResearchPaper.source_type == source_type)
    papers = [to_dict(p) for p in db.scalars(stmt)]
    # JSON-array filtering differs between SQLite and PostgreSQL, so filter topics in Python.
    if topic:
        papers = [p for p in papers if topic in p["topics"]]
    return papers[offset:offset + limit] if limit else papers[offset:]


def by_slugs(db: Session, slugs: set[str]) -> dict[str, dict[str, Any]]:
    if not slugs:
        return {}
    return {p.slug: to_dict(p) for p in db.scalars(select(ResearchPaper).where(ResearchPaper.slug.in_(slugs)))}
