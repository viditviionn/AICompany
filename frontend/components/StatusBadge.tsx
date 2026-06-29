export function StatusBadge({ status }: { status: string }) {
  const cls = (status || "pending").toLowerCase().replace(/\s+/g, "_");
  return (
    <span className={`badge ${cls}`}>
      <span className="dot" />
      {status.replace(/_/g, " ")}
    </span>
  );
}
