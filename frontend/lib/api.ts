// Thin REST client for the AI Company OS backend.

import type {
  AskResponse,
  Codebase,
  CodeFile,
  CodeGraph,
  Metrics,
  PlanOut,
  ProjectDetail,
  ProjectSummary,
  TaskItem,
  WikiPage,
} from "./types";

export interface Intake {
  requirement?: string;
  why?: string;
  what?: string;
  how?: string;
  codebase?: string;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || "http://localhost:8000";
// Optional API key — sent as X-API-Key when the backend has auth enabled.
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(API_KEY ? { "X-API-Key": API_KEY } : {}),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} — ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  base: API_BASE,

  listProjects: () => http<ProjectSummary[]>("/projects"),

  metrics: () => http<Metrics>("/metrics"),

  getProject: (id: number) => http<ProjectDetail>(`/projects/${id}`),

  // Non-blocking: returns { project_id, status: "running" }.
  // Accepts a free-text requirement or a structured WHY/WHAT/HOW intake.
  createProject: (intake: Intake) =>
    http<{ project_id: number; status: string }>("/projects", {
      method: "POST",
      body: JSON.stringify({ ...intake, wait: false }),
    }),

  // The CEO's task breakdown, for review/editing at the plan gate.
  getPlan: (id: number) => http<PlanOut>(`/projects/${id}/plan`),

  // Plan gate: approve (optionally with edited tasks) or reject the plan.
  decidePlan: (
    id: number,
    decision: "approve" | "reject",
    opts: { notes?: string; tasks?: TaskItem[] } = {},
  ) =>
    http<{ project_id: number; decision: string; status: string }>(
      `/projects/${id}/plan/decision`,
      {
        method: "POST",
        body: JSON.stringify({ decision, notes: opts.notes ?? "", tasks: opts.tasks ?? null }),
      },
    ),

  // Human-in-the-loop: resolve a project waiting at the CEO review gate.
  decide: (id: number, decision: "approve" | "reject", notes = "") =>
    http<{ project_id: number; decision: string; status: string }>(
      `/projects/${id}/decision`,
      { method: "POST", body: JSON.stringify({ decision, notes }) },
    ),

  // --- Knowledge Base: ingested codebases (brownfield) ---------------------

  listCodebases: () => http<Codebase[]>("/codebases"),

  // Ingest a repo (local path on the server, or a git URL).
  ingestCodebase: (source: string, name = "") =>
    http<Codebase>("/codebases", {
      method: "POST",
      body: JSON.stringify({ source, name }),
    }),

  codebaseFiles: (id: number) => http<CodeFile[]>(`/codebases/${id}/files`),

  // Codebase knowledge graph: dependency edges + structural stats.
  codebaseGraph: (id: number) => http<CodeGraph>(`/codebases/${id}/graph`),

  // Auto-Wiki: read stored pages, or (re)generate them.
  getWiki: (id: number) => http<WikiPage[]>(`/codebases/${id}/wiki`),
  generateWiki: (id: number) =>
    http<WikiPage[]>(`/codebases/${id}/wiki`, { method: "POST" }),

  // Codebase Q&A — cited answers from ingested code.
  ask: (question: string, codebase = "") =>
    http<AskResponse>("/ask", {
      method: "POST",
      body: JSON.stringify({ question, codebase }),
    }),

  health: () => http<{ status: string }>("/healthz"),
};
