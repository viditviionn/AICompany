"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Codebase } from "@/lib/types";

const EXAMPLE = {
  why: "Users paste long article titles and need clean, shareable URLs.",
  what: "A slugify utility that converts a title string into a URL-safe slug.",
  how: "Python, standard library only; handle unicode, spaces, and punctuation.",
};

export function NewProjectForm({ onCreated }: { onCreated: (id: number) => void }) {
  // Two intake modes: a quick free-text box, or the guided WHY/WHAT/HOW form.
  const [guided, setGuided] = useState(false);
  const [requirement, setRequirement] = useState("");
  const [why, setWhy] = useState("");
  const [what, setWhat] = useState("");
  const [how, setHow] = useState("");
  const [codebase, setCodebase] = useState("");
  const [codebases, setCodebases] = useState<Codebase[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Offer any ingested codebases so a project can run brownfield against one.
  useEffect(() => {
    api.listCodebases().then(setCodebases).catch(() => setCodebases([]));
  }, []);

  const valid = guided
    ? what.trim().length >= 3 || why.trim().length >= 3
    : requirement.trim().length >= 3;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!valid) return;
    setSubmitting(true);
    setError(null);
    try {
      const base = guided
        ? { why: why.trim(), what: what.trim(), how: how.trim() }
        : { requirement: requirement.trim() };
      const res = await api.createProject(
        codebase ? { ...base, codebase } : base,
      );
      setRequirement("");
      setWhy("");
      setWhat("");
      setHow("");
      onCreated(res.project_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start project");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="card">
      <div className="toolbar">
        <h2 style={{ margin: 0 }}>New Project</h2>
        <button
          className="ghost"
          type="button"
          onClick={() => setGuided((g) => !g)}
          title="Toggle guided WHY / WHAT / HOW intake"
        >
          {guided ? "Simple" : "Guided"}
        </button>
      </div>

      <form className="field" onSubmit={submit}>
        {guided ? (
          <>
            <label className="lbl">
              Why <span className="lbl-sub">vision &amp; purpose</span>
            </label>
            <textarea
              rows={2}
              placeholder="Why does this matter? Who is it for?"
              value={why}
              onChange={(e) => setWhy(e.target.value)}
              disabled={submitting}
            />
            <label className="lbl">
              What <span className="lbl-sub">core requirements</span>
            </label>
            <textarea
              rows={3}
              placeholder="What should it do?"
              value={what}
              onChange={(e) => setWhat(e.target.value)}
              disabled={submitting}
            />
            <label className="lbl">
              How <span className="lbl-sub">technical details &amp; constraints</span>
            </label>
            <textarea
              rows={2}
              placeholder="Stack, constraints, edge cases…"
              value={how}
              onChange={(e) => setHow(e.target.value)}
              disabled={submitting}
            />
            <div className="hint">
              <a
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setWhy(EXAMPLE.why);
                  setWhat(EXAMPLE.what);
                  setHow(EXAMPLE.how);
                }}
              >
                Fill an example
              </a>
            </div>
          </>
        ) : (
          <>
            <textarea
              rows={4}
              placeholder="Describe what you want the AI company to build…"
              value={requirement}
              onChange={(e) => setRequirement(e.target.value)}
              disabled={submitting}
            />
            <div className="hint">
              The CEO agent will break this into tasks, assign engineering, run QA,
              and open a pull request.
            </div>
          </>
        )}

        {codebases.length > 0 && (
          <>
            <label className="lbl">
              Codebase{" "}
              <span className="lbl-sub">build against an ingested repo (optional)</span>
            </label>
            <select
              className="plan-owner"
              value={codebase}
              onChange={(e) => setCodebase(e.target.value)}
              disabled={submitting}
            >
              <option value="">Greenfield — start fresh</option>
              {codebases.map((c) => (
                <option key={c.id} value={c.name}>
                  {c.name} ({c.file_count} files)
                </option>
              ))}
            </select>
          </>
        )}

        {error && <div className="error">{error}</div>}
        <button type="submit" disabled={submitting || !valid}>
          {submitting ? "Starting…" : "Start Project"}
        </button>
      </form>
    </div>
  );
}
