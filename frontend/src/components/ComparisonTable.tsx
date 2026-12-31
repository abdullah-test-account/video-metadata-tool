"use client";

import { useMemo, useState } from "react";
import type { ComparisonRow } from "@/types";

function statusClass(status: string): string {
  const s = status.toLowerCase();
  if (s.includes("remov") && !s.includes("remaining")) return "removed";
  if (s.includes("remain")) return "remaining";
  if (s.includes("edit") || s.includes("chang") || s.includes("modif"))
    return "edited-status";
  if (s.includes("add")) return "added";
  if (s.includes("preserv")) return "preserved";
  if (s.includes("unchang")) return "unchanged";
  return "technical";
}

const CHANGED = ["removed", "edited", "added", "remaining", "changed", "modified"];

export default function ComparisonTable({ rows }: { rows: ComparisonRow[] }) {
  const [changedOnly, setChangedOnly] = useState(true);
  const visible = useMemo(
    () =>
      changedOnly
        ? rows.filter((r) =>
            CHANGED.some((c) => r.status.toLowerCase().includes(c)),
          )
        : rows,
    [rows, changedOnly],
  );
  const counts = useMemo(() => {
    const map = new Map<string, number>();
    for (const r of rows) map.set(r.status, (map.get(r.status) ?? 0) + 1);
    return [...map.entries()];
  }, [rows]);

  return (
    <div>
      <div className="controls">
        <h3 style={{ margin: 0, flex: "1 1 auto" }}>
          Before / after comparison
        </h3>
        <div className="chips" style={{ margin: 0 }} role="group" aria-label="Comparison filter">
          <button
            type="button"
            className={`chip${changedOnly ? " active" : ""}`}
            aria-pressed={changedOnly}
            onClick={() => setChangedOnly(true)}
          >
            Changed only
          </button>
          <button
            type="button"
            className={`chip${!changedOnly ? " active" : ""}`}
            aria-pressed={!changedOnly}
            onClick={() => setChangedOnly(false)}
          >
            All fields<span className="count">{rows.length}</span>
          </button>
        </div>
      </div>
      <p className="pending">
        {counts.map(([s, n]) => `${n} ${s}`).join(" · ")}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Metadata</th>
              <th scope="col">Original</th>
              <th scope="col">Processed</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row, i) => (
              <tr key={`${row.key}-${i}`}>
                <td>
                  <div className="field-label">{row.label}</div>
                  <div className="field-key">{row.key}</div>
                </td>
                <td className="field-value">{row.original ?? "—"}</td>
                <td className="field-value">{row.processed ?? "—"}</td>
                <td>
                  <span className={`badge ${statusClass(row.status)}`}>
                    {row.status}
                  </span>
                </td>
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td colSpan={4} className="empty">
                  {changedOnly
                    ? "No changed fields to show. Switch to “All fields” to see everything."
                    : "No comparison data was returned."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
