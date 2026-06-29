"""FastAPI application exposing the AI Company OS pipeline.

POST /projects        -> start a run (background by default; wait=true to block)
GET  /projects/{id}   -> project state + activity feed
WS   /ws              -> live activity feed (all projects)
GET  /healthz         -> liveness
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from ..config import get_settings
from ..memory.db import get_session, init_db
from ..memory.repository import Repository
from ..observability.logging import configure_logging, get_logger
from ..agents.codebase_qa import CodebaseQA
from ..agents.wiki import WikiAgent
from ..llm.factory import get_llm
from ..orchestration.approvals import approvals, plan_approvals
from ..orchestration.runner import run_project
from ..tools.ingest import ingest_codebase
from .schemas import (
    AskRequest,
    AskResponse,
    CodebaseOut,
    CodeFileOut,
    CreateProjectRequest,
    DecisionRequest,
    EventOut,
    IngestRequest,
    MetricsOut,
    PlanDecisionRequest,
    PlanOut,
    ProjectOut,
    ProjectSummary,
    TaskItem,
    WikiPageOut,
)
from .security import key_matches, require_api_key
from .ws import hub

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    await init_db()
    log.info("api_started", auth="on" if get_settings().api_key else "off")
    yield


# All routes require a valid API key when API_KEY is configured (see security.py).
# root_path tells FastAPI it's mounted under a proxy prefix (e.g. "/api" behind
# nginx) so Swagger UI and the OpenAPI spec emit correctly-prefixed URLs.
app = FastAPI(
    title="AI Company OS",
    version="0.1.0",
    lifespan=lifespan,
    dependencies=[Depends(require_api_key)],
    root_path=get_settings().root_path,
)

# The dashboard is served from a separate origin in dev (Next.js on :3000).
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list(),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/metrics", response_model=MetricsOut)
async def metrics() -> MetricsOut:
    async with get_session() as session:
        return MetricsOut(**await Repository(session).metrics())


@app.post("/codebases", response_model=CodebaseOut)
async def ingest(body: IngestRequest) -> CodebaseOut:
    """Ingest an existing repository (local path or git URL) for brownfield work."""
    try:
        result = await ingest_codebase(body.source, body.name)
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    async with get_session() as session:
        repo = Repository(session)
        cb = await repo.create_codebase(result.name, result.source, result.files,
                                        result.total_bytes, result.edges)
        return CodebaseOut(
            id=cb.id, name=cb.name, source=cb.source, status=cb.status,
            file_count=cb.file_count, total_bytes=cb.total_bytes,
            created_at=cb.created_at.isoformat(),
        )


@app.get("/codebases", response_model=list[CodebaseOut])
async def list_codebases() -> list[CodebaseOut]:
    async with get_session() as session:
        repo = Repository(session)
        return [
            CodebaseOut(id=c.id, name=c.name, source=c.source, status=c.status,
                        file_count=c.file_count, total_bytes=c.total_bytes,
                        created_at=c.created_at.isoformat())
            for c in await repo.list_codebases()
        ]


@app.get("/codebases/{codebase_id}/files", response_model=list[CodeFileOut])
async def codebase_files(codebase_id: int) -> list[CodeFileOut]:
    async with get_session() as session:
        repo = Repository(session)
        if await repo.get_codebase(codebase_id) is None:
            raise HTTPException(status_code=404, detail="codebase not found")
        return [
            CodeFileOut(path=f.path, language=f.language, size_bytes=f.size_bytes,
                        summary=f.summary)
            for f in await repo.codebase_files(codebase_id)
        ]


@app.get("/codebases/{codebase_id}/graph")
async def codebase_graph(codebase_id: int) -> dict:
    """The codebase knowledge graph: dependency edges + structural stats."""
    from ..tools.graph import CodeGraph, GraphEdge, graph_stats

    async with get_session() as session:
        repo = Repository(session)
        if await repo.get_codebase(codebase_id) is None:
            raise HTTPException(status_code=404, detail="codebase not found")
        files = [f.path for f in await repo.codebase_files(codebase_id)]
        rows = await repo.codebase_edges(codebase_id)
        graph = CodeGraph(edges=[GraphEdge(e.src, e.dst, e.kind) for e in rows])
        return {
            "edges": [{"src": e.src, "dst": e.dst, "kind": e.kind} for e in rows],
            "stats": graph_stats(graph, files),
        }


@app.post("/codebases/{codebase_id}/wiki", response_model=list[WikiPageOut])
async def generate_wiki(codebase_id: int) -> list[WikiPageOut]:
    """Auto-generate (or refresh) the wiki for an ingested codebase (Devin Wiki)."""
    from ..tools.graph import CodeGraph, GraphEdge, graph_stats

    async with get_session() as session:
        repo = Repository(session)
        cb = await repo.get_codebase(codebase_id)
        if cb is None:
            raise HTTPException(status_code=404, detail="codebase not found")
        files = await repo.codebase_files(codebase_id)
        rows = await repo.codebase_edges(codebase_id)
        graph = CodeGraph(edges=[GraphEdge(e.src, e.dst, e.kind) for e in rows])
        hubs = graph_stats(graph, [f.path for f in files])["hubs"]

        pages = await WikiAgent(get_llm()).generate(cb.name, files, hubs)
        await repo.save_wiki(codebase_id, pages)
        saved = await repo.wiki_pages(codebase_id)
        return [
            WikiPageOut(slug=p.slug, title=p.title, content=p.content,
                        generated_at=p.generated_at.isoformat())
            for p in saved
        ]


@app.get("/codebases/{codebase_id}/wiki", response_model=list[WikiPageOut])
async def get_wiki(codebase_id: int) -> list[WikiPageOut]:
    """The stored wiki pages for a codebase (empty list if not yet generated)."""
    async with get_session() as session:
        repo = Repository(session)
        if await repo.get_codebase(codebase_id) is None:
            raise HTTPException(status_code=404, detail="codebase not found")
        return [
            WikiPageOut(slug=p.slug, title=p.title, content=p.content,
                        generated_at=p.generated_at.isoformat())
            for p in await repo.wiki_pages(codebase_id)
        ]


@app.post("/ask", response_model=AskResponse)
async def ask(body: AskRequest) -> AskResponse:
    """Codebase Q&A: cited answers from ingested code (Devin Search-style)."""
    result = await CodebaseQA(get_llm()).ask(body.question, body.codebase or None)
    return AskResponse(answer=result["answer"], citations=result["citations"])


@app.get("/projects", response_model=list[ProjectSummary])
async def list_projects() -> list[ProjectSummary]:
    async with get_session() as session:
        repo = Repository(session)
        projects = await repo.list_projects()
        return [
            ProjectSummary(
                id=p.id, requirement=p.requirement, title=p.title, status=p.status,
                revision=p.revision, pr_url=p.pr_url, cost_usd=p.cost_usd,
                created_at=p.created_at.isoformat(),
            )
            for p in projects
        ]


@app.post("/projects")
async def create_project(body: CreateProjectRequest) -> dict:
    if not body.has_intake():
        raise HTTPException(status_code=422, detail="provide a requirement or WHY/WHAT/HOW")
    emit = hub.make_emitter()
    kwargs = dict(requirement=body.requirement, why=body.why, what=body.what,
                  how=body.how, codebase=body.codebase)
    if body.wait:
        return await run_project(emit=emit, **kwargs)

    started: asyncio.Future[int] = asyncio.get_event_loop().create_future()

    async def on_start(pid: int) -> None:
        if not started.done():
            started.set_result(pid)

    async def runner() -> None:
        try:
            await run_project(emit=emit, on_start=on_start, **kwargs)
        except Exception as exc:  # surface failures on the feed, don't crash the server
            log.error("project_run_failed", error=str(exc))
            await hub.broadcast({"agent": "system", "message": f"run failed: {exc}"})

    asyncio.create_task(runner())
    project_id = await started
    return {"project_id": project_id, "status": "running"}


@app.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(project_id: int) -> ProjectOut:
    async with get_session() as session:
        repo = Repository(session)
        project = await repo.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="project not found")
        events = await repo.events(project_id)
        return ProjectOut(
            id=project.id, requirement=project.requirement, title=project.title,
            status=project.status, decision=project.decision, revision=project.revision,
            pr_url=project.pr_url, final_report=project.final_report,
            cost_usd=project.cost_usd,
            awaiting_approval=approvals.is_pending(project.id),
            awaiting_plan_approval=plan_approvals.is_pending(project.id),
            events=[EventOut(agent=e.agent, message=e.message,
                             created_at=e.created_at.isoformat()) for e in events],
        )


@app.get("/projects/{project_id}/plan", response_model=PlanOut)
async def get_plan(project_id: int) -> PlanOut:
    """The CEO's task breakdown for review/editing at the plan gate."""
    async with get_session() as session:
        repo = Repository(session)
        project = await repo.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="project not found")
        tasks = await repo.list_tasks(project_id)
        return PlanOut(
            project_id=project.id, title=project.title, status=project.status,
            awaiting_plan_approval=plan_approvals.is_pending(project.id),
            tasks=[TaskItem(id=t.id, title=t.title, owner=t.owner) for t in tasks],
        )


@app.post("/projects/{project_id}/plan/decision")
async def decide_plan(project_id: int, body: PlanDecisionRequest) -> dict:
    """Plan gate: approve (optionally with edited tasks) or reject the plan."""
    payload = None
    if body.tasks is not None:
        payload = {"tasks": [{"title": t.title, "owner": t.owner} for t in body.tasks]}
    resolved = plan_approvals.resolve(project_id, body.decision, body.notes, payload)
    if not resolved:
        raise HTTPException(status_code=409, detail="project is not awaiting plan approval")
    return {"project_id": project_id, "decision": body.decision, "status": "resolved"}


@app.post("/projects/{project_id}/decision")
async def decide(project_id: int, body: DecisionRequest) -> dict:
    """Human-in-the-loop: approve or reject a project waiting at the review gate."""
    resolved = approvals.resolve(project_id, body.decision, body.notes)
    if not resolved:
        raise HTTPException(status_code=409, detail="project is not awaiting approval")
    return {"project_id": project_id, "decision": body.decision, "status": "resolved"}


@app.websocket("/ws")
async def ws_feed(ws: WebSocket, key: str = "") -> None:
    # Browsers can't set headers on a WebSocket, so the feed authenticates via a
    # ?key= query token. Reject before accepting when auth is enabled.
    if not key_matches(key):
        await ws.close(code=1008)  # policy violation
        return
    await ws.accept()
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()  # keep-alive; client isn't required to send
    except WebSocketDisconnect:
        await hub.disconnect(ws)
