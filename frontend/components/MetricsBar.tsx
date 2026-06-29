"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Metrics } from "@/lib/types";

export function MetricsBar({ refreshKey }: { refreshKey: number }) {
  const [metrics, setMetrics] = useState<Metrics | null>(null);

  const load = useCallback(() => {
    api.metrics().then(setMetrics).catch(() => setMetrics(null));
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  if (!metrics) return null;

  const completed = metrics.by_status["completed"] ?? 0;
  const running =
    (metrics.by_status["in_progress"] ?? 0) +
    (metrics.by_status["planning"] ?? 0) +
    (metrics.by_status["awaiting_approval"] ?? 0);

  return (
    <div className="metrics" style={{ marginBottom: 20 }}>
      <div className="metric">
        <div className="k">Projects</div>
        <div className="v">{metrics.projects}</div>
      </div>
      <div className="metric">
        <div className="k">Completed</div>
        <div className="v">{completed}</div>
      </div>
      <div className="metric">
        <div className="k">In Flight</div>
        <div className="v">{running}</div>
      </div>
      <div className="metric">
        <div className="k">Total LLM Cost</div>
        <div className="v">${metrics.total_cost_usd.toFixed(4)}</div>
      </div>
    </div>
  );
}
