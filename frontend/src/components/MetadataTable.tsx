"use client";

import { useMemo, useState } from "react";
import type { MetadataField } from "@/types";

export type KindFilter = "all" | "editable" | "removable" | "readonly" | "technical";

const CATEGORY_ORDER = [
  "General",
  "Video",
  "Audio",
  "Privacy",
  "Author & Ownership",
  "Software & Encoder",
  "Dates",
  "Location & Device",
  "Container & Streams",
  "Other",
];

export function normalizedKind(field: MetadataField): string {
  const k = (field.kind || "").toLowerCase().replace(/[\s_-]/g, "");
  if (k.includes("technical")) return "technical";
  if (k.includes("readonly") || k === "read") return "readonly";
  if (k.includes("editable")) return "editable";
  if (k.includes("removable")) return "removable";
  if (field.editable) return "editable";
  if (field.removable) return "removable";
  return "readonly";
}

function kindLabel(field: MetadataField): string {
  const parts: string[] = [];
  if (field.editable) parts.push("Editable");
  if (field.removable) parts.push("Removable");
  if (!parts.length) {
    parts.push(normalizedKind(field) === "technical" ? "Technical" : "Read-only");
  }
  return parts.join(" · ");
}

function matchesKind(field: MetadataField, filter: KindFilter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "editable":
      return field.editable;
    case "removable":
      return field.removable;
    case "technical":
      return normalizedKind(field) === "technical";
    case "readonly":
      return !field.editable && !field.removable && normalizedKind(field) !== "technical";
  }
}

export default function MetadataTable({
  fields,
  edits,
  removals,
  removeAll,
  disabled,
  onEdit,
  onResetField,
  onToggleRemoval,
  onResetAll,
  raw,
}: {
  fields: MetadataField[];
  edits: Record<string, string>;
  removals: Set<string>;
  removeAll: boolean;
  disabled: boolean;
  onEdit: (field: MetadataField, value: string) => void;
  onResetField: (field: MetadataField) => void;
  onToggleRemoval: (field: MetadataField, marked: boolean) => void;
  onResetAll: () => void;
  raw: unknown;
}) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>("All");
  const [kind, setKind] = useState<KindFilter>("all");
  const [showRaw, setShowRaw] = useState(false);
  const [copied, setCopied] = useState(false);

  const categories = useMemo(() => {
    const counts = new Map<string, number>();
    for (const f of fields) counts.set(f.category, (counts.get(f.category) ?? 0) + 1);
    const ordered = CATEGORY_ORDER.filter((c) => counts.has(c));
    for (const c of counts.keys()) if (!ordered.includes(c)) ordered.push(c);
    return ordered.map((c) => ({ name: c, count: counts.get(c) ?? 0 }));
  }, [fields]);

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase();
    return fields.filter((f) => {
      if (category !== "All" && f.category !== category) return false;
      if (!matchesKind(f, kind)) return false;
      if (!q) return true;
      return (
        f.label.toLowerCase().includes(q) ||
        f.key.toLowerCase().includes(q) ||
        String(f.value).toLowerCase().includes(q) ||
        f.category.toLowerCase().includes(q)
      );
    });
  }, [fields, search, category, kind]);

  const editCount = Object.keys(edits).length;
  const removalCount = removals.size;
  const kindOptions: Array<[KindFilter, string]> = [
    ["all", "All"],
    ["editable", "Editable"],
    ["removable", "Removable"],
    ["readonly", "Read-only"],
    ["technical", "Technical"],
  ];

  return (
    <section className="card" aria-label="Metadata explorer">
      <h2>2. Explore &amp; edit metadata</h2>
      <p className="hint">
        {fields.length} fields found. Editable fields can be changed inline;
        tick <strong>Remove</strong> to delete a field. Read-only and
        technical fields are required for playback or cannot be modified in
        this container, so they cannot be edited. Your original file is never
        modified — processing always writes a new file.
      </p>

      <div className="controls">
        <input
          className="search"
          type="search"
          placeholder="Search by name or value… (e.g. GPS, encoder, 2024)"
          aria-label="Search metadata by name or value"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <span className="pending" aria-live="polite">
          <strong>{editCount}</strong> edit{editCount === 1 ? "" : "s"} ·{" "}
          <strong>{removalCount}</strong> removal{removalCount === 1 ? "" : "s"}
          {removeAll ? " · remove-all ON" : ""}
        </span>
        <button
          type="button"
          className="btn"
          onClick={onResetAll}
          disabled={disabled || (editCount === 0 && removalCount === 0 && !removeAll)}
        >
          Reset all changes
        </button>
      </div>

      <div className="chips" role="group" aria-label="Filter by category">
        <span className="chip-label">Category</span>
        <button
          type="button"
          className={`chip${category === "All" ? " active" : ""}`}
          onClick={() => setCategory("All")}
          aria-pressed={category === "All"}
        >
          All<span className="count">{fields.length}</span>
        </button>
        {categories.map((c) => (
          <button
            key={c.name}
            type="button"
            className={`chip${category === c.name ? " active" : ""}`}
            onClick={() => setCategory(c.name)}
            aria-pressed={category === c.name}
          >
            {c.name}
            <span className="count">{c.count}</span>
          </button>
        ))}
      </div>

      <div className="chips" role="group" aria-label="Filter by field type">
        <span className="chip-label">Type</span>
        {kindOptions.map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`chip${kind === value ? " active" : ""}`}
            onClick={() => setKind(value)}
            aria-pressed={kind === value}
          >
            {label}
            <span className="count">
              {fields.filter((f) => matchesKind(f, value)).length}
            </span>
          </button>
        ))}
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Value</th>
              <th scope="col">Category</th>
              <th scope="col">Type</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((field) => {
              const edited = field.id in edits;
              const marked = removals.has(field.id) || (removeAll && field.removable);
              const currentValue = edited ? edits[field.id] : String(field.value ?? "");
              const invalid = edited && currentValue.trim() === "";
              return (
                <tr
                  key={field.id}
                  className={`${marked ? "marked-remove" : ""}${edited && !marked ? " edited" : ""}`}
                >
                  <td>
                    <div className="field-label">{field.label}</div>
                    <div className="field-key">
                      {field.key}
                      {field.source ? ` · ${field.source}` : ""}
                    </div>
                  </td>
                  <td>
                    {field.editable ? (
                      <>
                        <input
                          className={`edit-input${edited ? " changed" : ""}${invalid ? " invalid" : ""}`}
                          type="text"
                          value={currentValue}
                          maxLength={1000}
                          disabled={disabled || marked}
                          aria-label={`Edit ${field.label}`}
                          aria-invalid={invalid}
                          onChange={(e) => onEdit(field, e.target.value)}
                        />
                        {invalid && (
                          <div className="field-error">
                            Value cannot be empty — type a value, reset it, or
                            tick Remove instead.
                          </div>
                        )}
                      </>
                    ) : (
                      <span className="field-value">{String(field.value ?? "—")}</span>
                    )}
                  </td>
                  <td>
                    <span className="badge">{field.category}</span>
                  </td>
                  <td>
                    <span className={`badge ${normalizedKind(field)}`}>
                      {kindLabel(field)}
                    </span>
                  </td>
                  <td>
                    <div className="row-actions">
                      {field.removable && (
                        <label className="remove-toggle">
                          <input
                            type="checkbox"
                            checked={removals.has(field.id)}
                            disabled={disabled || removeAll}
                            aria-label={`Remove ${field.label}`}
                            onChange={(e) => onToggleRemoval(field, e.target.checked)}
                          />
                          Remove
                        </label>
                      )}
                      {edited && (
                        <button
                          type="button"
                          className="btn small"
                          disabled={disabled}
                          onClick={() => onResetField(field)}
                        >
                          Reset value
                        </button>
                      )}
                      {!field.removable && !edited && (
                        <span className="field-key">—</span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
            {visible.length === 0 && (
              <tr>
                <td colSpan={5} className="empty">
                  No metadata fields match the current search and filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="pending" style={{ marginTop: 10 }}>
        Showing {visible.length} of {fields.length} fields.
      </p>

      <div style={{ marginTop: 14 }}>
        <button
          type="button"
          className="btn"
          aria-expanded={showRaw}
          onClick={() => setShowRaw((v) => !v)}
        >
          {showRaw ? "Hide raw metadata" : "Show raw metadata (ExifTool + FFprobe JSON)"}
        </button>
      </div>
      {showRaw && <RawMetadata raw={raw} onCopied={() => setCopied(true)} copied={copied} /> }
    </section>
  );
}

function RawMetadata({
  raw,
  copied,
  onCopied,
}: {
  raw: unknown;
  copied: boolean;
  onCopied: () => void;
}) {
  const text = JSON.stringify(raw ?? {}, null, 2);
  return (
    <div style={{ marginTop: 12 }}>
      <button
        type="button"
        className="btn small"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            onCopied();
          } catch {
            /* clipboard unavailable; user can select the text manually */
          }
        }}
      >
        {copied ? "Copied ✓" : "Copy raw JSON"}
      </button>
      <pre className="raw-pre" tabIndex={0} aria-label="Raw metadata JSON">
        {text}
      </pre>
    </div>
  );
}
