"""Serializable graph state passed between orchestration nodes.

Kept JSON-serializable (no live objects) so it works identically under LangGraph
and the fallback runner. Live services (DB, LLM, emitter) travel in RunContext,
not here."""

from __future__ import annotations

from typing import TypedDict


class PipelineState(TypedDict, total=False):
    requirement: str  # combined WHY/WHAT/HOW (or the raw ask) used for prompts
    why: str  # vision & purpose (structured intake)
    what: str  # core requirements
    how: str  # technical details / constraints
    project_id: int
    codebase: str  # name of an ingested codebase to ground brownfield work (optional)
    title: str
    tasks: list[dict]
    research: str  # research-agent findings that ground planning + implementation
    plan_decision: str  # "approve" | "reject" at the plan gate
    artifacts: dict[str, str]
    qa_passed: bool
    qa_report: str
    decision: str  # "approve" | "reject" at the final review gate
    review_notes: str
    revision: int
    max_revisions: int
    pr_url: str
    pr_branch: str
    docs: dict[str, str]  # documentation artifacts (README, API docs, changelog)
    final_report: str


def compose_requirement(why: str = "", what: str = "", how: str = "",
                        requirement: str = "") -> str:
    """Fold a structured WHY/WHAT/HOW intake into a single requirement string.

    Falls back to the raw requirement when the structured fields are absent, so
    both the simple and guided intake paths feed the agents one consistent field."""
    parts = []
    if why:
        parts.append(f"WHY (vision & purpose):\n{why}")
    if what:
        parts.append(f"WHAT (core requirements):\n{what}")
    if how:
        parts.append(f"HOW (technical details & constraints):\n{how}")
    return "\n\n".join(parts) if parts else requirement


def initial_state(requirement: str, project_id: int, max_revisions: int,
                  why: str = "", what: str = "", how: str = "",
                  codebase: str = "") -> PipelineState:
    return PipelineState(
        requirement=requirement,
        why=why,
        what=what,
        how=how,
        project_id=project_id,
        codebase=codebase,
        title="",
        tasks=[],
        research="",
        plan_decision="",
        artifacts={},
        qa_passed=False,
        qa_report="",
        decision="",
        review_notes="",
        revision=0,
        max_revisions=max_revisions,
        pr_url="",
        pr_branch="",
        docs={},
        final_report="",
    )
