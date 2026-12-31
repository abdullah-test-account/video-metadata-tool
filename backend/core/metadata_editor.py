"""Building and applying metadata edits with ExifTool and FFmpeg.

ExifTool is used for direct in-place tag editing on MP4/MOV/M4V (no remux,
no re-encode). FFmpeg `-metadata` arguments are used when a container must
be remuxed anyway (MKV/WEBM/AVI, remove-all, location edits on MP4/MOV).
"""
from __future__ import annotations

from pathlib import Path

from core.file_validator import location_iso6709, parse_date, parse_location
from core.tag_definitions import EXIFTOOL_TAGS, FFMPEG_KEYS
from utils.paths import find_exiftool, log
from utils.process import ToolError, run_capture


def exiftool_edit_args(edits: dict[str, str]) -> list[str]:
    """ExifTool `-Tag=value` args. Location edits are NOT included: ExifTool
    GPS writes do not update QuickTime LocationInformation, so location is
    routed through FFmpeg by the processor."""
    args: list[str] = []
    for key, value in edits.items():
        if key == "location":
            continue
        if key == "date":
            dt = parse_date(value)
            stamp = dt.strftime("%Y:%m:%d %H:%M:%S")
            for tag in ("CreateDate", "ModifyDate", "TrackCreateDate",
                        "TrackModifyDate", "MediaCreateDate", "MediaModifyDate"):
                args.append(f"-{tag}={stamp}")
            args.append(f"-ContentCreateDate={dt.strftime('%Y:%m:%d')}")
            continue
        for tag in EXIFTOOL_TAGS.get(key, []):
            args.append(f"-{tag}={value}")
    return args


def exiftool_removal_args(canonical_keys: set[str],
                          generic_tags: list[str]) -> list[str]:
    args: list[str] = []
    for key in sorted(canonical_keys):
        for tag in EXIFTOOL_TAGS.get(key, []):
            args.append(f"-{tag}=")
    for tag in generic_tags:
        args.append(f"-{tag}=")
    return args


def apply_exiftool(path: Path, args: list[str]) -> None:
    if not args:
        return
    exiftool = find_exiftool()
    if not exiftool:
        raise ToolError("ExifTool was not found. Run SETUP.bat to install the tools.")
    proc = run_capture(
        [exiftool, "-overwrite_original", "-m", *args, str(path)], timeout=600)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ToolError(
            "ExifTool could not update this file"
            + (f": {detail[-1]}" if detail else ".")
        )
    log.info("exiftool applied %d args to %s", len(args), path.name)


def ffmpeg_metadata_args(edits: dict[str, str],
                         removal_keys: set[str],
                         generic_keys: list[str]) -> list[str]:
    """FFmpeg `-metadata key=value` / `-metadata key=` arguments."""
    args: list[str] = []
    for key, value in edits.items():
        if key == "date":
            dt = parse_date(value)
            args += ["-metadata", f"date={dt.strftime('%Y-%m-%d')}"]
            args += ["-metadata",
                     f"creation_time={dt.strftime('%Y-%m-%dT%H:%M:%SZ')}"]
        elif key == "location":
            lat, lon = parse_location(value)
            args += ["-metadata", f"location={location_iso6709(lat, lon)}"]
        else:
            for ffmpeg_key in FFMPEG_KEYS.get(key, [key]):
                args += ["-metadata", f"{ffmpeg_key}={value}"]
    for key in sorted(removal_keys):
        if key in edits:
            continue
        for ffmpeg_key in FFMPEG_KEYS.get(key, [key]):
            args += ["-metadata", f"{ffmpeg_key}="]
        if key == "location":
            args += ["-metadata", "location-eng="]
    for key in generic_keys:
        args += ["-metadata", f"{key}="]
    return args


def ffmpeg_stream_args(stream_actions: list[tuple[int, str]]) -> list[str]:
    args: list[str] = []
    for index, key in stream_actions:
        value = "und" if key == "language" else ""
        args += [f"-metadata:s:{index}", f"{key}={value}"]
    return args
