import type { InspectResponse } from "@/types";
import { formatBytes, formatDuration } from "@/services/api";

export default function SummaryCards({ data }: { data: InspectResponse }) {
  const { file, summary } = data;
  const items: Array<[string, string | null]> = [
    ["Format", file.format ?? (file.extension ? file.extension.toUpperCase() : null)],
    ["File size", formatBytes(file.size_bytes)],
    ["Duration", formatDuration(file.duration_seconds)],
    ["Resolution", summary.resolution],
    ["Video codec", summary.video_codec],
    [
      "Frame rate",
      summary.frame_rate !== null && summary.frame_rate !== undefined
        ? `${summary.frame_rate} fps`.replace(/ fps fps$/, " fps")
        : null,
    ],
    ["Video bitrate", summary.video_bitrate?.toString() ?? null],
    ["Pixel format", summary.pixel_format],
    ["Color space", summary.color_space],
    ["Audio codec", summary.audio_codec],
    [
      "Audio",
      summary.channels !== null || summary.sample_rate !== null
        ? [summary.channels ? `${summary.channels} ch` : null, summary.sample_rate ? `${summary.sample_rate} Hz`.replace(/ Hz Hz$/, " Hz") : null]
            .filter(Boolean)
            .join(" · ") || null
        : null,
    ],
    ["Audio bitrate", summary.audio_bitrate?.toString() ?? null],
    ["Streams", summary.stream_count?.toString() ?? null],
  ];
  const present = items.filter(([, v]) => v !== null && v !== "");
  if (!present.length) return null;
  return (
    <section className="card" aria-label="File summary">
      <h2>File summary</h2>
      <p className="hint">{file.name}</p>
      <div className="summary-grid">
        {present.map(([k, v]) => (
          <div className="summary-item" key={k}>
            <div className="k">{k}</div>
            <div className="v">{v}</div>
          </div>
        ))}
      </div>
      {data.warnings.length > 0 && (
        <div className="banner warn" style={{ marginTop: 16, marginBottom: 0 }} role="note">
          <div>
            {data.warnings.map((w, i) => (
              <p key={i}>{w}</p>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
