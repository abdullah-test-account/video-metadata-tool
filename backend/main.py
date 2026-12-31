"""Local Video Metadata Editor - backend entry point.

Run from the backend/ directory:
    python -m uvicorn main:app --host 127.0.0.1 --port 8000
or simply:
    python main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow `python main.py` from anywhere: backend/ must be importable.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from api.routes import router  # noqa: E402
from utils.paths import ensure_runtime_dirs, log, tool_status  # noqa: E402

app = FastAPI(title="Local Video Metadata Editor", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.on_event("startup")
def _startup() -> None:
    ensure_runtime_dirs()
    status = tool_status()
    for name, info in status.items():
        log.info("%s: available=%s version=%s path=%s",
                 name, info["available"], info["version"], info["path"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
