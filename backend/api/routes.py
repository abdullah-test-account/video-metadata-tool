"""HTTP API. Contract is fixed; the frontend is built against exactly this."""
from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core.file_validator import ValidationError, validate_extension
from core.metadata_reader import inspect_file
from core.video_processor import validate_request
from services import jobs
from utils.paths import OUTPUT_DIR, ensure_runtime_dirs, log, tool_status
from utils.process import ToolError

router = APIRouter(prefix="/api")

_CHUNK = 1024 * 1024


@router.get("/health")
def health() -> dict:
    ensure_runtime_dirs()
    status = tool_status()
    return {
        "status": "ok",
        "exiftool": {k: status["exiftool"][k] for k in ("available", "version")},
        "ffmpeg": {k: status["ffmpeg"][k] for k in ("available", "version")},
        "ffprobe": {k: status["ffprobe"][k] for k in ("available", "version")},
        "output_dir": str(OUTPUT_DIR),
    }


@router.post("/inspect")
async def inspect(file: UploadFile = File(...)) -> dict:
    original_name = Path(file.filename or "video").name
    try:
        ext = validate_extension(original_name)
    except ValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    ensure_runtime_dirs()
    session_id, input_path = jobs.create_session(original_name, ext)
    size = 0
    try:
        with open(input_path, "wb") as out:
            while True:
                chunk = await file.read(_CHUNK)  # streamed, never whole file in RAM
                if not chunk:
                    break
                out.write(chunk)
                size += len(chunk)
        if size == 0:
            raise ValidationError("The selected file is empty.")
        result = inspect_file(input_path, original_name)
    except ValidationError as exc:
        jobs.delete_session(session_id)
        raise HTTPException(400, str(exc)) from exc
    except ToolError as exc:
        jobs.delete_session(session_id)
        raise HTTPException(500, str(exc)) from exc
    except OSError as exc:
        jobs.delete_session(session_id)
        log.exception("upload failed")
        raise HTTPException(500, f"Could not save the uploaded file: {exc}") from exc
    jobs.set_session_inspect(session_id, result)
    return {"session_id": session_id, **result}


class ProcessRequest(BaseModel):
    session_id: str
    edits: dict[str, str] = Field(default_factory=dict)
    removals: list[str] = Field(default_factory=list)
    remove_all: bool = False
    output_filename: str | None = None


@router.post("/process")
def process(body: ProcessRequest) -> dict:
    session = jobs.get_session(body.session_id)
    if session is None or session["inspect"] is None:
        raise HTTPException(404, "Session not found. Select the video again.")
    ext = session["input_path"].suffix.lower()
    try:
        validate_request(ext, session["inspect"]["fields"], body.edits,
                         body.removals, body.remove_all)
    except ValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    job_id = jobs.start_job(body.session_id, body.edits, body.removals,
                            body.remove_all, body.output_filename)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found.")
    return job


@router.get("/download/{job_id}")
def download(job_id: str) -> FileResponse:
    path = jobs.get_job_output(job_id)
    if path is None:
        raise HTTPException(404, "Output file not found. It may not be ready yet.")
    return FileResponse(path, filename=path.name,
                        media_type="application/octet-stream")


@router.post("/open-output-folder")
def open_output_folder(request: Request) -> dict:
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "This action is only available locally.")
    ensure_runtime_dirs()
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(OUTPUT_DIR)  # noqa: S606 - local user action
        elif system == "Darwin":
            subprocess.Popen(["open", str(OUTPUT_DIR)])
        else:
            subprocess.Popen(["xdg-open", str(OUTPUT_DIR)])
    except OSError as exc:
        log.exception("open-output-folder failed")
        raise HTTPException(500, f"Could not open the output folder: {exc}") from exc
    return {"ok": True}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    if not jobs.delete_session(session_id):
        raise HTTPException(404, "Session not found.")
    return {"ok": True}
