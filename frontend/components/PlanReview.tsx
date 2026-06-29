"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { TASK_OWNERS, type TaskItem } from "@/lib/types";

/**
 * Plan-approval gate UI (mirrors Blitzy's "Agent Action Plan" review and Devin's
 * Interactive Planning): shows the CEO's task breakdown, lets the reviewer edit
 * it inline, then approve (sending edits) or reject before any engineering runs.
 */
export function PlanReview({
  projectId,
  onResolved,
}: {
  projectId: number;
  onResolved: () => void;
}) {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [edited, setEdited] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getPlan(projectId)
      .then((p) => !cancelled && setTasks(p.tasks))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const update = (i: number, patch: Partial<TaskItem>) => {
    setTasks((ts) => ts.map((t, j) => (j === i ? { ...t, ...patch } : t)));
    setEdited(true);
  };
  const remove = (i: number) => {
    setTasks((ts) => ts.filter((_, j) => j !== i));
    setEdited(true);
  };
  const add = () => {
    setTasks((ts) => [...ts, { title: "", owner: "backend" }]);
    setEdited(true);
  };

  const resolve = async (decision: "approve" | "reject") => {
    setBusy(true);
    try {
      const clean = tasks.filter((t) => t.title.trim().length > 0);
      await api.decidePlan(projectId, decision, {
        // Only send edited tasks on approval; rejection needs no payload.
        tasks: decision === "approve" && edited ? clean : undefined,
      });
      onResolved();
    } catch {
      /* the run may have advanced; the feed will reflect it */
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="approval plan-review">
      <div>
        <strong>Review the plan.</strong> The CEO proposed {tasks.length} task(s).
        Edit, reorder ownership, or remove tasks, then approve to start engineering —
        or reject to stop here.
      </div>

      {loading ? (
        <div className="hint">Loading plan…</div>
      ) : (
        <div className="plan-tasks">
          {tasks.map((t, i) => (
            <div className="plan-task" key={i}>
              <span className="plan-num">#{i + 1}</span>
              <input
                className="plan-title"
                value={t.title}
                placeholder="Task description"
                onChange={(e) => update(i, { title: e.target.value })}
                disabled={busy}
              />
              <select
                className="plan-owner"
                value={t.owner}
                onChange={(e) => update(i, { owner: e.target.value })}
                disabled={busy}
              >
                {TASK_OWNERS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
              <button
                className="ghost plan-del"
                type="button"
                onClick={() => remove(i)}
                disabled={busy}
                title="Remove task"
              >
                ✕
              </button>
            </div>
          ))}
          <button className="ghost" type="button" onClick={add} disabled={busy}>
            + Add task
          </button>
        </div>
      )}

      <div className="approval-actions">
        <button onClick={() => resolve("approve")} disabled={busy || loading}>
          {busy ? "…" : edited ? "Approve with edits" : "Approve plan"}
        </button>
        <button
          className="ghost"
          onClick={() => resolve("reject")}
          disabled={busy || loading}
        >
          Reject
        </button>
      </div>
    </div>
  );
}
