"""Research paper library: seeding from data/papers.json, search, and lookup for suggestions."""

import json
from pathlib import Path
from typing import Any

import math
import re
import threading

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import ResearchPaper

SEED_FILE = Path(__file__).parent / "data" / "papers.json"


DESIGN_RANK = [
    ({"Practice Guideline", "Guideline", "Consensus statement"}, 3.0, "Guideline / consensus"),
    ({"Meta-Analysis", "Meta-analysis", "Meta analysis", "Systematic Review", "Systematic review"}, 3.0, "Meta-analysis / systematic review"),
    ({"Randomized Controlled Trial", "Randomized controlled trial", "Randomized crossover trial"}, 2.0, "Randomized trial"),
]


def design(p: ResearchPaper) -> tuple[float, str]:
    types = set(p.publication_types or []) | {p.study_type}
    for names, weight, label in DESIGN_RANK:
        if types & names:
            return weight, label
    return 1.0, "Other study design"


N_RE = re.compile(r"\b(?:n\s*=\s*(\d{1,3}(?:,\d{3})+|\d+)|(\d{1,3}(?:,\d{3})+|\d{2,})\s+(?:participants|patients|adults|subjects|"
                  r"individuals|people|persons|women|men|children|adolescents|athletes|students|workers|employees|older adults))\b", re.I)


def sample_size(text: str | None) -> int | None:
    sizes = []
    for m in N_RE.finditer(text or ""):
        try:
            sizes.append(int((m.group(1) or m.group(2)).replace(",", "")))
        except ValueError:
            pass
    sizes = [s for s in sizes if 5 <= s <= 10_000_000]
    return max(sizes) if sizes else None


def quality_score(p: ResearchPaper, n: int | None = None) -> float:
    """Evidence quality used to rank papers (higher is better).

    design (guideline/meta-analysis 3, RCT 2, other 1)
      x sample size factor (1-2, log scale)
      x impact factor from the Relative Citation Ratio (log scale: RCR 1 = 1.15, 10 = 1.52, 100 = 2.0; unknown = 1)
      x recency (2015+ = 1.0, older = 0.85).
    Retracted papers score 0. Expert protocols score low by design: they are not evidence.
    """
    if p.retracted:
        return 0.0
    if p.source_type == "expert_protocol":
        return 0.5
    weight, _ = design(p)
    n = n if n is not None else sample_size(p.abstract)
    size = 1 + min(math.log10(n), 6) / 6 if n and n > 1 else 1.0
    impact = 1 + math.log10(1 + min(max(p.rcr, 0), 99)) / 2 if p.rcr is not None else 1.0
    recency = 1.0 if (p.year or 0) >= 2015 else 0.85
    return round(weight * size * impact * recency, 3)


def to_dict(p: ResearchPaper) -> dict[str, Any]:
    return {
        "slug": p.slug, "title": p.title, "authors": p.authors, "year": p.year, "journal": p.journal,
        "citation": p.citation, "doi": p.doi, "url": p.url or (f"https://doi.org/{p.doi}" if p.doi else None),
        "study_type": p.study_type, "sample_size": p.sample_size, "evidence_level": p.evidence_level,
        "topics": p.topics, "finding": p.finding, "source_type": p.source_type, "curated": p.curated,
        "pmid": p.pmid, "citation_count": p.citation_count, "rcr": p.rcr, "nih_percentile": p.nih_percentile,
        "quality": quality_score(p), "design": design(p)[1],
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


class _RelevanceIndex:
    """TF-IDF relevance model over titles and abstracts, rebuilt when the library changes."""

    def __init__(self) -> None:
        self.key: tuple[int, int] | None = None
        self.lock = threading.Lock()

    def scores(self, db: Session, query: str) -> dict[int, float]:
        from sklearn.feature_extraction.text import TfidfVectorizer

        key = (db.scalar(select(func.count(ResearchPaper.id))), db.scalar(select(func.max(ResearchPaper.id))) or 0)
        with self.lock:
            if key != self.key:
                rows = db.execute(select(ResearchPaper.id, ResearchPaper.title, ResearchPaper.abstract,
                                         ResearchPaper.finding)).all()
                self.ids = [row.id for row in rows]
                # Title counted twice: it states the paper's main question.
                docs = [f"{row.title} {row.title} {row.finding or ''} {row.abstract or ''}" for row in rows]
                self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
                self.matrix = self.vectorizer.fit_transform(docs)
                self.key = key
            sims = (self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        return {pid: float(s) for pid, s in zip(self.ids, sims) if s > 0}


relevance_index = _RelevanceIndex()


def search(db: Session, q: str | None = None, topic: str | None = None, study_type: str | None = None,
           source_type: str | None = None, limit: int | None = None, offset: int = 0) -> list[dict[str, Any]]:
    stmt = select(ResearchPaper).where(ResearchPaper.retracted.is_(False))
    relevance: dict[int, float] = {}
    if q:
        relevance = relevance_index.scores(db, q)
        stmt = stmt.where(ResearchPaper.id.in_(list(relevance)) if relevance else ResearchPaper.id < 0)
    if study_type:
        stmt = stmt.where(ResearchPaper.study_type == study_type)
    if source_type:
        stmt = stmt.where(ResearchPaper.source_type == source_type)
    papers = []
    for p in db.scalars(stmt):
        d = to_dict(p)
        d["relevance"] = round(relevance.get(p.id, 0.0), 4)
        papers.append(d)
    # JSON-array filtering differs between SQLite and PostgreSQL, so filter topics in Python.
    if topic:
        papers = [p for p in papers if topic in p["topics"]]
    if q:
        # Relevance to the question first, weighted by evidence quality.
        papers.sort(key=lambda p: -(p["relevance"] * math.sqrt(max(p["quality"], 0.1))))
    else:
        # Hand-verified sources first, then by evidence quality (design x size x impact x recency).
        papers.sort(key=lambda p: (not p["curated"], -p["quality"], -(p["year"] or 0)))
    return papers[offset:offset + limit] if limit else papers[offset:]


def by_slugs(db: Session, slugs: set[str]) -> dict[str, dict[str, Any]]:
    if not slugs:
        return {}
    return {p.slug: to_dict(p) for p in db.scalars(select(ResearchPaper).where(ResearchPaper.slug.in_(slugs)))}
