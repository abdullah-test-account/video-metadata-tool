"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Header from "@/components/Header";
import DropZone, { ACCEPTED_EXTENSIONS } from "@/components/DropZone";
import SummaryCards from "@/components/SummaryCards";
import MetadataTable from "@/components/MetadataTable";
import ProgressPanel from "@/components/ProgressPanel";
import ResultsPanel from "@/components/ResultsPanel";
import {
  getHealth,
  getJob,
  inspectFile,
  startProcess,
} from "@/services/api";
import type {
  HealthResponse,
  InspectResponse,
  JobResponse,
  MetadataField,
} from "@/types";

function suggestedName(data: InspectResponse | null): string {
  if (!data) return "";
  const name = data.file.name;
  const dot = name.lastIndexOf(".");
  if (dot <= 0) return `${name}_cleaned`;
  return `${name.slice(0, dot)}_cleaned${name.slice(dot)}`;
}

const ILLEGAL_FILENAME = /[\\/:*?"<>|]/;

export default function Home() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendDown, setBackendDown] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [data, setData] = useState<InspectResponse | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [removals, setRemovals] = useState<Set<string>>(new Set());
  const [removeAll, setRemoveAll] = useState(false);
  const [outputFilename, setOutputFilename] = useState("");
  const [starting, setStarting] = useState(false);
  const [job, setJob] = useState<JobResponse | null>(null);
  const [processError, setProcessError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await getHealth();
      setHealth(h);
      setBackendDown(false);
    } catch {
      setHealth(null);
      setBackendDown(true);
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  useEffect(
    () => () => {
      if (pollRef.current) clearInterval(pollRef.current);
    },
    [],
  );

  const resetWork = useCallback(() => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = null;
    setFile(null);
    setData(null);
    setEdits({});
    setRemovals(new Set());
    setRemoveAll(false);
    setOutputFilename("");
    setJob(null);
    setProcessError(null);
    setInspectError(null);
    setStarting(false);
  }, []);

  async function handleSelect(picked: File) {
    const ext = `.${picked.name.split(".").pop()?.toLowerCase() ?? ""}`;
    resetWork();
    setFile(picked);
    if (!ACCEPTED_EXTENSIONS.includes(ext)) {
      setInspectError(
        `“${picked.name}” is not a supported video type. Please choose an MP4, MOV, MKV, AVI, M4V or WebM file.`,
      );
      return;
    }
    if (picked.size === 0) {
      setInspectError("That file is empty (0 bytes), so there is no video to inspect.");
      return;
    }
    setInspecting(true);
    try {
      const result = await inspectFile(picked);
      setData(result);
      setBackendDown(false);
    } catch (e) {
      setInspectError(
        e instanceof Error
          ? e.message
          : "Metadata inspection failed. The file may be corrupted or unsupported.",
      );
    } finally {
      setInspecting(false);
    }
  }

  const handleEdit = useCallback((field: MetadataField, value: string) => {
    setEdits((prev) => {
      const next = { ...prev };
      if (value === String(field.value ?? "")) delete next[field.id];
      else next[field.id] = value;
      return next;
    });
  }, []);

  const handleResetField = useCallback((field: MetadataField) => {
    setEdits((prev) => {
      const next = { ...prev };
      delete next[field.id];
      return next;
    });
  }, []);

  const handleToggleRemoval = useCallback(
    (field: MetadataField, marked: boolean) => {
      setRemovals((prev) => {
        const next = new Set(prev);
        if (marked) next.add(field.id);
        else next.delete(field.id);
        return next;
      });
    },
    [],
  );

  const resetChanges = useCallback(() => {
    setEdits({});
    setRemovals(new Set());
    setRemoveAll(false);
  }, []);

  const processing =
    starting || job?.status === "queued" || job?.status === "running";
  const done = job?.status === "done" && job.result !== null;

  const hasInvalidEdit = useMemo(
    () => Object.values(edits).some((v) => v.trim() === ""),
    [edits],
  );
  const filenameInvalid =
    outputFilename.trim() !== "" && ILLEGAL_FILENAME.test(outputFilename.trim());
  const editCount = Object.keys(edits).length;
  const removalCount = removals.size;
  const hasChanges = removeAll || editCount > 0 || removalCount > 0;
  const removableTotal = data?.fields.filter((f) => f.removable).length ?? 0;

  const processLabel = removeAll
    ? "Remove all metadata & save cleaned video"
    : editCount > 0 && removalCount > 0
      ? `Apply ${editCount} edit${editCount === 1 ? "" : "s"} + ${removalCount} removal${removalCount === 1 ? "" : "s"}`
      : editCount > 0
        ? `Apply ${editCount} edit${editCount === 1 ? "" : "s"} & save`
        : removalCount > 0
          ? `Remove ${removalCount} field${removalCount === 1 ? "" : "s"} & save`
          : "Process video";

  async function handleProcess() {
    if (!data || processing) return;
    setProcessError(null);
    setJob(null);
    setStarting(true);
    try {
      const editPayload: Record<string, string> = {};
      for (const field of data.fields) {
        if (field.id in edits && !removals.has(field.id)) {
          editPayload[field.edit_key || field.key] = edits[field.id];
        }
      }
      const { job_id } = await startProcess({
        session_id: data.session_id,
        edits: editPayload,
        removals: [...removals],
        remove_all: removeAll,
        output_filename: outputFilename.trim() || null,
      });
      setStarting(false);
      let finished = false;
      const poll = async (): Promise<boolean> => {
        try {
          const status = await getJob(job_id);
          setJob(status);
          if (status.status === "done" || status.status === "error") {
            finished = true;
            if (pollRef.current) clearInterval(pollRef.current);
            pollRef.current = null;
          }
        } catch (e) {
          finished = true;
          if (pollRef.current) clearInterval(pollRef.current);
          pollRef.current = null;
          setProcessError(
            e instanceof Error
              ? e.message
              : "Lost contact with the processing job.",
          );
        }
        return finished;
      };
      const alreadyDone = await poll();
      if (!alreadyDone) {
        pollRef.current = setInterval(() => void poll(), 500);
      }
    } catch (e) {
      setStarting(false);
      setProcessError(
        e instanceof Error ? e.message : "Could not start processing.",
      );
    }
  }

  return (
    <main className="page">
      <Header
        health={health}
        backendDown={backendDown}
        onRetryHealth={() => void refreshHealth()}
      />

      <DropZone
        file={file}
        inspecting={inspecting}
        onSelect={(f) => void handleSelect(f)}
        onClear={resetWork}
      />

      {inspectError && (
        <div className="banner" role="alert">
          <p>
            <strong>Could not inspect that file.</strong> {inspectError}
          </p>
          <button type="button" className="btn" onClick={resetWork}>
            Choose a different video
          </button>
        </div>
      )}

      {data && !done && (
        <>
          <SummaryCards data={data} />
          <MetadataTable
            fields={data.fields}
            edits={edits}
            removals={removals}
            removeAll={removeAll}
            disabled={processing}
            onEdit={handleEdit}
            onResetField={handleResetField}
            onToggleRemoval={handleToggleRemoval}
            onResetAll={resetChanges}
            raw={data.raw}
          />

          <section className="card" aria-label="Processing options">
            <h2>3. Process &amp; save</h2>
            <p className="hint">
              A new file is written to the output folder
              {health?.output_dir ? (
                <>
                  {" "}
                  (<code>{health.output_dir}</code>)
                </>
              ) : null}
              . The original is never modified, and video/audio streams are
              copied without re-encoding wherever the container allows it.
            </p>
            <div className="actions-bar" style={{ position: "static", boxShadow: "none" }}>
              <div>
                <button
                  type="button"
                  className={`btn danger-outline${removeAll ? " active" : ""}`}
                  aria-pressed={removeAll}
                  disabled={processing || removableTotal === 0}
                  onClick={() => setRemoveAll((v) => !v)}
                >
                  {removeAll
                    ? `✓ Remove ALL removable metadata (${removableTotal} fields) — click to undo`
                    : `Remove all removable metadata (${removableTotal} fields)`}
                </button>
                {removableTotal === 0 && (
                  <p className="pending" style={{ marginTop: 8 }}>
                    No removable metadata fields were found in this file.
                  </p>
                )}
              </div>
              <div className="grow">
                <label className="label-sm" htmlFor="output-filename">
                  Output filename (optional)
                </label>
                <input
                  id="output-filename"
                  className={`filename-input${filenameInvalid ? " invalid" : ""}`}
                  type="text"
                  placeholder={suggestedName(data)}
                  value={outputFilename}
                  disabled={processing}
                  aria-invalid={filenameInvalid}
                  onChange={(e) => setOutputFilename(e.target.value)}
                />
                {filenameInvalid && (
                  <div className="field-error">
                    Filenames cannot contain \ / : * ? &quot; &lt; &gt; or |
                  </div>
                )}
              </div>
              <button
                type="button"
                className="btn primary big"
                disabled={
                  !hasChanges || processing || hasInvalidEdit || filenameInvalid
                }
                onClick={() => void handleProcess()}
              >
                {processing ? "Processing…" : processLabel}
              </button>
              {removeAll && (
                <p className="remove-all-note" role="note">
                  Remove-all is ON: every removable field (GPS, device, dates,
                  author, encoder, comments…) will be stripped. Technical
                  fields needed for playback are kept, and anything that
                  cannot be removed will be reported after processing.
                </p>
              )}
              {!hasChanges && (
                <p className="pending" style={{ width: "100%", margin: 0 }}>
                  Edit a value, tick Remove on one or more fields, or turn on
                  remove-all — then this button becomes available.
                </p>
              )}
              {hasInvalidEdit && (
                <p className="error-text" style={{ width: "100%", margin: 0 }}>
                  One edited value is empty. Fix or reset it before processing.
                </p>
              )}
            </div>
          </section>

          <ProgressPanel
            job={job}
            starting={starting}
            error={processError}
            onRetry={() => void handleProcess()}
          />
        </>
      )}

      {data && done && job?.result && (
        <>
          <SummaryCards data={data} />
          <ResultsPanel result={job.result} onStartOver={resetWork} />
        </>
      )}

      <p className="footer-note">
        Fully local utility — ExifTool + FFmpeg run on this computer. Close it
        any time with STOP.bat.
      </p>
    </main>
  );
}
