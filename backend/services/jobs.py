"""In-memory sessions and background processing jobs.

The app is a single-user local utility, so state lives in process memory:
sessions hold the uploaded file + its inspection, jobs run processing in a
background thread and report real progress.
"""
from __future__ import annotations

import shutil
import threading
import uuid
from pathlib import Path

from core.file_validator import ValidationError
from core.video_processor import process_video
from utils.paths import TEMP_DIR, log
from utils.process import ToolError

_lock = threading.Lock()
_sessions: dict[str, dict] = {}
_jobs: dict[str, dict] = {}


def create_session(original_name: str, ext: str) -> tuple[str, Path]:
    session_id = uuid.uuid4().hex
    session_dir = TEMP_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    input_path = session_dir / f"input{ext}"
    with _lock:
        _sessions[session_id] = {
            "dir": session_dir, "input_path": input_path,
            "original_name": original_name, "inspect": None,
        }
    return session_id, input_path


def get_session(session_id: str) -> dict | None:
    with _lock:
        return _sessions.get(session_id)


def set_session_inspect(session_id: str, inspect: dict) -> None:
    with _lock:
        if session_id in _sessions:
            _sessions[session_id]["inspect"] = inspect


def delete_session(session_id: str) -> bool:
    with _lock:
        session = _sessions.pop(session_id, None)
    if session is None:
        return False
    shutil.rmtree(session["dir"], ignore_errors=True)
    return True


def start_job(session_id: str, edits: dict, removal_ids: list[str],
              remove_all: bool, output_filename: str | None) -> str:
    session = get_session(session_id)
    if session is None or session["inspect"] is None:
        raise KeyError(session_id)
    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id, "status": "queued", "progress": 0,
        "stage": "queued", "message": "Waiting to start…",
        "error": None, "result": None, "_output_path": None,
    }
    with _lock:
        _jobs[job_id] = job

    def progress(stage: str, pct: int, message: str) -> None:
        with _lock:
            job.update(status="running", stage=stage,
                       progress=max(job["progress"], min(100, pct)),
                       message=message)

    def run() -> None:
        try:
            result = process_video(
                session["input_path"], session["original_name"],
                session["inspect"], edits, removal_ids, remove_all,
                output_filename, progress)
            output_path = result.pop("_output_path")
            result["output"]["download_url"] = f"/api/download/{job_id}"
            with _lock:
                job.update(status="done", progress=100, stage="done",
                           message="Processing complete.", result=result,
                           _output_path=output_path)
        except ValidationError as exc:
            with _lock:
                job.update(status="error", stage="error",
                           message="Processing failed.", error=str(exc))
        except (ToolError, OSError) as exc:
            log.exception("job %s failed", job_id)
            with _lock:
                job.update(status="error", stage="error",
                           message="Processing failed.", error=str(exc))
        except Exception:
            log.exception("job %s failed unexpectedly", job_id)
            with _lock:
                job.update(
                    status="error", stage="error",
                    message="Processing failed.",
                    error="Unexpected processing error. See logs/backend.log.")

    threading.Thread(target=run, daemon=True, name=f"job-{job_id[:8]}").start()
    return job_id


def get_job(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        return {k: v for k, v in job.items() if not k.startswith("_")}


def get_job_output(job_id: str) -> Path | None:
    with _lock:
        job = _jobs.get(job_id)
        path = job.get("_output_path") if job else None
    return Path(path) if path and Path(path).is_file() else None
