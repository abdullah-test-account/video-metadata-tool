import type { JobResponse } from "@/types";

export default function ProgressPanel({
  job,
  starting,
  error,
  onRetry,
}: {
  job: JobResponse | null;
  starting: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  if (!starting && !job && !error) return null;
  const progress = Math.max(
    0,
    Math.min(100, Math.round(job?.progress ?? (starting ? 2 : 0))),
  );
  const failed = Boolean(error) || job?.status === "error";
  return (
    <section className="card" aria-label="Processing progress" aria-live="polite">
      <h2>{failed ? "Processing failed" : "Processing…"}</h2>
      {!failed && (
        <>
          <div
            className="progress-track"
            role="progressbar"
            aria-valuenow={progress}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Processing progress"
          >
            <div className="progress-fill" style={{ width: `${progress}%` }} />
          </div>
          <div className="progress-meta">
            <span>
              <strong>{progress}%</strong>
            </span>
            {job?.stage && (
              <span>
                Stage: <strong>{job.stage}</strong>
              </span>
            )}
            <span>{job?.message || "Starting the local processing job…"}</span>
          </div>
          <p className="hint" style={{ marginTop: 10, marginBottom: 0 }}>
            Video and audio streams are copied, not re-encoded, so this is
            normally fast even for large files. Keep this tab open.
          </p>
        </>
      )}
      {failed && (
        <>
          <p className="error-text">
            {error || job?.error || job?.message || "The processing job failed."}
          </p>
          <p className="hint">
            Your original file has not been changed. Check the message above,
            then try again. Detailed errors are in the app&apos;s logs folder.
          </p>
          <button type="button" className="btn primary" onClick={onRetry}>
            Try processing again
          </button>
        </>
      )}
    </section>
  );
}
