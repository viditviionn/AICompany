"use client";

import { PIPELINE_PHASES } from "@/lib/types";
import type { EventOut } from "@/lib/types";

/**
 * Per-run timeline (Blitzy progress dashboard / Devin agents tab): a horizontal
 * stepper showing which pipeline phase the run has reached, derived from the
 * persisted activity-feed events. Done phases are filled, the current one pulses,
 * future phases are dim. A rejected/failed run marks its stopping point.
 */
export function RunTimeline({
  events,
  status,
}: {
  events: EventOut[];
  status: string;
}) {
  // A phase is "reached" if any event came from its agent.
  const seenAgents = new Set(events.map((e) => e.agent));
  const reached = PIPELINE_PHASES.map((p) => seenAgents.has(p.agent));

  // The furthest reached phase index (the run's current position).
  let current = -1;
  reached.forEach((r, i) => {
    if (r) current = i;
  });
  const terminal = ["completed", "failed", "rejected"].includes(status);
  const failed = status === "failed" || status === "rejected";

  return (
    <div className="timeline">
      {PIPELINE_PHASES.map((p, i) => {
        const isDone = i < current || (terminal && i <= current && !failed);
        const isCurrent = i === current && !terminal;
        const isFail = failed && i === current;
        const cls = isFail
          ? "tl-step fail"
          : isDone
          ? "tl-step done"
          : isCurrent
          ? "tl-step current"
          : "tl-step";
        return (
          <div className={cls} key={p.key}>
            <span className="tl-dot" />
            <span className="tl-label">{p.label}</span>
            {i < PIPELINE_PHASES.length - 1 && <span className="tl-bar" />}
          </div>
        );
      })}
    </div>
  );
}
