"""Video processing: edit/remove metadata without ever re-encoding.

Strategies (all stream-copy; video/audio data is never re-encoded):
1. Remove-all: FFmpeg remux with all container/stream/chapter metadata
   dropped. For MP4/MOV/M4V, ExifTool `-all=` runs afterwards to also
   remove the encoder tag and QuickTime keys the muxer re-adds (verified:
   result still decodes, codec/resolution/duration preserved).
2. Individual edits/removals on MP4/MOV/M4V: chunked file copy + direct
   ExifTool tag editing, verified afterwards; falls back to (3) if any
   target did not take.
3. FFmpeg preserve-remux: copy streams + existing metadata, apply edits
   and clear removals via `-metadata`. On MP4/MOV, ExifTool then repairs
   tags FFmpeg drops while muxing (notably `author`).

Location edits always route through FFmpeg: ExifTool GPS writes do not
update QuickTime LocationInformation, FFmpeg `-metadata location=` does.
"""
from __future__ import annotations

import shutil
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from core.file_validator import (
    ValidationError, check_disk_space, parse_date, parse_location,
    sanitise_output_filename, unique_output_path, validate_edits,
)
from core.metadata_editor import (
    apply_exiftool, exiftool_edit_args, exiftool_removal_args,
    ffmpeg_metadata_args, ffmpeg_stream_args,
)
from core.metadata_reader import canonical_values, inspect_file
from core.metadata_remover import plan_removals
from core.tag_definitions import (
    CANONICAL_LABELS, EDITABLE_BY_EXT, EXIFTOOL_WRITABLE_EXTS, ZERO_DATE,
    normalise,
)
from utils.paths import OUTPUT_DIR, TEMP_DIR, find_ffmpeg, log
from utils.process import ToolError, run_ffmpeg

ProgressCb = Callable[[str, int, str], None]


def validate_request(ext: str, fields: list[dict], edits: dict,
                     removal_ids: list[str], remove_all: bool) -> tuple[dict, dict]:
    """Immediate (pre-job) validation. Returns (clean_edits, removal_plan)."""
    clean_edits = validate_edits(edits or {})
    editable = EDITABLE_BY_EXT.get(ext, set())
    for key in clean_edits:
        if key not in editable:
            raise ValidationError(
                f"'{CANONICAL_LABELS.get(key, key)}' cannot be written to "
                f"{ext.lstrip('.').upper()} files with the available tools."
            )
    plan = plan_removals(fields, removal_ids or [])
    overlap = set(clean_edits) & plan["canonical"]
    if overlap:
        raise ValidationError(
            f"Fields cannot be both edited and removed: {', '.join(sorted(overlap))}."
        )
    if not remove_all and not clean_edits and not removal_ids:
        raise ValidationError(
            "Nothing to do: edit a field, select fields to remove, "
            "or choose remove-all."
        )
    return clean_edits, plan


# ------------------------------------------------------------------ utils
def _copy_with_progress(src: Path, dst: Path,
                        on_progress: Callable[[float], None]) -> None:
    total = src.stat().st_size
    done = 0
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        while True:
            chunk = fin.read(4 * 1024 * 1024)
            if not chunk:
                break
            fout.write(chunk)
            done += len(chunk)
            on_progress(done / total if total else 1.0)


def _ffmpeg_remux(src: Path, dst: Path, metadata_args: list[str],
                  duration: float | None,
                  on_progress: Callable[[float], None],
                  notes: list[str]) -> None:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ToolError("FFmpeg was not found. Run SETUP.bat to install the tools.")
    base = [ffmpeg, "-y", "-i", str(src)]
    tail = ["-c", "copy", *metadata_args, str(dst)]
    try:
        run_ffmpeg([*base, "-map", "0", *tail], duration, on_progress)
    except ToolError:
        # Some files carry data/attachment streams that cannot be copied
        # into the same container; retry with audio/video/subtitles only.
        log.warning("ffmpeg -map 0 failed for %s; retrying v/a/s only", src.name)
        if dst.exists():
            dst.unlink()
        run_ffmpeg([*base, "-map", "0:v?", "-map", "0:a?", "-map", "0:s?",
                    *tail], duration, on_progress)
        notes.append(
            "Data/attachment streams could not be copied and were dropped; "
            "video, audio and subtitle streams were preserved."
        )


def _value_matches(key: str, expected: str, actual: str) -> bool:
    if key == "date":
        try:
            want, got = parse_date(expected), parse_date(
                actual.replace(":", "-", 2) if actual[4:5] == ":" else actual)
            return (want.year, want.month, want.day) == (got.year, got.month, got.day)
        except (ValidationError, IndexError):
            return expected in actual
    if key == "location":
        try:
            want = parse_location(expected)
            got = parse_location(actual)
            return abs(want[0] - got[0]) < 0.01 and abs(want[1] - got[1]) < 0.01
        except ValidationError:
            return False
    return expected.strip().lower() in actual.strip().lower()


def _edit_took(key: str, expected: str, fields: list[dict]) -> bool:
    return any(
        f.get("edit_key") == key and _value_matches(key, expected, f["value"])
        for f in fields
    )


def _removal_took(key: str, fields: list[dict]) -> bool:
    for f in fields:
        if f.get("edit_key") != key:
            continue
        if normalise(f["key"].split(":")[-1]) == "xmptoolkit":
            continue  # ExifTool's own stamp, not user metadata
        if f["value"].strip() not in ("", ZERO_DATE):
            return False
    return True


def _targets_ok(edits: dict, plan: dict, fields: list[dict]) -> bool:
    return (
        all(_edit_took(k, v, fields) for k, v in edits.items())
        and all(_removal_took(k, fields) for k in plan["canonical"])
    )


# ------------------------------------------------------------- comparison
_VOLATILE_IDS = {"file:name", "file:size"}
_VOLATILE_TAGS = {"filemodifydate", "fileaccessdate", "fileinodechangedate",
                  "directory", "filepermissions", "mediadataoffset",
                  "mediadatasize", "filesize", "filename", "exiftoolversion"}


def _representatives(fields: list[dict]) -> dict[str, dict]:
    reps: dict[str, dict] = {}
    for f in sorted(fields, key=lambda x: (not x["editable"], x["id"])):
        if f["id"] in _VOLATILE_IDS:
            continue
        if normalise(f["key"].split(":")[-1]) in _VOLATILE_TAGS:
            continue
        key = f.get("edit_key") or f["id"]
        if key not in reps:
            reps[key] = f
    return reps


def build_comparison(original: list[dict], processed: list[dict],
                     edits: dict, plan: dict, remove_all: bool) -> list[dict]:
    orig, proc = _representatives(original), _representatives(processed)
    comparison = []
    for key in sorted(set(orig) | set(proc)):
        o, p = orig.get(key), proc.get(key)
        ref = o or p
        o_val = o["value"] if o and o["value"].strip() != ZERO_DATE else None
        p_val = p["value"] if p and p["value"].strip() != ZERO_DATE else None
        requested_removal = remove_all or key in plan["canonical"]
        if o_val is None and p_val is None:
            continue  # absent/zeroed on both sides: nothing to compare
        tag = normalise(ref["key"].split(":")[-1])
        if tag in ("language", "medialanguagecode", "tracklanguage") \
                and (p_val or "").strip().lower() in ("und", "undefined"):
            status = "technical"  # undefined stream language is not user metadata
        elif ref["kind"] == "technical":
            status = "technical"
        elif o_val is not None and p_val is None:
            status = "removed"
        elif o_val is None and p_val is not None:
            status = "added"
        elif key in edits and p_val is not None and _value_matches(key, edits[key], p_val):
            status = "edited"
        elif o_val == p_val:
            if requested_removal and ref["removable"] and key not in edits:
                status = "remaining"
            elif ref["kind"] in ("editable", "removable"):
                status = "preserved"
            else:
                status = "unchanged"
        elif requested_removal and key not in edits:
            status = "remaining"
        else:
            status = "edited"
        comparison.append({
            "key": key,
            "label": CANONICAL_LABELS.get(key, ref["label"]),
            "original": o_val,
            "processed": p_val,
            "status": status,
        })
    order = {"removed": 0, "edited": 1, "remaining": 2, "added": 3,
             "preserved": 4, "unchanged": 5, "technical": 6}
    comparison.sort(key=lambda c: (order[c["status"]], c["label"].lower()))
    return comparison


def _remaining_removable(processed: list[dict], edits: dict, plan: dict,
                         remove_all: bool, original: list[dict]) -> list[dict]:
    remaining: dict[str, dict] = {}
    if remove_all:
        candidates = [f for f in processed if f["removable"]]
    else:
        wanted_ids = set()
        orig_by_id = {f["id"]: f for f in original}
        candidates = []
        for f in processed:
            if f.get("edit_key") in plan["canonical"]:
                candidates.append(f)
        for fid, of in orig_by_id.items():
            if of.get("edit_key") in plan["canonical"]:
                wanted_ids.add(fid)
        candidates += [f for f in processed if f["id"] in wanted_ids]
    for f in candidates:
        key = f.get("edit_key") or f["id"]
        if key in edits or key in remaining:
            continue
        if f["value"].strip() in ("", ZERO_DATE):
            continue
        if normalise(f["key"].split(":")[-1]) in (
                "language", "medialanguagecode", "tracklanguage") \
                and f["value"].strip().lower() in ("und", "undefined"):
            continue
        if normalise(f["key"].split(":")[-1]) == "xmptoolkit":
            continue
        remaining[key] = {
            "key": key,
            "label": CANONICAL_LABELS.get(key, f["label"]),
            "value": f["value"],
        }
    return sorted(remaining.values(), key=lambda r: r["label"].lower())


# --------------------------------------------------------------- pipeline
def process_video(input_path: Path, original_name: str, original: dict,
                  edits: dict, removal_ids: list[str], remove_all: bool,
                  output_filename: str | None,
                  progress: ProgressCb) -> dict:
    started = time.monotonic()
    ext = input_path.suffix.lower()
    fields = original["fields"]
    duration = original["file"]["duration_seconds"]
    stream_count = original["summary"]["stream_count"]
    clean_edits, plan = validate_request(ext, fields, edits, removal_ids, remove_all)
    plan["stream_actions"] = [
        (i, k) for i, k in plan["stream_actions"] if i < stream_count
    ]
    check_disk_space(OUTPUT_DIR, input_path.stat().st_size)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    suffix = "_cleaned" if remove_all else "_edited"
    out_name = sanitise_output_filename(
        output_filename, Path(original_name).stem, ext, suffix)
    output_path = unique_output_path(OUTPUT_DIR, out_name)
    work = TEMP_DIR / f"work-{uuid.uuid4().hex}{ext}"
    work2 = TEMP_DIR / f"work2-{uuid.uuid4().hex}{ext}"
    notes: list[str] = []
    for f in plan["unmappable"]:
        notes.append(f"'{f['label']}' could not be mapped to a removal "
                     "action and was left unchanged.")
    strategy = ""

    def stage(name: str, lo: int, hi: int, message: str) -> Callable[[float], None]:
        progress(name, lo, message)
        return lambda frac: progress(name, int(lo + (hi - lo) * frac), message)

    try:
        if remove_all:
            strategy = _remove_all(
                input_path, work, work2, ext, clean_edits, duration,
                stage, notes)
        elif ext in EXIFTOOL_WRITABLE_EXTS and "location" not in clean_edits \
                and not plan["stream_actions"] \
                and not (ext == ".mov" and ("author" in clean_edits
                                            or "author" in plan["canonical"])):
            strategy = _exiftool_direct(
                input_path, work, clean_edits, plan, stage)
            progress("verifying", 80, "Verifying the result…")
            check = inspect_file(work, out_name)
            if not _targets_ok(clean_edits, plan, check["fields"]):
                notes.append(
                    "Direct ExifTool editing did not apply every change, "
                    "so the file was remuxed with FFmpeg instead.")
                work.unlink(missing_ok=True)
                strategy = _ffmpeg_preserve(
                    input_path, work, work2, ext, clean_edits, plan,
                    original, duration, stage, notes)
        else:
            strategy = _ffmpeg_preserve(
                input_path, work, work2, ext, clean_edits, plan,
                original, duration, stage, notes)

        progress("verifying", 88, "Re-inspecting the processed video…")
        processed = inspect_file(work, out_name)
        shutil.move(str(work), str(output_path))
    except Exception:
        work.unlink(missing_ok=True)
        work2.unlink(missing_ok=True)
        raise

    progress("verifying", 96, "Comparing metadata before and after…")
    comparison = build_comparison(fields, processed["fields"], clean_edits,
                                  plan, remove_all)
    remaining = _remaining_removable(processed["fields"], clean_edits, plan,
                                     remove_all, fields)

    # Honest notes about anything that did not do what was asked.
    for key, value in clean_edits.items():
        if not _edit_took(key, value, processed["fields"]):
            notes.append(
                f"The '{CANONICAL_LABELS.get(key, key)}' edit could not be "
                f"verified in the output for {ext.lstrip('.').upper()} files.")
    if not remove_all:
        for key in sorted(plan["canonical"]):
            if not _removal_took(key, processed["fields"]):
                notes.append(
                    f"'{CANONICAL_LABELS.get(key, key)}' could not be fully "
                    "removed from this format and remains in the output.")
    if remove_all and remaining:
        names = ", ".join(r["label"] for r in remaining)
        notes.append(
            f"These fields remain because the container/muxer rewrites them "
            f"and they cannot be removed with FFmpeg/ExifTool: {names}.")
    orig_canon = canonical_values(fields)
    proc_canon = canonical_values(processed["fields"])
    if not remove_all:
        for key in sorted(set(orig_canon) - set(proc_canon)
                          - plan["canonical"] - set(clean_edits)):
            notes.append(
                f"'{CANONICAL_LABELS.get(key, key)}' was present in the "
                "original but is not stored by this container when remuxed, "
                "so it is absent from the output.")
    proc_duration = processed["file"]["duration_seconds"] or 0.0
    if duration and abs(proc_duration - duration) > 1.0:
        notes.append(
            f"Duration changed from {duration:.2f}s to {proc_duration:.2f}s.")

    progress("done", 100, "Processing complete.")
    return {
        "output": {
            "filename": output_path.name,
            "size_bytes": output_path.stat().st_size,
        },
        "strategy": strategy,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "comparison": comparison,
        "remaining_removable": remaining,
        "verification": {
            "readable": True,
            "video_codec_preserved":
                processed["summary"]["video_codec"] == original["summary"]["video_codec"],
            "resolution_preserved":
                processed["summary"]["resolution"] == original["summary"]["resolution"],
            "duration_seconds": proc_duration,
            "stream_count": processed["summary"]["stream_count"],
            "notes": notes,
        },
        "_output_path": str(output_path),
    }


def _remove_all(src: Path, work: Path, work2: Path, ext: str, edits: dict,
                duration: float | None, stage, notes: list[str]) -> str:
    clear_args = ["-map_metadata", "-1", "-map_chapters", "-1",
                  "-map_metadata:s", "-1", "-metadata:s", "language=und"]
    if ext not in EXIFTOOL_WRITABLE_EXTS:
        # MKV/WEBM/AVI: apply any edits in the same remux.
        args = clear_args + ffmpeg_metadata_args(edits, set(), [])
        _ffmpeg_remux(src, work, args, duration,
                      stage("removing", 5, 80,
                            "Remuxing without metadata (stream copy)…"), notes)
        return ("FFmpeg stream-copy remux with all container, stream and "
                "chapter metadata dropped; no re-encoding.")

    _ffmpeg_remux(src, work, clear_args, duration,
                  stage("removing", 5, 55,
                        "Remuxing without metadata (stream copy)…"), notes)
    stage("removing", 55, 65, "Removing remaining QuickTime metadata…")(1.0)
    apply_exiftool(work, ["-all="])
    strategy = ("FFmpeg stream-copy remux dropping all metadata, then "
                "ExifTool -all= to remove muxer-written QuickTime tags; "
                "no re-encoding.")
    if not edits:
        return strategy
    if "location" in edits:
        # Location must go through FFmpeg; afterwards clear the encoder
        # and dates that remux re-stamps, then apply the other edits.
        _ffmpeg_remux(
            work, work2,
            ["-map_metadata", "0", "-map_chapters", "0"]
            + ffmpeg_metadata_args({"location": edits["location"]}, set(), []),
            duration, stage("editing", 65, 78, "Applying location edit…"), notes)
        shutil.move(str(work2), str(work))
        cleanup = ["-Encoder=", "-Software="]
        if "date" not in edits:
            cleanup += [f"-{t}=" for t in
                        ("CreateDate", "ModifyDate", "TrackCreateDate",
                         "TrackModifyDate", "MediaCreateDate",
                         "MediaModifyDate", "ContentCreateDate")]
        apply_exiftool(work, cleanup)
    rest = {k: v for k, v in edits.items() if k != "location"}
    if rest:
        stage("editing", 78, 85, "Applying metadata edits…")(1.0)
        apply_exiftool(work, exiftool_edit_args(rest))
    return strategy + " Requested edits were then applied."


def _exiftool_direct(src: Path, work: Path, edits: dict, plan: dict,
                     stage) -> str:
    _copy_with_progress(src, work, stage("copying", 5, 55, "Copying video…"))
    args = exiftool_edit_args(edits) + exiftool_removal_args(
        plan["canonical"], plan["generic_exiftool"])
    stage("editing", 55, 78, "Editing metadata with ExifTool…")(1.0)
    apply_exiftool(work, args)
    return ("Direct ExifTool tag editing on a copy of the file; "
            "video/audio streams untouched, no remux or re-encoding.")


def _ffmpeg_preserve(src: Path, work: Path, work2: Path, ext: str,
                     edits: dict, plan: dict, original: dict,
                     duration: float | None, stage, notes: list[str]) -> str:
    args = ["-map_metadata", "0", "-map_chapters", "0"]
    args += ffmpeg_metadata_args(edits, plan["canonical"],
                                 plan["generic_ffmpeg"])
    args += ffmpeg_stream_args(plan["stream_actions"])
    _ffmpeg_remux(src, work, args, duration,
                  stage("processing", 5, 70,
                        "Remuxing with stream copy (no re-encoding)…"), notes)
    strategy = ("FFmpeg stream-copy remux preserving existing metadata, "
                "with requested edits/removals applied; no re-encoding.")
    if ext in EXIFTOOL_WRITABLE_EXTS:
        # FFmpeg drops some tags while muxing MP4/MOV (notably author).
        # Re-apply edits/removals with ExifTool and restore any original
        # canonical values the remux lost that the user did not target.
        stage("editing", 70, 82, "Repairing tags with ExifTool…")(1.0)
        repair = exiftool_edit_args(
            {k: v for k, v in edits.items() if k != "location"})
        repair += exiftool_removal_args(
            plan["canonical"] - {"location"}, plan["generic_exiftool"])
        apply_exiftool(work, repair)
        after = inspect_file(work, src.name)
        after_canon = canonical_values(after["fields"])
        restore = {
            k: v for k, v in canonical_values(original["fields"]).items()
            if after_canon.get(k) != v and k not in edits
            and k not in plan["canonical"] and k not in ("location", "date",
                                                         "software")
        }
        # Only restore values ExifTool can write verbatim.
        restore = {k: v for k, v in restore.items()
                   if k in EDITABLE_BY_EXT.get(ext, set())}
        if restore:
            apply_exiftool(work, exiftool_edit_args(restore))
            notes.append(
                "Restored tags FFmpeg drops when muxing this format: "
                + ", ".join(sorted(restore)) + ".")
        strategy += " ExifTool then repaired tags FFmpeg drops when muxing."
    return strategy
