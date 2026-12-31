"""Input validation: file types, edit values, output names, disk space."""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from core.tag_definitions import CANONICAL_KEYS

SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"}
MAX_VALUE_LENGTH = 2000


class ValidationError(ValueError):
    """User-facing validation problem (HTTP 400)."""


def validate_extension(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext or filename}'. "
            "Supported formats: MP4, MOV, MKV, AVI, M4V, WEBM."
        )
    return ext


def sanitise_output_filename(name: str | None, original_stem: str,
                             ext: str, suffix: str) -> str:
    """Basename only, forced extension, no path traversal or illegal chars."""
    if name and name.strip():
        base = Path(name.strip()).name  # strips any directories
        stem = Path(base).stem
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .")
        if not stem:
            raise ValidationError("Output filename is not valid.")
    else:
        stem = f"{original_stem}{suffix}"
    return f"{stem}{ext}"


def unique_output_path(directory: Path, filename: str) -> Path:
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    stem, ext = Path(filename).stem, Path(filename).suffix
    for i in range(1, 10000):
        candidate = directory / f"{stem} ({i}){ext}"
        if not candidate.exists():
            return candidate
    raise ValidationError("Could not find a free output filename.")


def check_disk_space(directory: Path, input_size: int) -> None:
    try:
        free = shutil.disk_usage(directory).free
    except OSError:
        return
    needed = input_size + max(10 * 1024 * 1024, input_size // 20)
    if free < needed:
        raise ValidationError(
            f"Not enough free disk space: need about {needed // (1024*1024)} MB, "
            f"only {free // (1024*1024)} MB available."
        )


# ---------------------------------------------------------------- dates
_DATE_FORMATS = [
    "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d %H:%M:%S",
    "%Y:%m:%d %H:%M:%S", "%Y-%m-%d", "%Y:%m:%d", "%Y",
]


def parse_date(value: str) -> datetime:
    text = value.strip().replace("Z", "").strip()
    # Drop a trailing timezone offset such as +00:00 / -05:00.
    text = re.sub(r"([+-]\d{2}:?\d{2})$", "", text).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValidationError(
        f"Invalid date '{value}'. Use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS."
    )


# ------------------------------------------------------------- location
_ISO6709 = re.compile(
    r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)(?:[+-]\d+(?:\.\d+)?)?/?$"
)
_DECIMAL_PAIR = re.compile(
    r"^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$"
)
_DMS = re.compile(
    r"""(\d+(?:\.\d+)?)\s*deg\s*(\d+(?:\.\d+)?)'\s*(\d+(?:\.\d+)?)"\s*([NSEW])""",
    re.IGNORECASE,
)


def parse_location(value: str) -> tuple[float, float]:
    """Accept ISO 6709 (+51.5074-000.1278/), 'lat, lon', or DMS pairs."""
    text = value.strip()
    m = _ISO6709.match(text) or _DECIMAL_PAIR.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
    else:
        parts = _DMS.findall(text)
        if len(parts) != 2:
            raise ValidationError(
                f"Invalid location '{value}'. Use 'latitude, longitude' "
                "(e.g. 51.5074, -0.1278) or ISO 6709 (+51.5074-000.1278/)."
            )
        coords = []
        for deg, minutes, seconds, hemi in parts:
            coord = float(deg) + float(minutes) / 60 + float(seconds) / 3600
            if hemi.upper() in ("S", "W"):
                coord = -coord
            coords.append(coord)
        lat, lon = coords
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValidationError(
            f"Location out of range: latitude {lat}, longitude {lon}."
        )
    return lat, lon


def location_iso6709(lat: float, lon: float) -> str:
    return f"{lat:+.6f}{lon:+.6f}/"


# ---------------------------------------------------------------- edits
def validate_edits(edits: dict) -> dict[str, str]:
    if not isinstance(edits, dict):
        raise ValidationError("Edits must be an object of field -> value.")
    clean: dict[str, str] = {}
    for key, value in edits.items():
        if key not in CANONICAL_KEYS:
            raise ValidationError(
                f"'{key}' is not an editable metadata field. "
                f"Editable fields: {', '.join(CANONICAL_KEYS)}."
            )
        if not isinstance(value, str):
            raise ValidationError(f"Value for '{key}' must be text.")
        if len(value) > MAX_VALUE_LENGTH:
            raise ValidationError(
                f"Value for '{key}' is too long (max {MAX_VALUE_LENGTH} characters)."
            )
        if any(ord(c) < 32 and c not in "\t\n" for c in value):
            raise ValidationError(f"Value for '{key}' contains control characters.")
        value = value.strip()
        if not value:
            raise ValidationError(
                f"Value for '{key}' is empty. To clear a field, select it for removal."
            )
        if key == "date":
            parse_date(value)
        elif key == "location":
            parse_location(value)
        clean[key] = value
    return clean
