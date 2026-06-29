"""API request/response models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateProjectRequest(BaseModel):
    # Either provide a free-text requirement, or the structured WHY/WHAT/HOW intake.
    requirement: str = Field("", examples=["Build a slugify utility"])
    why: str = Field("", description="Vision & purpose")
    what: str = Field("", description="Core requirements")
    how: str = Field("", description="Technical details & constraints")
    codebase: str = Field("", description="Name of an ingested codebase (brownfield)")
    wait: bool = Field(False, description="Block until the run completes and return the full result.")

    def has_intake(self) -> bool:
        return bool(self.requirement.strip() or self.why.strip()
                    or self.what.strip() or self.how.strip())


class IngestRequest(BaseModel):
    source: str = Field(..., description="Local path or git URL to ingest")
    name: str = Field("", description="Optional name (defaults to the repo/dir name)")


class CodebaseOut(BaseModel):
    id: int
    name: str
    source: str
    status: str
    file_count: int
    total_bytes: int
    created_at: str


class CodeFileOut(BaseModel):
    path: str
    language: str
    size_bytes: int
    summary: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3)
    codebase: str = Field("", description="Restrict to one codebase by name")


class AskResponse(BaseModel):
    answer: str
    citations: list[str]


class WikiPageOut(BaseModel):
    slug: str
    title: str
    content: str
    generated_at: str


class DecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    notes: str = ""


class TaskItem(BaseModel):
    id: int | None = None
    title: str
    owner: str = "backend"


class PlanDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    notes: str = ""
    # Optional edited task list to apply on approval (plan editing).
    tasks: list[TaskItem] | None = None


class PlanOut(BaseModel):
    project_id: int
    title: str
    status: str
    awaiting_plan_approval: bool
    tasks: list[TaskItem]


class EventOut(BaseModel):
    agent: str
    message: str
    created_at: str


class MetricsOut(BaseModel):
    projects: int
    total_cost_usd: float
    by_status: dict[str, int]


class ProjectSummary(BaseModel):
    id: int
    requirement: str
    title: str
    status: str
    revision: int
    pr_url: str
    cost_usd: float
    created_at: str


class ProjectOut(BaseModel):
    id: int
    requirement: str
    title: str
    status: str
    decision: str
    revision: int
    pr_url: str
    final_report: str
    cost_usd: float
    awaiting_approval: bool = False
    awaiting_plan_approval: bool = False
    events: list[EventOut] = []
