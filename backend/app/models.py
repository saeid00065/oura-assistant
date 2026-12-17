"""Database schema."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    oura_user_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    email: Mapped[str | None] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # Incremented on every data change; analytics caches are keyed on it.
    data_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    connection: Mapped["OuraConnection | None"] = relationship(back_populates="user", cascade="all, delete-orphan")
    profile: Mapped["UserProfile | None"] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserProfile(Base):
    """Optional personal details from Oura, used to personalise thresholds (e.g. step targets by age)."""

    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    age: Mapped[int | None] = mapped_column(Integer)
    biological_sex: Mapped[str | None] = mapped_column(String(16))
    weight_kg: Mapped[float | None]
    height_m: Mapped[float | None]

    user: Mapped[User] = relationship(back_populates="profile")


class OuraConnection(Base):
    __tablename__ = "oura_connections"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    access_token_enc: Mapped[str] = mapped_column(Text)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scopes: Mapped[str | None] = mapped_column(String(255))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_day: Mapped[str | None] = mapped_column(String(10))
    last_sync_error: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="connection")


class OuraRecord(Base):
    """A raw Oura API document, kept verbatim so new fields from Oura are never lost."""

    __tablename__ = "oura_records"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "oura_id", name="uq_record_user_kind_id"),
        Index("ix_records_user_kind_day", "user_id", "kind", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    oura_id: Mapped[str] = mapped_column(String(128))
    day: Mapped[str | None] = mapped_column(String(10))
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | ok | partial | failed
    counts: Mapped[dict[str, int] | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)


class ResearchPaper(Base):
    """Peer-reviewed study that suggestions cite."""

    __tablename__ = "research_papers"
    __table_args__ = (UniqueConstraint("pmid", name="uq_research_papers_pmid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[str] = mapped_column(Text)
    year: Mapped[int] = mapped_column(Integer)
    journal: Mapped[str] = mapped_column(String(255))
    citation: Mapped[str] = mapped_column(String(255))  # volume(issue), pages
    doi: Mapped[str | None] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    study_type: Mapped[str] = mapped_column(String(64))  # meta-analysis, RCT, cohort, consensus...
    sample_size: Mapped[str | None] = mapped_column(String(64))
    evidence_level: Mapped[str] = mapped_column(String(16))  # high | moderate | low | expert
    # peer_reviewed: published study. expert_protocol: practitioner guidance (e.g. Huberman Lab),
    # used for practical how-to steps and always labelled as not peer-reviewed.
    source_type: Mapped[str] = mapped_column(String(32), default="peer_reviewed", server_default="peer_reviewed")
    topics: Mapped[list[str]] = mapped_column(JSON)
    # Hand-written summary for curated sources; imported papers have none (see abstract).
    finding: Mapped[str | None] = mapped_column(Text)
    # Curated sources are verified by hand and cited by suggestions; imported ones form the searchable library.
    curated: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    pmid: Mapped[str | None] = mapped_column(String(16))
    abstract: Mapped[str | None] = mapped_column(Text)
    publication_types: Mapped[list[str] | None] = mapped_column(JSON)
    # Impact from NIH iCite: raw citations and the field-normalised Relative Citation Ratio (1.0 = field average).
    citation_count: Mapped[int | None] = mapped_column(Integer)
    rcr: Mapped[float | None]
    nih_percentile: Mapped[float | None]
    retracted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PaperClaim(Base):
    """A finding extracted from a paper's abstract by the evidence engine."""

    __tablename__ = "paper_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    concept: Mapped[str] = mapped_column(String(32), index=True)  # e.g. caffeine, sleep_timing
    effect: Mapped[str] = mapped_column(String(8))  # improve | worsen | null: effect of the exposure on health
    supports: Mapped[bool | None] = mapped_column(Boolean)  # does it support the recommended direction?
    outcome: Mapped[str] = mapped_column(String(16))  # sleep | recovery | mental | mortality | performance | other
    sentence: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float]
    sample_size: Mapped[int | None] = mapped_column(Integer)
    weight: Mapped[float]


class EngineRun(Base):
    """One build of the evidence engine, with its model metrics."""

    __tablename__ = "engine_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON)
