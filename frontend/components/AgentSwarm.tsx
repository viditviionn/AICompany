"use client";

import type { FeedEvent } from "@/lib/types";

// The agent roster, in pipeline order. Labels match the agent codes the
// backend emits on the feed (case-insensitive).
const AGENTS = [
  { code: "RESEARCH", label: "Research" },
  { code: "CEO", label: "CEO" },
  { code: "BACKEND", label: "Backend" },
  { code: "FRONTEND", label: "Frontend" },
  { code: "DATABASE", label: "Database" },
  { code: "AI", label: "AI" },
  { code: "QA", label: "QA" },
  { code: "DOCS", label: "Docs" },
  { code: "DEVOPS", label: "DevOps" },
];

/**
 * Visualizes the agent swarm: each agent is a pill that lights up as it
 * participates. The most recent agent on the feed is "active"; any agent
 * that has already spoken is "done".
 */
export function AgentSwarm({ events }: { events: FeedEvent[] }) {
  const seen = new Set<string>();
  for (const e of events) seen.add((e.agent || "").toUpperCase());

  const lastAgent = events.length
    ? (events[events.length - 1].agent || "").toUpperCase()
    : "";

  return (
    <div className="card">
      <h2>Agent Swarm</h2>
      <div className="swarm">
        {AGENTS.map((a) => {
          const isActive = a.code === lastAgent;
          const isDone = !isActive && seen.has(a.code);
          const cls = isActive ? "active" : isDone ? "done" : "";
          return (
            <span key={a.code} className={`swarm-agent ${cls}`}>
              <span className="pip" />
              {a.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}
