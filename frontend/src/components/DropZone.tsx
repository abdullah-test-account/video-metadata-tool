"use client";

import { useRef, useState } from "react";
import { formatBytes } from "@/services/api";

export const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"];

export default function DropZone({
  file,
  inspecting,
  onSelect,
  onClear,
}: {
  file: File | null;
  inspecting: boolean;
  onSelect: (file: File) => void;
  onClear: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);

  return (
    <section className="card" aria-label="Choose a video">
      <h2>1. Choose a video</h2>
      <p className="hint">
        MP4, MOV, MKV, AVI, M4V or WebM. The file is read by the local
        backend on this computer only — it is never uploaded anywhere.
      </p>
      <div
        className={`dropzone${drag ? " drag" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          const dropped = e.dataTransfer.files?.[0];
          if (dropped) onSelect(dropped);
        }}
      >
        <p className="big">Drag &amp; drop your video here</p>
        <p className="small">or</p>
        <button
          type="button"
          className="btn primary"
          onClick={() => inputRef.current?.click()}
          disabled={inspecting}
        >
          Browse for a video…
        </button>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_EXTENSIONS.join(",")}
          aria-label="Choose a video file"
          style={{ display: "none" }}
          onChange={(e) => {
            const picked = e.target.files?.[0];
            if (picked) onSelect(picked);
            e.target.value = "";
          }}
        />
      </div>
      {file && (
        <div className="selected-file">
          <div>
            <div className="name">{file.name}</div>
            <div className="meta">
              {formatBytes(file.size)}
              {inspecting ? " · inspecting metadata…" : ""}
            </div>
          </div>
          <button type="button" className="btn" onClick={onClear} disabled={inspecting}>
            Choose another video
          </button>
        </div>
      )}
      {inspecting && (
        <p aria-live="polite">
          <span className="spinner" aria-hidden="true" />
          Reading metadata with ExifTool and FFprobe…
        </p>
      )}
    </section>
  );
}
