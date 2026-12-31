"use client";

import { useState } from "react";
import type { JobResult } from "@/types";
import { formatBytes, formatDuration, openOutputFolder } from "@/services/api";
import ComparisonTable from "./ComparisonTable";

function Check({ ok, label }: { ok: boolean; label: string }) {
  return (
    <li>
      <span className={`mark ${ok ? "yes" : "no"}`} aria-hidden="true">
        {ok ? "✓" : "✗"}
      </span>
      <span>
        {label}
        <span className="field-key"> — {ok ? "verified" : "NOT verified"}</span>
      </span>
    </li>
  );
}

export default function ResultsPanel({
  result,
  onStartOver,
}: {
  result: JobResult;
  onStartOver: () => void;
}) {
  const [folderMsg, setFolderMsg] = useState<string | null>(null);
  const [folderError, setFolderError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);
  const v = result.verification;
  const duration = formatDuration(v.duration_seconds);

  async function handleOpenFolder() {
    setOpening(true);
    setFolderMsg(null);
    setFolderError(null);
    try {
      await openOutputFolder();
      setFolderMsg("Output folder opened in File Explorer.");
    } catch (e) {
      setFolderError(
        e instanceof Error ? e.message : "Could not open the output folder.",
      );
    } finally {
      setOpening(false);
    }
  }

  return (
    <section className="card" aria-label="Processing result">
      <h2>Done — your processed video is ready</h2>
      <p className="hint">
        <strong>{result.output.filename}</strong> ·{" "}
        {formatBytes(result.output.size_bytes)} · processed in{" "}
        {result.elapsed_seconds.toFixed(1)}s
        {result.strategy ? ` · method: ${result.strategy}` : ""}
      </p>

      <h3 style={{ marginBottom: 0 }}>Verification of the output file</h3>
      <ul className="checklist">
        <Check ok={v.readable} label="Output file can be read back" />
        <Check ok={v.video_codec_preserved} label="Video codec preserved (no re-encode)" />
        <Check ok={v.resolution_preserved} label="Resolution preserved" />
        <li>
          <span className={`mark ${duration ? "yes" : "no"}`} aria-hidden="true">
            {duration ? "✓" : "✗"}
          </span>
          <span>Duration: {duration ?? "could not be verified"}</span>
        </li>
        <li>
          <span
            className={`mark ${v.stream_count !== null ? "yes" : "no"}`}
            aria-hidden="true"
          >
            {v.stream_count !== null ? "✓" : "✗"}
          </span>
          <span>
            Streams in output: {v.stream_count ?? "could not be verified"}
          </span>
        </li>
      </ul>
      {v.notes.length > 0 && (
        <ul>
          {v.notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      )}

      {result.remaining_removable.length > 0 && (
        <div className="remaining-box" role="alert">
          <h3>
            ⚠ {result.remaining_removable.length} removable field
            {result.remaining_removable.length === 1 ? "" : "s"} could not be
            removed
          </h3>
          <p style={{ marginTop: 0 }}>
            These fields are still present in the output file. They may be
            stored inside a stream or codec header that this container does
            not allow to be stripped without re-encoding:
          </p>
          <ul>
            {result.remaining_removable.map((f, i) => (
              <li key={`${f.key}-${i}`}>
                <strong>{f.label}</strong> ({f.key}): {f.value}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="result-actions">
        <a className="btn primary big" href={result.output.download_url} download={result.output.filename}>
          Download processed video
        </a>
        <button type="button" className="btn big" onClick={handleOpenFolder} disabled={opening}>
          {opening ? "Opening…" : "Open output folder"}
        </button>
        <button type="button" className="btn big" onClick={onStartOver}>
          Start over / choose another video
        </button>
      </div>
      {folderMsg && <p aria-live="polite">{folderMsg}</p>}
      {folderError && (
        <p className="error-text" role="alert">
          {folderError}
        </p>
      )}

      <div style={{ marginTop: 24 }}>
        <ComparisonTable rows={result.comparison} />
      </div>
    </section>
  );
}
