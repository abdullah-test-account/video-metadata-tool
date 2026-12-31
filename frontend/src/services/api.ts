import type {
  HealthResponse,
  InspectResponse,
  JobResponse,
  ProcessRequest,
} from "@/types";

async function parseError(res: Response): Promise<string> {
  try {
    const data: unknown = await res.json();
    if (data && typeof data === "object") {
      const obj = data as Record<string, unknown>;
      for (const k of ["detail", "message", "error"]) {
        const v = obj[k];
        if (typeof v === "string" && v.trim()) return v;
        if (Array.isArray(v) && v.length) {
          const first = v[0] as Record<string, unknown> | string;
          if (typeof first === "string") return first;
          if (first && typeof first.msg === "string") return first.msg;
        }
      }
    }
  } catch {
    /* non-JSON error body */
  }
  return `Request failed (${res.status} ${res.statusText}).`;
}

async function request<T>(input: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(input, init);
  } catch {
    throw new Error(
      "Could not reach the local backend. Make sure the app was started with START.bat, then try again.",
    );
  }
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/api/health", { cache: "no-store" });
}

export function inspectFile(file: File): Promise<InspectResponse> {
  const form = new FormData();
  form.append("file", file);
  return request<InspectResponse>("/api/inspect", {
    method: "POST",
    body: form,
  });
}

export async function startProcess(
  payload: ProcessRequest,
): Promise<{ job_id: string }> {
  return request<{ job_id: string }>("/api/process", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getJob(jobId: string): Promise<JobResponse> {
  return request<JobResponse>(`/api/jobs/${encodeURIComponent(jobId)}`, {
    cache: "no-store",
  });
}

export function openOutputFolder(): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>("/api/open-output-folder", {
    method: "POST",
  });
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes)) return "—";
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / Math.pow(1024, i);
  return `${value >= 100 || i === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[i]}`;
}

export function formatDuration(
  seconds: number | null | undefined,
): string | null {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds))
    return null;
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = h > 0 ? String(m).padStart(2, "0") : String(m);
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}
