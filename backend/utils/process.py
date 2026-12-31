"""Subprocess helpers: captured runs and FFmpeg runs with real progress."""
from __future__ import annotations

import subprocess
import threading
from collections.abc import Callable

from .paths import log


class ToolError(RuntimeError):
    """External tool failed; message is safe to show, detail is in the log."""


def run_capture(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    log.debug("run: %s", " ".join(cmd))
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"{cmd[0]} timed out after {timeout} seconds.") from exc
    except OSError as exc:
        raise ToolError(f"Could not run {cmd[0]}: {exc}") from exc
    if proc.returncode != 0:
        log.warning("%s exited %s\nstdout: %s\nstderr: %s",
                    cmd[0], proc.returncode, proc.stdout[-2000:], proc.stderr[-4000:])
    return proc


def run_ffmpeg(cmd: list[str], duration_seconds: float | None,
               on_progress: Callable[[float], None] | None = None,
               timeout: int = 3600) -> None:
    """Run FFmpeg with `-progress pipe:1`; report 0..1 from out_time/duration."""
    full = cmd[:1] + ["-hide_banner", "-nostdin", "-progress", "pipe:1",
                       "-nostats"] + cmd[1:]
    log.debug("run: %s", " ".join(full))
    try:
        proc = subprocess.Popen(full, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True,
                                errors="replace")
    except OSError as exc:
        raise ToolError(f"Could not run FFmpeg: {exc}") from exc

    stderr_lines: list[str] = []

    def drain_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_lines.append(line.rstrip())
            if len(stderr_lines) > 200:
                stderr_lines.pop(0)

    thread = threading.Thread(target=drain_stderr, daemon=True)
    thread.start()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if on_progress and duration_seconds and duration_seconds > 0:
                if line.startswith("out_time_ms="):
                    try:
                        done = int(line.split("=", 1)[1]) / 1_000_000
                        on_progress(min(1.0, max(0.0, done / duration_seconds)))
                    except ValueError:
                        pass
                elif line == "progress=end":
                    on_progress(1.0)
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        raise ToolError(f"FFmpeg timed out after {timeout} seconds.") from exc
    thread.join(timeout=5)
    if proc.returncode != 0:
        tail = "\n".join(stderr_lines[-30:])
        log.warning("ffmpeg exited %s\n%s", proc.returncode, tail)
        last = stderr_lines[-1] if stderr_lines else "unknown error"
        raise ToolError(f"FFmpeg could not process this video: {last}")
    if on_progress:
        on_progress(1.0)
