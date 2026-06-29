// Shared types mirroring the backend API (ai_company/api/schemas.py).

export interface Metrics {
  projects: number;
  total_cost_usd: number;
  by_status: Record<string, number>;
}

export interface ProjectSummary {
  id: number;
  requirement: string;
  title: string;
  status: string;
  revision: number;
  pr_url: string;
  cost_usd: number;
  created_at: string;
}

export interface EventOut {
  agent: string;
  message: string;
  created_at: string;
}

export interface ProjectDetail {
  id: number;
  requirement: string;
  title: string;
  status: string;
  decision: string;
  revision: number;
  pr_url: string;
  final_report: string;
  cost_usd: number;
  awaiting_approval: boolean;
  awaiting_plan_approval: boolean;
  events: EventOut[];
}

export interface TaskItem {
  id?: number | null;
  title: string;
  owner: string;
}

export interface PlanOut {
  project_id: number;
  title: string;
  status: string;
  awaiting_plan_approval: boolean;
  tasks: TaskItem[];
}

export const TASK_OWNERS = [
  "frontend",
  "backend",
  "database",
  "devops",
  "ai",
  "docs",
] as const;

// --- Codebases (brownfield) ------------------------------------------------

export interface Codebase {
  id: number;
  name: string;
  source: string;
  status: string;
  file_count: number;
  total_bytes: number;
  created_at: string;
}

export interface CodeFile {
  path: string;
  language: string;
  size_bytes: number;
  summary: string;
}

export interface AskResponse {
  answer: string;
  citations: string[];
}

export interface WikiPage {
  slug: string;
  title: string;
  content: string;
  generated_at: string;
}

export interface GraphHub {
  path: string;
  dependents: number;
}

export interface CodeGraph {
  edges: { src: string; dst: string; kind: string }[];
  stats: {
    files: number;
    edges: number;
    hubs: GraphHub[];
    orphans: string[];
  };
}

// Pipeline phases, in order, for the run timeline.
export const PIPELINE_PHASES = [
  { key: "research", label: "Research", agent: "RESEARCH" },
  { key: "plan", label: "Plan", agent: "CEO" },
  { key: "engineering", label: "Build", agent: "BACKEND" },
  { key: "qa", label: "QA", agent: "QA" },
  { key: "docs", label: "Docs", agent: "DOCS" },
  { key: "pr", label: "PR", agent: "DEVOPS" },
  { key: "report", label: "Report", agent: "CEO" },
] as const;

export interface CostSummary {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
}

// Live event pushed over the WebSocket feed.
export interface FeedEvent {
  project_id: number | null;
  agent: string;
  message: string;
}
