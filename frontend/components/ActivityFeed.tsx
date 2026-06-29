"use client";

import { useEffect, useRef } from "react";
import type { ConnState } from "@/lib/useFeed";

interface Line {
  id: number;
  agent: string;
  message: string;
  project_id: number | null;
}

export function ActivityFeed({
  events,
  state,
  onClear,
}: {
  events: Line[];
  state: ConnState;
  onClear: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);

  // Auto-scroll to the newest event.
  useEffect(() => {
    ref.current?.scrollTo({ top: ref.current.scrollHeight });
  }, [events.length]);

  return (
    <div className="card">
      <div className="toolbar">
        <h2 style={{ margin: 0 }}>Live Activity Feed</h2>
        <span style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <span className={`conn ${state}`}>
            <span className="dot" />
            {state}
          </span>
          <button className="ghost" onClick={onClear}>
            Clear
          </button>
        </span>
      </div>

      {events.length === 0 ? (
        <div className="empty">
          Waiting for agent activity… start a project to watch the company work.
        </div>
      ) : (
        <div className="feed" ref={ref}>
          {events.map((e) => (
            <div className="line" key={e.id}>
              <span className={`agent agent-${e.agent.toUpperCase()}`}>
                {e.agent.toUpperCase()}
              </span>
              <span>
                {e.project_id ? (
                  <span style={{ color: "var(--muted)" }}>#{e.project_id} </span>
                ) : null}
                {e.message}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
