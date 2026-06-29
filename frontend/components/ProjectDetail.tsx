"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ProjectDetail as Detail } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";
import { PlanReview } from "./PlanReview";
import { RunTimeline } from "./RunTimeline";

const TERMINAL = new Set(["completed", "failed", "rejected"]);

export function ProjectDetail({
  projectId,
  feedTick,
}: {
  projectId: number | null;
  // Increments whenever a live feed event arrives, so we re-poll while running.
  feedTick: number;
}) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [loading, setLoading] = useState(false);
  const [deciding, setDeciding] = useState(false);

  const decide = async (decision: "approve" | "reject") => {
    if (projectId == null) return;
    setDeciding(true);
    try {
      await api.decide(projectId, decision);
      const d = await api.getProject(projectId);
      setDetail(d);
    } catch {
      /* the project may have already advanced; the feed will reflect it */
    } finally {
      setDeciding(false);
    }
  };

  const refetch = async () => {
    if (projectId == null) return;
    try {
      setDetail(await api.getProject(projectId));
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    if (projectId == null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    api
      .getProject(projectId)
      .then((d) => !cancelled && setDetail(d))
      .catch(() => !cancelled && setDetail(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // Re-fetch when the selection changes or new feed activity lands (unless done).
  }, [projectId, detail && TERMINAL.has(detail.status) ? "done" : feedTick]);

  if (projectId == null) {
    return (
      <div className="card">
        <div className="empty">Select a project to see its details.</div>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="card">
        <div className="empty">{loading ? "Loading…" : "Project not found."}</div>
      </div>
    );
  }

  const tasks = detail.events.filter((e) => /^\s*#\d+/.test(e.message));

  return (
    <div className="card">
      <div className="detail-head">
        <div>
          <h2 style={{ margin: 0, fontSize: 16, color: "var(--text)" }}>
            {detail.title || `Project #${detail.id}`}
          </h2>
          <div className="req">{detail.requirement}</div>
        </div>
        <StatusBadge status={detail.status} />
      </div>

      {detail.awaiting_approval && (
        <div className="approval">
          <div>
            <strong>Awaiting your approval.</strong> The CEO recommends{" "}
            <span style={{ textTransform: "uppercase", fontWeight: 700 }}>
              {detail.decision || "approve"}
            </span>
            . Approve to ship the pull request, or reject to send it back to
            engineering for a revision.
          </div>
          <div className="approval-actions">
            <button onClick={() => decide("approve")} disabled={deciding}>
              {deciding ? "…" : "Approve"}
            </button>
            <button
              className="ghost"
              onClick={() => decide("reject")}
              disabled={deciding}
            >
              Reject
            </button>
          </div>
        </div>
      )}

      <div className="metrics">
        <div className="metric">
          <div className="k">QA</div>
          <div className="v">
            {detail.status === "completed"
              ? "Passed"
              : detail.status === "failed"
              ? "Failed"
              : "—"}
          </div>
        </div>
        <div className="metric">
          <div className="k">Revisions</div>
          <div className="v">{detail.revision}</div>
        </div>
        <div className="metric">
          <div className="k">Decision</div>
          <div className="v" style={{ textTransform: "capitalize" }}>
            {detail.decision || "—"}
          </div>
        </div>
        <div className="metric">
          <div className="k">LLM Cost</div>
          <div className="v">${detail.cost_usd.toFixed(4)}</div>
        </div>
      </div>

      {tasks.length > 0 && (
        <>
          <h2>Task Breakdown</h2>
          <div className="plist" style={{ maxHeight: "none", marginBottom: 16 }}>
            {tasks.map((t, i) => (
              <div className="pitem" key={i} style={{ cursor: "default" }}>
                {t.message.trim()}
              </div>
            ))}
          </div>
        </>
      )}

      {detail.pr_url && (
        <>
          <h2>Pull Request</h2>
          <div className="report" style={{ marginBottom: 16 }}>
            {detail.pr_url.startsWith("http") ? (
              <a href={detail.pr_url} target="_blank" rel="noreferrer">
                {detail.pr_url}
              </a>
            ) : (
              detail.pr_url
            )}
          </div>
        </>
      )}

      {detail.final_report ? (
        <>
          <h2>Executive Report</h2>
          <div className="report">{detail.final_report}</div>
        </>
      ) : (
        <div className="hint">
          {TERMINAL.has(detail.status)
            ? "No report generated."
            : "Work in progress — the executive report appears when the CEO signs off."}
        </div>
      )}
    </div>
  );
}
