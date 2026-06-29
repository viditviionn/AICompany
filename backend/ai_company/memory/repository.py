"""Repository: the single write/read path for structured project state.

Agents never touch SQLAlchemy directly — they go through a Repository bound to a
session. This keeps persistence concerns out of agent logic and makes the agents
unit-testable against an in-memory SQLite session."""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    Artifact,
    Codebase,
    CodeEdge,
    CodeFile,
    Event,
    Project,
    Task,
    WikiPage,
)


class Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- projects ----------------------------------------------------------
    async def create_project(self, requirement: str) -> Project:
        project = Project(requirement=requirement, status="planning")
        self.session.add(project)
        await self.session.flush()
        return project

    async def get_project(self, project_id: int) -> Project | None:
        return await self.session.get(Project, project_id)

    async def list_projects(self, limit: int = 100) -> list[Project]:
        result = await self.session.execute(
            select(Project).order_by(Project.id.desc()).limit(limit)
        )
        return list(result.scalars())

    async def update_project(self, project: Project, **fields) -> None:
        for key, value in fields.items():
            setattr(project, key, value)
        await self.session.flush()

    # --- tasks -------------------------------------------------------------
    async def add_tasks(self, project: Project, tasks: list[dict]) -> list[Task]:
        rows = [Task(project_id=project.id, title=t["title"],
                     owner=t.get("owner", "backend")) for t in tasks]
        self.session.add_all(rows)
        await self.session.flush()
        return rows

    async def list_tasks(self, project_id: int) -> list[Task]:
        result = await self.session.execute(
            select(Task).where(Task.project_id == project_id).order_by(Task.id)
        )
        return list(result.scalars())

    async def replace_tasks(self, project: Project, tasks: list[dict]) -> list[Task]:
        """Swap the project's task list for a new one (used by plan editing)."""
        await self.session.execute(delete(Task).where(Task.project_id == project.id))
        return await self.add_tasks(project, tasks)

    # --- artifacts ---------------------------------------------------------
    async def save_artifacts(self, project: Project, files: dict[str, str], revision: int) -> None:
        self.session.add_all([
            Artifact(project_id=project.id, filename=name, content=content, revision=revision)
            for name, content in files.items()
        ])
        await self.session.flush()

    # --- events (activity feed) -------------------------------------------
    async def log_event(self, project: Project, agent: str, message: str) -> Event:
        event = Event(project_id=project.id, agent=agent, message=message)
        self.session.add(event)
        await self.session.flush()
        return event

    async def events(self, project_id: int) -> list[Event]:
        result = await self.session.execute(
            select(Event).where(Event.project_id == project_id).order_by(Event.id)
        )
        return list(result.scalars())

    # --- codebases (brownfield ingestion) ----------------------------------
    async def create_codebase(self, name: str, source: str, files: list,
                              total_bytes: int, edges: list | None = None) -> Codebase:
        """Persist an ingested codebase + its file index + dependency graph."""
        cb = Codebase(name=name, source=source, status="ready",
                      file_count=len(files), total_bytes=total_bytes)
        self.session.add(cb)
        await self.session.flush()
        self.session.add_all([
            CodeFile(codebase_id=cb.id, path=f.path, language=f.language,
                     size_bytes=f.size_bytes, summary=f.summary)
            for f in files
        ])
        if edges:
            self.session.add_all([
                CodeEdge(codebase_id=cb.id, src=e.src, dst=e.dst, kind=e.kind)
                for e in edges
            ])
        await self.session.flush()
        return cb

    async def get_codebase(self, codebase_id: int) -> Codebase | None:
        return await self.session.get(Codebase, codebase_id)

    async def list_codebases(self, limit: int = 100) -> list[Codebase]:
        result = await self.session.execute(
            select(Codebase).order_by(Codebase.id.desc()).limit(limit)
        )
        return list(result.scalars())

    async def codebase_files(self, codebase_id: int) -> list[CodeFile]:
        result = await self.session.execute(
            select(CodeFile).where(CodeFile.codebase_id == codebase_id)
            .order_by(CodeFile.path)
        )
        return list(result.scalars())

    async def codebase_edges(self, codebase_id: int) -> list[CodeEdge]:
        result = await self.session.execute(
            select(CodeEdge).where(CodeEdge.codebase_id == codebase_id)
        )
        return list(result.scalars())

    # --- wiki (auto-generated docs) ----------------------------------------
    async def save_wiki(self, codebase_id: int, pages: list[dict]) -> None:
        """Replace the codebase's wiki pages with a freshly generated set."""
        await self.session.execute(
            delete(WikiPage).where(WikiPage.codebase_id == codebase_id)
        )
        self.session.add_all([
            WikiPage(codebase_id=codebase_id, slug=p["slug"], title=p["title"],
                     content=p["content"])
            for p in pages
        ])
        await self.session.flush()

    async def wiki_pages(self, codebase_id: int) -> list[WikiPage]:
        result = await self.session.execute(
            select(WikiPage).where(WikiPage.codebase_id == codebase_id)
            .order_by(WikiPage.id)
        )
        return list(result.scalars())

    # --- metrics (cost / throughput dashboard) -----------------------------
    async def metrics(self) -> dict:
        """Aggregate company-wide metrics for the dashboard / observability."""
        totals = await self.session.execute(
            select(func.count(Project.id), func.coalesce(func.sum(Project.cost_usd), 0.0))
        )
        count, cost = totals.one()
        by_status = await self.session.execute(
            select(Project.status, func.count(Project.id)).group_by(Project.status)
        )
        return {
            "projects": int(count or 0),
            "total_cost_usd": round(float(cost or 0.0), 6),
            "by_status": {status: int(n) for status, n in by_status.all()},
        }
