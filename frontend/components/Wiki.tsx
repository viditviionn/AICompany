"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { WikiPage } from "@/lib/types";

/**
 * Auto-Wiki panel (Devin-Wiki parity): shows the generated wiki for an ingested
 * codebase — Overview / Architecture / Modules — with a tab per page and a
 * (re)generate button that refreshes them from the current index + graph.
 *
 * Markdown is rendered with a tiny, dependency-free formatter (headings, bold,
 * inline code, lists) — enough for the generated pages without pulling in a
 * markdown library.
 */
export function Wiki({ codebaseId }: { codebaseId: number }) {
  const [pages, setPages] = useState<WikiPage[]>([]);
  const [active, setActive] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPages(await api.getWiki(codebaseId));
    } catch {
      setPages([]);
    } finally {
      setLoading(false);
    }
  }, [codebaseId]);

  useEffect(() => {
    load();
  }, [load]);

  const generate = async () => {
    setBusy(true);
    try {
      const fresh = await api.generateWiki(codebaseId);
      setPages(fresh);
      setActive(0);
    } catch {
      /* leave existing pages in place */
    } finally {
      setBusy(false);
    }
  };

  const current = pages[active];

  return (
    <div className="card">
      <div className="toolbar">
        <h2 style={{ margin: 0 }}>Wiki</h2>
        <button className="ghost" onClick={generate} disabled={busy}>
          {busy ? "Generating…" : pages.length ? "Regenerate" : "Generate"}
        </button>
      </div>

      {loading ? (
        <div className="hint">Loading…</div>
      ) : pages.length === 0 ? (
        <div className="empty">
          No wiki yet. Click <b>Generate</b> to build Overview, Architecture, and
          Modules from the codebase.
        </div>
      ) : (
        <>
          <div className="wiki-tabs">
            {pages.map((p, i) => (
              <button
                key={p.slug}
                className={`wiki-tab ${i === active ? "active" : ""}`}
                onClick={() => setActive(i)}
              >
                {p.title}
              </button>
            ))}
          </div>
          {current && (
            <>
              <div
                className="report wiki-body"
                dangerouslySetInnerHTML={{ __html: renderMarkdown(current.content) }}
              />
              <div className="hint" style={{ marginTop: 8 }}>
                Generated {new Date(current.generated_at).toLocaleString()}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

// Minimal, safe-ish markdown -> HTML for our generated pages. Escapes HTML first,
// then applies a small set of inline/block rules.
function renderMarkdown(md: string): string {
  const esc = (s: string) =>
    s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const lines = esc(md).split("\n");
  const out: string[] = [];
  let inList = false;
  const inline = (s: string) =>
    s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`(.+?)`/g, "<code>$1</code>");

  for (const raw of lines) {
    const line = raw.trimEnd();
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const li = /^[-*]\s+(.*)$/.exec(line);
    if (h) {
      if (inList) { out.push("</ul>"); inList = false; }
      const level = h[1].length;
      out.push(`<h${level}>${inline(h[2])}</h${level}>`);
    } else if (li) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push(`<li>${inline(li[1])}</li>`);
    } else if (line === "") {
      if (inList) { out.push("</ul>"); inList = false; }
    } else {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<p>${inline(line)}</p>`);
    }
  }
  if (inList) out.push("</ul>");
  return out.join("\n");
}
