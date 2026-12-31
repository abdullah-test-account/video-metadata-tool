"""Project paths, tool discovery and logging.

Everything is resolved relative to the project root (the parent of backend/),
so the app works wherever the repository was cloned and never depends on
globally installed project tools.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

TEMP_DIR = PROJECT_ROOT / "temp"
OUTPUT_DIR = PROJECT_ROOT / "output"
LOGS_DIR = PROJECT_ROOT / "logs"
CONFIG_DIR = PROJECT_ROOT / "config"
TOOLS_DIR = PROJECT_ROOT / "tools"


def ensure_runtime_dirs() -> None:
    for d in (TEMP_DIR, OUTPUT_DIR, LOGS_DIR, CONFIG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def setup_logging() -> logging.Logger:
    ensure_runtime_dirs()
    logger = logging.getLogger("video_metadata")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler = logging.FileHandler(LOGS_DIR / "backend.log", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(console)
    logger.propagate = False
    return logger


log = setup_logging()


def _first_existing(candidates: list[Path]) -> str | None:
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def find_exiftool() -> str | None:
    env = os.environ.get("EXIFTOOL_PATH")
    if env and Path(env).is_file():
        return env
    found = _first_existing([
        TOOLS_DIR / "exiftool" / "exiftool.exe",
        TOOLS_DIR / "exiftool" / "exiftool",
        TOOLS_DIR / "exiftool.exe",
        TOOLS_DIR / "exiftool",
    ])
    return found or shutil.which("exiftool")


def find_ffmpeg() -> str | None:
    env = os.environ.get("FFMPEG_PATH")
    if env and Path(env).is_file():
        return env
    found = _first_existing([
        TOOLS_DIR / "ffmpeg" / "bin" / "ffmpeg.exe",
        TOOLS_DIR / "ffmpeg" / "ffmpeg.exe",
        TOOLS_DIR / "ffmpeg" / "bin" / "ffmpeg",
        TOOLS_DIR / "ffmpeg" / "ffmpeg",
    ])
    return found or shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    env = os.environ.get("FFPROBE_PATH")
    if env and Path(env).is_file():
        return env
    found = _first_existing([
        TOOLS_DIR / "ffmpeg" / "bin" / "ffprobe.exe",
        TOOLS_DIR / "ffmpeg" / "ffprobe.exe",
        TOOLS_DIR / "ffmpeg" / "bin" / "ffprobe",
        TOOLS_DIR / "ffmpeg" / "ffprobe",
    ])
    if found:
        return found
    # ffprobe normally ships next to ffmpeg.
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        sibling = Path(ffmpeg).parent / ("ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


def _run_version(cmd: list[str]) -> str | None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (proc.stdout or proc.stderr or "").strip()
    return out.splitlines()[0].strip() if out else None


@lru_cache(maxsize=1)
def tool_status() -> dict:
    """Availability + version of the three external tools (cached per process)."""
    exiftool, ffmpeg, ffprobe = find_exiftool(), find_ffmpeg(), find_ffprobe()
    return {
        "exiftool": {
            "available": exiftool is not None,
            "version": _run_version([exiftool, "-ver"]) if exiftool else None,
            "path": exiftool,
        },
        "ffmpeg": {
            "available": ffmpeg is not None,
            "version": _run_version([ffmpeg, "-version"]) if ffmpeg else None,
            "path": ffmpeg,
        },
        "ffprobe": {
            "available": ffprobe is not None,
            "version": _run_version([ffprobe, "-version"]) if ffprobe else None,
            "path": ffprobe,
        },
    }
