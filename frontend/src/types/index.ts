export interface ToolStatus {
  available: boolean;
  version: string | null;
}

export interface HealthResponse {
  status: string;
  exiftool: ToolStatus;
  ffmpeg: ToolStatus;
  ffprobe: ToolStatus;
  output_dir: string;
}

export interface FileInfo {
  name: string;
  extension: string;
  format: string | null;
  size_bytes: number;
  duration_seconds: number | null;
}

export interface Summary {
  video_codec: string | null;
  resolution: string | null;
  frame_rate: string | number | null;
  video_bitrate: string | number | null;
  pixel_format: string | null;
  color_space: string | null;
  audio_codec: string | null;
  sample_rate: string | number | null;
  channels: string | number | null;
  audio_bitrate: string | number | null;
  stream_count: number | null;
}

export interface MetadataField {
  id: string;
  key: string;
  label: string;
  value: string;
  category: string;
  source: string;
  editable: boolean;
  removable: boolean;
  edit_key: string | null;
  kind: string;
}

export interface InspectResponse {
  session_id: string;
  file: FileInfo;
  summary: Summary;
  fields: MetadataField[];
  raw: { exiftool: unknown; ffprobe: unknown };
  warnings: string[];
}

export interface ProcessRequest {
  session_id: string;
  edits: Record<string, string>;
  removals: string[];
  remove_all: boolean;
  output_filename: string | null;
}

export interface ComparisonRow {
  key: string;
  label: string;
  original: string | null;
  processed: string | null;
  status: string;
}

export interface RemainingField {
  key: string;
  label: string;
  value: string;
}

export interface JobResult {
  output: { filename: string; size_bytes: number; download_url: string };
  strategy: string;
  elapsed_seconds: number;
  comparison: ComparisonRow[];
  remaining_removable: RemainingField[];
  verification: {
    readable: boolean;
    video_codec_preserved: boolean;
    resolution_preserved: boolean;
    duration_seconds: number | null;
    stream_count: number | null;
    notes: string[];
  };
}

export interface JobResponse {
  job_id: string;
  status: "queued" | "running" | "done" | "error";
  progress: number;
  stage: string;
  message: string;
  error: string | null;
  result: JobResult | null;
}
