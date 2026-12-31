"""Metadata extraction: merge ExifTool and ffprobe into one field list.

No field is hidden: anything either tool reports becomes a field, unknown
tags land in the "Other" category, and the complete raw output of both
tools is returned alongside the categorised fields.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from utils.paths import find_exiftool, find_ffprobe, log
from utils.process import ToolError, run_capture
from core.file_validator import ValidationError
from core.tag_definitions import (
    EDITABLE_BY_EXT, EXIFTOOL_WRITABLE_EXTS, READONLY_TAGS, REMOVABLE_PATTERNS,
    TECHNICAL_TAGS, canonical_for, categorise, humanise, normalise,
)


def _stringify(value) -> str:
    if isinstance(value, list):
        return ", ".join(_stringify(v) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{k}={_stringify(v)}" for k, v in value.items())
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def run_ffprobe(path: Path) -> dict:
    ffprobe = find_ffprobe()
    if not ffprobe:
        raise ToolError("ffprobe was not found. Run SETUP.bat to install the tools.")
    proc = run_capture([
        ffprobe, "-v", "error", "-show_format", "-show_streams",
        "-show_chapters", "-of", "json", str(path),
    ], timeout=120)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise ValidationError(
            "This file could not be read as a video. It may be corrupted "
            "or use an unsupported codec/container."
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValidationError("This file could not be read as a video.") from exc
    if not data.get("streams"):
        raise ValidationError(
            "No audio or video streams were found in this file. "
            "It may be corrupted or not a real video."
        )
    return data


def run_exiftool(path: Path) -> tuple[dict, str | None]:
    exiftool = find_exiftool()
    if not exiftool:
        return {}, "ExifTool was not found, so only ffprobe metadata is shown. Run SETUP.bat."
    proc = run_capture([
        exiftool, "-json", "-G", "-a", "-s", str(path),
    ], timeout=120)
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}, "ExifTool could not read this file; showing ffprobe metadata only."
    try:
        data = json.loads(proc.stdout)
        return (data[0] if data else {}), None
    except (json.JSONDecodeError, IndexError):
        return {}, "ExifTool returned unreadable output; showing ffprobe metadata only."


# Tags whose value is a derived/composite rendering: removable (via the
# underlying tag) but not directly editable as text.
_NON_EDITABLE_CANON_TAGS = {
    "locationinformation", "gpsposition", "gpslatitude", "gpslongitude",
    "gpsaltitude", "xmptoolkit", "writingapp", "muxingapp",
    "softwareversion", "modifydate", "userdataaut", "trackcreatedate", "trackmodifydate",
    "mediacreatedate", "mediamodifydate",
}


def _classify(tag: str, ext: str, stream_index: int | None) -> dict:
    """editable / removable / kind / edit_key for one tag."""
    n = normalise(tag)
    canon = canonical_for(tag)
    if stream_index is not None and canon in ("title", "album", "genre",
                                               "description", "comment",
                                               "copyright", "publisher",
                                               "keywords", "author", "artist",
                                               "album_artist", "composer",
                                               "make", "model", "location"):
        canon = None  # per-stream tag, not the container field
    if n in TECHNICAL_TAGS:
        return {"editable": False, "removable": False,
                "kind": "technical", "edit_key": None}
    if n in READONLY_TAGS:
        return {"editable": False, "removable": False,
                "kind": "readonly", "edit_key": None}

    editable = (
        canon is not None
        and canon in EDITABLE_BY_EXT.get(ext, set())
        and n not in _NON_EDITABLE_CANON_TAGS
        and stream_index is None
    )
    if canon == "software" and n == "encoder" and ext not in EXIFTOOL_WRITABLE_EXTS:
        editable = False  # muxer stamps its own encoder (MKV/WEBM/AVI)
    if canon == "software" and n == "software" and ext == ".avi":
        editable = False  # RIFF Software is overwritten by the muxer

    removable = (
        canon is not None
        or n in ("language", "name", "trackname", "streamname")
        or bool(re.fullmatch(r"track\d+name", n))
        or any(p in n for p in REMOVABLE_PATTERNS)
    )
    kind = "editable" if editable else "removable" if removable else "readonly"
    return {"editable": editable, "removable": removable,
            "kind": kind, "edit_key": canon}


def _field(fid: str, key: str, label: str, value, category: str,
           source: str, cls: dict) -> dict:
    return {
        "id": fid, "key": key, "label": label, "value": _stringify(value),
        "category": category, "source": source,
        "editable": cls["editable"], "removable": cls["removable"],
        "edit_key": cls["edit_key"], "kind": cls["kind"],
    }


def _summary(probe: dict) -> dict:
    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    fmt = probe.get("format", {})

    def as_int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    frame_rate = None
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or ""
    if "/" in str(rate):
        num, _, den = str(rate).partition("/")
        try:
            if float(den):
                frame_rate = round(float(num) / float(den), 3)
        except ValueError:
            pass
    resolution = None
    if video.get("width") and video.get("height"):
        resolution = f"{video['width']}x{video['height']}"
    return {
        "video_codec": video.get("codec_name"),
        "resolution": resolution,
        "frame_rate": frame_rate,
        "video_bitrate": as_int(video.get("bit_rate")),
        "pixel_format": video.get("pix_fmt"),
        "color_space": video.get("color_space") or video.get("color_transfer"),
        "audio_codec": audio.get("codec_name"),
        "sample_rate": as_int(audio.get("sample_rate")),
        "channels": as_int(audio.get("channels")),
        "audio_bitrate": as_int(audio.get("bit_rate")),
        "stream_count": len(streams),
        "_duration": float(fmt["duration"]) if fmt.get("duration") else None,
        "_format_name": fmt.get("format_long_name") or fmt.get("format_name"),
    }


def inspect_file(path: Path, original_name: str) -> dict:
    """Full inspection of a local video file. Raises ValidationError if unreadable."""
    ext = path.suffix.lower()
    probe = run_ffprobe(path)
    exif, warning = run_exiftool(path)
    warnings = [warning] if warning else []
    summary = _summary(probe)
    duration = summary.pop("_duration")
    format_name = summary.pop("_format_name")
    if not any(s.get("codec_type") == "audio" for s in probe["streams"]):
        warnings.append("This video has no audio stream.")
    if not any(s.get("codec_type") == "video" for s in probe["streams"]):
        warnings.append("This file has no video stream.")

    fields: list[dict] = []
    seen_ids: dict[str, int] = {}

    def unique(fid: str) -> str:
        seen_ids[fid] = seen_ids.get(fid, 0) + 1
        return fid if seen_ids[fid] == 1 else f"{fid}#{seen_ids[fid]}"

    size = path.stat().st_size
    readonly = {"editable": False, "removable": False,
                "kind": "readonly", "edit_key": None}
    fields.append(_field("file:name", "name", "File Name", original_name,
                         "General", "file", readonly))
    fields.append(_field("file:format", "format", "File Format",
                         format_name or ext.lstrip(".").upper(),
                         "General", "file",
                         {**readonly, "kind": "technical"}))
    fields.append(_field("file:size", "size", "File Size", f"{size} bytes",
                         "General", "file", readonly))
    if duration is not None:
        fields.append(_field("file:duration", "duration", "Duration",
                             f"{duration:.2f} s", "General", "file",
                             {**readonly, "kind": "technical"}))

    # ---- ExifTool fields (group:tag) ----
    for full_key, value in exif.items():
        if full_key == "SourceFile":
            continue  # internal temp path; file:name already covers it
        group, _, tag = full_key.partition(":")
        if not tag:
            group, tag = "", full_key
        cls = _classify(tag, ext, None)
        fields.append(_field(
            unique(f"exiftool:{full_key}"), full_key, humanise(tag), value,
            categorise(tag, group), "exiftool", cls,
        ))

    # ---- ffprobe format fields + tags ----
    fmt = probe.get("format", {})
    for key, value in fmt.items():
        if key in ("filename", "tags"):
            continue
        cls = _classify(key, ext, None)
        if cls["kind"] == "readonly":
            cls = {**cls, "kind": "technical"}
        fields.append(_field(
            unique(f"ffprobe:format:{key}"), key, humanise(key), value,
            categorise(key, "format"), "ffprobe", cls,
        ))
    for key, value in (fmt.get("tags") or {}).items():
        cls = _classify(key, ext, None)
        fields.append(_field(
            unique(f"ffprobe:format:{key}"), key, humanise(key), value,
            categorise(key, "format"), "ffprobe", cls,
        ))

    # ---- ffprobe stream fields + tags ----
    for stream in probe.get("streams", []):
        idx = stream.get("index", 0)
        stype = stream.get("codec_type")
        for key, value in stream.items():
            if key in ("tags", "disposition"):
                continue
            cls = {"editable": False, "removable": False,
                   "kind": "technical", "edit_key": None}
            fields.append(_field(
                unique(f"ffprobe:stream:{idx}:{key}"), key,
                f"Stream {idx} {humanise(key)}", value,
                categorise(key, "stream", stype), "ffprobe", cls,
            ))
        for key, value in (stream.get("tags") or {}).items():
            cls = _classify(key, ext, idx)
            fields.append(_field(
                unique(f"ffprobe:stream:{idx}:{key}"), key,
                f"Stream {idx} {humanise(key)}", value,
                categorise(key, "stream", stype), "ffprobe", cls,
            ))
        for key, value in (stream.get("disposition") or {}).items():
            fields.append(_field(
                unique(f"ffprobe:stream:{idx}:disposition:{key}"),
                f"disposition:{key}", f"Stream {idx} Disposition {humanise(key)}",
                value, "Container & Streams", "ffprobe",
                {"editable": False, "removable": False,
                 "kind": "technical", "edit_key": None},
            ))

    log.info("inspected %s: %d fields, duration=%s", original_name, len(fields), duration)
    return {
        "file": {
            "name": original_name,
            "extension": ext,
            "format": format_name or ext.lstrip(".").upper(),
            "size_bytes": size,
            "duration_seconds": duration,
        },
        "summary": summary,
        "fields": fields,
        "raw": {"exiftool": exif, "ffprobe": probe},
        "warnings": warnings,
    }


def canonical_values(fields: list[dict]) -> dict[str, str]:
    """First meaningful value per canonical key (for verification/comparison)."""
    from core.tag_definitions import ZERO_DATE

    values: dict[str, str] = {}
    # Prefer editable renderings (e.g. ffprobe `location`, MKV `SOFTWARE`)
    # over derived/muxer ones (LocationInformation, ENCODER=Lavf...).
    for f in sorted(fields, key=lambda x: not x["editable"]):
        key = f.get("edit_key")
        if not key or key in values:
            continue
        if f["value"].strip() in ("", ZERO_DATE):
            continue
        values[key] = f["value"]
    return values
