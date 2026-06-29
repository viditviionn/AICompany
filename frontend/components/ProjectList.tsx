"use client";

import type { ProjectSummary } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

export function ProjectList({
  projects,
  selectedId,
  onSelect,
  onRefresh,
  loading,
}: {
  projects: ProjectSummary[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  onRefresh: () => void;
  loading: boolean;
}) {
  return (
    <div className="card">
      <div className="toolbar">
        <h2 style={{ margin: 0 }}>Projects</h2>
        <button className="ghost" onClick={onRefresh} disabled={loading}>
          {loading ? <span className="spin" /> : "Refresh"}
        </button>
      </div>

      {projects.length === 0 ? (
        <div className="empty">No projects yet. Start one above.</div>
      ) : (
        <div className="plist">
          {projects.map((p) => (
            <div
              key={p.id}
              className={`pitem ${p.id === selectedId ? "active" : ""}`}
              onClick={() => onSelect(p.id)}
            >
              <div className="row">
                <span className="title">{p.title || `Project #${p.id}`}</span>
                <StatusBadge status={p.status} />
              </div>
              <div className="req">{p.requirement}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
