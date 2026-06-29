"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Codebase, CodeFile } from "@/lib/types";

/**
 * Knowledge Base view (Blitzy "Knowledge Base" / Devin "Wiki + Search"):
 * ingest an existing repository, browse its file index, and ask cited questions
 * about the code. This is the dashboard surface for Sprint 2's brownfield core.
 */
export function KnowledgeBase() {
  const [codebases, setCodebases] = useState<Codebase[]>([]);
  const [selected, setSelected] = useState<Codebase | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.listCodebases();
      setCodebases(list);
      setSelected((cur) => cur ?? (list.length ? list[0] : null));
    } catch {
      /* backend may be down; the workspace tab shows connection state */
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div className="grid">
      <div className="col">
        <IngestForm onIngested={refresh} />
        <CodebaseList
          codebases={codebases}
          selectedId={selected?.id ?? null}
          onSelect={setSelected}
          onRefresh={refresh}
        />
      </div>
      <div className="col">
        <AskPanel codebase={selected?.name ?? ""} />
        {selected && <FileBrowser codebase={selected} />}
      </div>
    </div>
  );
}

function IngestForm({ onIngested }: { onIngested: () => void }) {
  const [source, setSource] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (source.trim().length < 2) return;
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const cb = await api.ingestCodebase(source.trim(), name.trim());
      setMsg(`Ingested “${cb.name}” — ${cb.file_count} files indexed.`);
      setSource("");
      setName("");
      onIngested();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ingestion failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <h2>Ingest a Codebase</h2>
      <form className="field" onSubmit={submit}>
        <input
          placeholder="Git URL or server path (e.g. /srv/repo or https://github.com/org/repo.git)"
          value={source}
          onChange={(e) => setSource(e.target.value)}
          disabled={busy}
        />
        <input
          placeholder="Name (optional)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={busy}
        />
        <div className="hint">
          Walks the repo, indexes code into memory, and makes it available for Q&amp;A
          and brownfield projects. Honors <code>.aicompanyignore</code>.
        </div>
        {msg && <div className="hint" style={{ color: "var(--green)" }}>{msg}</div>}
        {error && <div className="error">{error}</div>}
        <button type="submit" disabled={busy || source.trim().length < 2}>
          {busy ? "Ingesting…" : "Ingest"}
        </button>
      </form>
    </div>
  );
}

function CodebaseList({
  codebases,
  selectedId,
  onSelect,
  onRefresh,
}: {
  codebases: Codebase[];
  selectedId: number | null;
  onSelect: (c: Codebase) => void;
  onRefresh: () => void;
}) {
  return (
    <div className="card">
      <div className="toolbar">
        <h2 style={{ margin: 0 }}>Codebases</h2>
        <button className="ghost" onClick={onRefresh}>
          Refresh
        </button>
      </div>
      {codebases.length === 0 ? (
        <div className="empty">No codebases yet. Ingest one above.</div>
      ) : (
        <div className="plist">
          {codebases.map((c) => (
            <div
              key={c.id}
              className={`pitem ${c.id === selectedId ? "active" : ""}`}
              onClick={() => onSelect(c)}
            >
              <div className="row">
                <span className="title">{c.name}</span>
                <span className="badge ready">
                  <span className="dot" />
                  {c.file_count} files
                </span>
              </div>
              <div className="req">{c.source}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AskPanel({ codebase }: { codebase: string }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<string | null>(null);
  const [citations, setCitations] = useState<string[]>([]);

  const ask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (question.trim().length < 3) return;
    setBusy(true);
    setAnswer(null);
    setCitations([]);
    try {
      const res = await api.ask(question.trim(), codebase);
      setAnswer(res.answer);
      setCitations(res.citations);
    } catch (err) {
      setAnswer(err instanceof Error ? err.message : "Question failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <h2>Ask the Codebase{codebase ? ` — ${codebase}` : ""}</h2>
      <form className="field" onSubmit={ask}>
        <textarea
          rows={2}
          placeholder="e.g. How is authentication handled? Where is the rate limiter?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={busy}
        />
        <button type="submit" disabled={busy || question.trim().length < 3}>
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      {answer && (
        <>
          <div className="report" style={{ marginTop: 12 }}>{answer}</div>
          {citations.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div className="k" style={{ marginBottom: 6 }}>Cited files</div>
              <div className="cites">
                {citations.map((c) => (
                  <span className="cite" key={c}>{c}</span>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function FileBrowser({ codebase }: { codebase: Codebase }) {
  const [files, setFiles] = useState<CodeFile[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .codebaseFiles(codebase.id)
      .then((f) => !cancelled && setFiles(f))
      .catch(() => !cancelled && setFiles([]))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [codebase.id]);

  return (
    <div className="card">
      <h2>Files — {codebase.name}</h2>
      {loading ? (
        <div className="hint">Loading…</div>
      ) : (
        <div className="feed" style={{ maxHeight: 360 }}>
          {files.map((f) => (
            <div className="line" key={f.path} title={f.summary}>
              <span className="agent" style={{ width: 48 }}>{f.language}</span>
              <span>{f.path}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
