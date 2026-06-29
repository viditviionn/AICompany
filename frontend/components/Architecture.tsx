"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { CodeGraph } from "@/lib/types";

/**
 * Architecture view — renders the codebase knowledge graph (file-level import
 * dependencies). Shows structural stats, the most-depended-on "hub" files (the
 * architectural core), and an adjacency list of dependencies. This is the
 * human-facing surface of the knowledge graph that grounds brownfield work.
 */
export function Architecture({ codebaseId }: { codebaseId: number }) {
  const [graph, setGraph] = useState<CodeGraph | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .codebaseGraph(codebaseId)
      .then((g) => !cancelled && setGraph(g))
      .catch(() => !cancelled && setGraph(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [codebaseId]);

  if (loading) {
    return (
      <div className="card">
        <h2>Architecture</h2>
        <div className="hint">Loading dependency graph…</div>
      </div>
    );
  }
  if (!graph) {
    return (
      <div className="card">
        <h2>Architecture</h2>
        <div className="empty">No graph available.</div>
      </div>
    );
  }

  // Group edges by source file for a readable adjacency list.
  const bySrc = new Map<string, string[]>();
  for (const e of graph.edges) {
    bySrc.set(e.src, [...(bySrc.get(e.src) ?? []), e.dst]);
  }
  const sources = [...bySrc.keys()].sort();

  return (
    <div className="card">
      <h2>Architecture</h2>

      <div className="metrics" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
        <div className="metric">
          <div className="k">Files</div>
          <div className="v">{graph.stats.files}</div>
        </div>
        <div className="metric">
          <div className="k">Dependencies</div>
          <div className="v">{graph.stats.edges}</div>
        </div>
        <div className="metric">
          <div className="k">Orphans</div>
          <div className="v">{graph.stats.orphans.length}</div>
        </div>
      </div>

      {graph.stats.hubs.length > 0 && (
        <>
          <div className="k" style={{ marginBottom: 6 }}>
            Core modules (most depended-on)
          </div>
          <div className="cites" style={{ marginBottom: 14 }}>
            {graph.stats.hubs.map((h) => (
              <span className="cite" key={h.path}>
                {h.path} · {h.dependents}
              </span>
            ))}
          </div>
        </>
      )}

      <div className="k" style={{ marginBottom: 6 }}>Dependency map</div>
      {sources.length === 0 ? (
        <div className="hint">
          No in-repo import edges detected (single-file or non-Python/JS repo).
        </div>
      ) : (
        <div className="feed" style={{ maxHeight: 320 }}>
          {sources.map((src) => (
            <div className="line" key={src} style={{ display: "block" }}>
              <span style={{ color: "var(--accent)" }}>{src}</span>
              <span style={{ color: "var(--muted)" }}> → </span>
              <span>{(bySrc.get(src) ?? []).join(", ")}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
