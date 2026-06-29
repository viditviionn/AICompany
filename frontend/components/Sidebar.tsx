"use client";

type Mode = "workspace" | "knowledge";

const NAV: { key: Mode; label: string; ico: string }[] = [
  { key: "workspace", label: "Workspace", ico: "▣" },
  { key: "knowledge", label: "Knowledge Base", ico: "◆" },
];

export function Sidebar({
  mode,
  onMode,
}: {
  mode: Mode;
  onMode: (m: Mode) => void;
}) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="logo">AI</div>
        <div>
          <h1>AI Company OS</h1>
          <div className="sub">Autonomous delivery</div>
        </div>
      </div>

      {NAV.map((n) => (
        <button
          key={n.key}
          className={`nav-item ${mode === n.key ? "active" : ""}`}
          onClick={() => onMode(n.key)}
        >
          <span className="ico">{n.ico}</span>
          {n.label}
        </button>
      ))}

      <div className="spacer" />

      <div className="nav-foot">
        <div className="sub" style={{ fontSize: 11, color: "var(--muted)" }}>
          research → plan → code → test → docs → PR
        </div>
      </div>
    </aside>
  );
}
