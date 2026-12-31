import type { HealthResponse, ToolStatus } from "@/types";

function Pill({ name, tool }: { name: string; tool: ToolStatus | undefined }) {
  if (!tool) {
    return (
      <span className="pill">
        <span className="dot" aria-hidden="true" />
        {name} <span className="ver">checking…</span>
      </span>
    );
  }
  return (
    <span
      className={`pill ${tool.available ? "ok" : "bad"}`}
      title={
        tool.available
          ? `${name} is available`
          : `${name} was not found. Run SETUP.bat to install it locally.`
      }
    >
      <span className="dot" aria-hidden="true" />
      {name}
      <span className="ver">
        {tool.available ? (tool.version ?? "available") : "unavailable — run SETUP.bat"}
      </span>
    </span>
  );
}

export default function Header({
  health,
  backendDown,
  onRetryHealth,
}: {
  health: HealthResponse | null;
  backendDown: boolean;
  onRetryHealth: () => void;
}) {
  return (
    <>
      <header className="header">
        <div>
          <h1>Video Metadata Editor</h1>
          <p className="subtitle">
            Inspect, edit and remove video metadata — 100% local and private.
            Nothing leaves this computer.
          </p>
        </div>
        <div className="pills" aria-label="Tool status">
          <Pill name="ExifTool" tool={health?.exiftool} />
          <Pill name="FFmpeg" tool={health?.ffmpeg} />
          <Pill name="FFprobe" tool={health?.ffprobe} />
        </div>
      </header>
      {backendDown && (
        <div className="banner" role="alert">
          <p>
            <strong>The local backend is not reachable.</strong> Start the app
            with <strong>START.bat</strong> (run <strong>SETUP.bat</strong>{" "}
            first if you have not yet), then reload this page.
          </p>
          <button type="button" className="btn" onClick={onRetryHealth}>
            Retry connection
          </button>
        </div>
      )}
      {health &&
        (!health.exiftool.available || !health.ffmpeg.available) && (
          <div className="banner warn" role="alert">
            <p>
              A required tool is missing. Run <strong>SETUP.bat</strong> to
              download ExifTool and FFmpeg into the project folder, then
              restart with <strong>START.bat</strong>.
            </p>
            <button type="button" className="btn" onClick={onRetryHealth}>
              Re-check
            </button>
          </div>
        )}
    </>
  );
}
