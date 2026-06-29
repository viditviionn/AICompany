"""Relational schema for the company's structured memory.

Project -> Tasks, Artifacts, Events. Codebase -> CodeFiles (ingested existing
repositories for brownfield work). This is what powers the CEO's progress
tracking and the dashboard. Long-term semantic memory (RAG) lives in the vector
store (see vector.py); these tables hold the authoritative state."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    requirement: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(32), default="pending")
    decision: Mapped[str] = mapped_column(String(16), default="")
    revision: Mapped[int] = mapped_column(Integer, default=0)
    pr_url: Mapped[str] = mapped_column(String(512), default="")
    final_report: Mapped[str] = mapped_column(Text, default="")
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    tasks: Mapped[list["Task"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    artifacts: Mapped[list["Artifact"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    events: Mapped[list["Event"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    title: Mapped[str] = mapped_column(Text)
    owner: Mapped[str] = mapped_column(String(64), default="backend")
    status: Mapped[str] = mapped_column(String(32), default="pending")

    project: Mapped[Project] = relationship(back_populates="tasks")


class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str] = mapped_column(String(512))
    content: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=0)

    project: Mapped[Project] = relationship(back_populates="artifacts")


class Event(Base):
    """The company activity feed — one row per agent action."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    agent: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    project: Mapped[Project] = relationship(back_populates="events")


class Codebase(Base):
    """An ingested existing repository — the basis for brownfield work.

    File contents are embedded into the vector store for retrieval; this table
    holds the authoritative index (path, language, size, a short summary) that
    powers the Knowledge Base view and grounds brownfield engineering."""

    __tablename__ = "codebases"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[str] = mapped_column(String(512), default="")  # path or git URL
    status: Mapped[str] = mapped_column(String(32), default="ingesting")
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    total_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    files: Mapped[list["CodeFile"]] = relationship(
        back_populates="codebase", cascade="all, delete-orphan")


class CodeFile(Base):
    __tablename__ = "code_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    codebase_id: Mapped[int] = mapped_column(ForeignKey("codebases.id"))
    path: Mapped[str] = mapped_column(String(1024))
    language: Mapped[str] = mapped_column(String(32), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")

    codebase: Mapped[Codebase] = relationship(back_populates="files")


class CodeEdge(Base):
    """A file-level dependency edge in the codebase knowledge graph.

    src imports dst (both repo-relative paths). Powers the Architecture view and
    lets agents reason about structure, not just retrieved text."""

    __tablename__ = "code_edges"

    id: Mapped[int] = mapped_column(primary_key=True)
    codebase_id: Mapped[int] = mapped_column(ForeignKey("codebases.id"))
    src: Mapped[str] = mapped_column(String(1024))
    dst: Mapped[str] = mapped_column(String(1024))
    kind: Mapped[str] = mapped_column(String(32), default="import")


class WikiPage(Base):
    """An auto-generated wiki page for an ingested codebase (Devin-Wiki style).

    Regenerated on demand; one row per (codebase, slug). Powers the Knowledge
    Base wiki tab."""

    __tablename__ = "wiki_pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    codebase_id: Mapped[int] = mapped_column(ForeignKey("codebases.id"))
    slug: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text, default="")
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
