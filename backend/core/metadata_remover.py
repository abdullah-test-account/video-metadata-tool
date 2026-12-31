"""Translating selected field ids into concrete removal actions.

A removal request names fields the user saw. Each field is mapped to the
strongest available action: clearing its canonical key everywhere it is
stored, clearing a per-stream tag, or clearing the specific tag by name.
Fields with no possible action are reported as unmappable so the caller
can surface them honestly instead of silently dropping the request.
"""
from __future__ import annotations

import re

from core.file_validator import ValidationError
from core.tag_definitions import normalise

_STREAM_TAG_KEYS = {"title", "name", "language", "creation_time", "encoder"}


def plan_removals(fields: list[dict], removal_ids: list[str]) -> dict:
    by_id = {f["id"]: f for f in fields}
    canonical: set[str] = set()
    stream_actions: list[tuple[int, str]] = []
    generic_exiftool: list[str] = []
    generic_ffmpeg: list[str] = []
    unmappable: list[dict] = []

    for fid in removal_ids:
        field = by_id.get(fid)
        if field is None:
            raise ValidationError(f"Unknown metadata field '{fid}'. Inspect the file again.")
        if not field["removable"]:
            raise ValidationError(
                f"'{field['label']}' is {field['kind']} metadata and cannot be removed."
            )
        tag = field["key"].split(":")[-1]
        n = normalise(tag)

        stream_match = re.match(r"ffprobe:stream:(\d+):(.+)$", fid)
        if stream_match and stream_match.group(2) in _STREAM_TAG_KEYS:
            key = stream_match.group(2)
            stream_actions.append((int(stream_match.group(1)), key))
            if key in ("title", "name"):
                other = "name" if key == "title" else "title"
                stream_actions.append((int(stream_match.group(1)), other))
            continue

        track_name = re.fullmatch(r"track(\d+)name", n)
        if track_name:
            index = int(track_name.group(1)) - 1
            stream_actions += [(index, "title"), (index, "name")]
            continue
        if n in ("trackname", "streamname"):
            # No stream index known: clear stream titles on every stream.
            for i in range(8):
                stream_actions += [(i, "title"), (i, "name")]
            continue

        if field.get("edit_key"):
            canonical.add(field["edit_key"])
            continue

        # Removable but not canonical (e.g. a camera serial number):
        # try clearing it by its own tag name with both tools.
        if field["source"] == "exiftool" and re.fullmatch(r"[A-Za-z0-9_]+", tag):
            generic_exiftool.append(tag)
            generic_ffmpeg.append(tag.lower())
        elif field["source"] == "ffprobe" and re.fullmatch(r"[A-Za-z0-9_\-]+", tag):
            generic_ffmpeg.append(tag.lower())
            generic_exiftool.append(tag)
        else:
            unmappable.append(field)

    return {
        "canonical": canonical,
        "stream_actions": sorted(set(stream_actions)),
        "generic_exiftool": sorted(set(generic_exiftool)),
        "generic_ffmpeg": sorted(set(generic_ffmpeg)),
        "unmappable": unmappable,
    }
