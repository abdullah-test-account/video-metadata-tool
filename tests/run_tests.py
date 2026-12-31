#!/usr/bin/env python3
"""End-to-end tests with real generated video files (stdlib only).

Generates MP4/MOV/MKV/AVI/M4V/WEBM videos with rich metadata using FFmpeg,
then exercises the core engine directly and the HTTP API via a live uvicorn
subprocess. Run:  python tests/run_tests.py
Exit code is non-zero if any case fails.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from core.file_validator import ValidationError, validate_extension  # noqa: E402
from core.metadata_reader import canonical_values, inspect_file  # noqa: E402
from core.tag_definitions import CATEGORIES  # noqa: E402
from core.video_processor import process_video, validate_request  # noqa: E402
from utils.paths import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
RESULTS: list[tuple[str, bool, str, float]] = []


def case(name: str):
    def deco(fn):
        started = time.monotonic()
        try:
            detail = fn() or ""
            RESULTS.append((name, True, detail, time.monotonic() - started))
            print(f"PASS {name} ({time.monotonic() - started:.2f}s) {detail}")
        except Exception as exc:  # noqa: BLE001 - report and continue
            RESULTS.append((name, False, str(exc), time.monotonic() - started))
            print(f"FAIL {name}: {exc}")
        return fn
    return deco


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(directory: Path, ext: str) -> Path:
    path = directory / f"sample{ext}"
    if ext == ".webm":
        codecs = ["-c:v", "libvpx-vp9", "-b:v", "200k", "-c:a", "libopus"]
    else:
        codecs = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        *codecs, "-shortest",
        "-metadata", "title=Original Title",
        "-metadata", "author=Jane Author",
        "-metadata", "artist=Jane Artist",
        "-metadata", "comment=Secret comment",
        "-metadata", "copyright=Copyright Jane",
        "-metadata", "genre=Documentary",
        "-metadata", "description=A description",
        "-metadata", "date=2020-01-02",
        "-metadata", "creation_time=2020-01-02T03:04:05Z",
        "-metadata", "location=+51.5074-000.1278/",
        "-metadata:s:v:0", "title=Video Stream Title",
        "-metadata:s:a:0", "title=Audio Stream Title",
        "-metadata:s:a:0", "language=eng",
        str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return path


def run_process(src: Path, original: dict, **kwargs) -> tuple[dict, dict]:
    progress_seen = []
    result = process_video(
        src, src.name, original,
        kwargs.get("edits", {}), kwargs.get("removals", []),
        kwargs.get("remove_all", False), kwargs.get("output_filename"),
        lambda stage, pct, msg: progress_seen.append(pct))
    check(progress_seen and progress_seen[-1] == 100, "progress never reached 100")
    out_path = Path(result.pop("_output_path"))
    try:
        check(out_path.is_file() and out_path.stat().st_size > 0, "output missing")
        processed = inspect_file(out_path, out_path.name)
        return result, processed
    finally:
        out_path.unlink(missing_ok=True)


def field_id(fields, edit_key):
    for f in fields:
        if f.get("edit_key") == edit_key:
            return f["id"]
    raise AssertionError(f"no field with edit_key={edit_key}")


def main() -> int:
    if not FFMPEG:
        print("FAIL ffmpeg not found")
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="vmt-tests-"))
    samples: dict[str, tuple[Path, dict, str]] = {}
    try:
        for ext in (".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"):
            path = generate(tmp, ext)
            samples[ext] = (path, inspect_file(path, path.name), sha(path))

        for ext, (path, original, digest) in samples.items():
            label = ext.lstrip(".").upper()

            @case(f"{label} inspect")
            def _(original=original, label=label, path=path):
                original = inspect_file(path, path.name)  # timed re-inspect
                fields = original["fields"]
                check(len({f["id"] for f in fields}) == len(fields), "duplicate field ids")
                check(all(f["category"] in CATEGORIES for f in fields), "bad category")
                canon = canonical_values(fields)
                check(canon.get("title") == "Original Title", f"title={canon.get('title')}")
                check(original["summary"]["video_codec"], "no video codec")
                check(original["summary"]["resolution"] == "320x240", "bad resolution")
                check(abs(original["file"]["duration_seconds"] - 3) < 0.6, "bad duration")
                check(original["raw"]["exiftool"] and original["raw"]["ffprobe"], "raw missing")
                return f"{len(fields)} fields, canon={sorted(canon)}"

            @case(f"{label} edit title")
            def _(path=path, original=original, digest=digest, ext=ext):
                edits = {"title": "Edited Title"}
                if ext == ".avi":
                    edits["artist"] = "Edited Artist"
                else:
                    edits["author"] = "Edited Author"
                result, processed = run_process(path, original, edits=edits)
                canon = canonical_values(processed["fields"])
                check(canon.get("title") == "Edited Title", f"title={canon.get('title')}")
                key = "artist" if ext == ".avi" else "author"
                check(edits[key] in canon.get(key, ""), f"{key}={canon.get(key)}")
                check(result["verification"]["video_codec_preserved"], "codec changed")
                check(result["verification"]["resolution_preserved"], "resolution changed")
                check(sha(path) == digest, "ORIGINAL WAS MODIFIED")
                return result["strategy"][:60]

            @case(f"{label} remove individual comment")
            def _(path=path, original=original, digest=digest):
                result, processed = run_process(
                    path, original,
                    removals=[field_id(original["fields"], "comment")])
                canon = canonical_values(processed["fields"])
                check("comment" not in canon, f"comment remains: {canon.get('comment')}")
                check(canon.get("title") == "Original Title", "title not preserved")
                check(sha(path) == digest, "ORIGINAL WAS MODIFIED")
                return ""

            @case(f"{label} remove all")
            def _(path=path, original=original, digest=digest, ext=ext):
                result, processed = run_process(path, original, remove_all=True)
                canon = canonical_values(processed["fields"])
                for key in ("title", "author", "artist", "comment", "copyright",
                            "genre", "description", "location"):
                    check(key not in canon, f"{key} remains: {canon.get(key)}")
                check(result["verification"]["video_codec_preserved"], "codec changed")
                check(result["verification"]["resolution_preserved"], "resolution changed")
                check(abs(result["verification"]["duration_seconds"] - 3) < 1, "duration changed")
                removed = [c for c in result["comparison"]
                           if c["key"] == "title" and c["status"] == "removed"]
                check(removed, "comparison does not show title removed")
                remaining_keys = {r["key"] for r in result["remaining_removable"]}
                if ext in (".mkv", ".webm", ".avi"):
                    check("software" in remaining_keys,
                          f"muxer software not reported remaining: {remaining_keys}")
                else:
                    check("software" not in remaining_keys,
                          f"software should be gone: {result['remaining_removable']}")
                check(sha(path) == digest, "ORIGINAL WAS MODIFIED")
                return f"remaining={sorted(remaining_keys)}"

        # ---- targeted behaviour ----
        mp4, mp4_orig, mp4_hash = samples[".mp4"]
        mkv, mkv_orig, _ = samples[".mkv"]
        avi, avi_orig, _ = samples[".avi"]

        @case("MP4 location + author edit (ffmpeg route + exiftool repair)")
        def _():
            _, processed = run_process(mp4, mp4_orig, edits={
                "location": "40.7128, -74.0060", "author": "Location Author"})
            canon = canonical_values(processed["fields"])
            check("40.7128" in canon.get("location", "") or "+40" in canon.get("location", ""),
                  f"location={canon.get('location')}")
            check(canon.get("author") == "Location Author", f"author={canon.get('author')}")
            check(canon.get("title") == "Original Title", "title lost in remux")
            return canon.get("location", "")

        @case("MP4 date edit")
        def _():
            _, processed = run_process(mp4, mp4_orig, edits={"date": "2022-03-04"})
            canon = canonical_values(processed["fields"])
            check("2022" in canon.get("date", ""), f"date={canon.get('date')}")
            return canon.get("date", "")

        @case("MKV date + location edit")
        def _():
            _, processed = run_process(mkv, mkv_orig, edits={
                "date": "2022-03-04", "location": "+40.7128-074.0060/"})
            canon = canonical_values(processed["fields"])
            check("2022" in canon.get("date", ""), f"date={canon.get('date')}")
            check("40.7128" in canon.get("location", ""), f"location={canon.get('location')}")
            return ""

        @case("MP4 remove-all then edit title+location")
        def _():
            result, processed = run_process(mp4, mp4_orig, remove_all=True, edits={
                "title": "Clean Title", "location": "40.7128, -74.0060"})
            canon = canonical_values(processed["fields"])
            check(canon.get("title") == "Clean Title", f"title={canon.get('title')}")
            check("comment" not in canon and "artist" not in canon, f"canon={canon}")
            check("software" not in {r["key"] for r in result["remaining_removable"]},
                  f"remaining={result['remaining_removable']}")
            return ""

        @case("output filename sanitised (no traversal, forced ext)")
        def _():
            result = process_video(mp4, mp4.name, mp4_orig, {"title": "X"}, [],
                                   False, "../../evil.exe",
                                   lambda *a: None)
            out = Path(result.pop("_output_path"))
            try:
                check(out.parent == ROOT / "output", f"escaped output dir: {out}")
                check(out.suffix == ".mp4", f"wrong ext: {out.name}")
                return out.name
            finally:
                out.unlink(missing_ok=True)

        @case("validation errors")
        def _():
            for fn, why in [
                (lambda: validate_extension("movie.txt"), "bad ext accepted"),
                (lambda: validate_request(".mp4", mp4_orig["fields"],
                                          {"date": "not-a-date"}, [], False),
                 "bad date accepted"),
                (lambda: validate_request(".mp4", mp4_orig["fields"],
                                          {"location": "999, 999"}, [], False),
                 "bad location accepted"),
                (lambda: validate_request(".mp4", mp4_orig["fields"], {}, [], False),
                 "nothing-to-do accepted"),
                (lambda: validate_request(".avi", avi_orig["fields"],
                                          {"author": "X"}, [], False),
                 "AVI author edit accepted"),
                (lambda: validate_request(".mp4", mp4_orig["fields"], {},
                                          ["nope"], False),
                 "unknown field accepted"),
                (lambda: validate_request(".mp4", mp4_orig["fields"],
                                          {"title": "x" * 5000}, [], False),
                 "overlong value accepted"),
            ]:
                try:
                    fn()
                except ValidationError:
                    continue
                raise AssertionError(why)
            corrupt = tmp / "corrupt.mp4"
            corrupt.write_bytes(b"not a video at all" * 100)
            try:
                inspect_file(corrupt, corrupt.name)
                raise AssertionError("corrupt file inspected OK")
            except ValidationError:
                pass
            return ""

        @case("HTTP API round-trip (live uvicorn)")
        def _():
            return api_round_trip(mp4)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} cases passed, "
          f"total {sum(t for *_, t in RESULTS):.2f}s")
    return 0 if passed == len(RESULTS) else 1


def api_round_trip(sample: Path) -> str:
    port = 18765
    python = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt"
                                   else "bin/python")
    if not python.exists():
        python = Path(sys.executable)
    proc = subprocess.Popen(
        [str(python), "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
         "--port", str(port)],
        cwd=BACKEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 30
        health = None
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{base}/api/health", timeout=2) as r:
                    health = json.load(r)
                break
            except OSError:
                time.sleep(0.3)
        check(health and health["status"] == "ok", f"health={health}")
        check(health["exiftool"]["available"] and health["ffmpeg"]["available"],
              f"tools unavailable: {health}")

        boundary = uuid.uuid4().hex
        body = b"".join([
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="file"; filename="sample.mp4"\r\n',
            b"Content-Type: video/mp4\r\n\r\n",
            sample.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode(),
        ])
        req = urllib.request.Request(
            f"{base}/api/inspect", data=body, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            inspected = json.load(r)
        check(inspected["session_id"] and inspected["fields"], "inspect empty")

        payload = json.dumps({"session_id": inspected["session_id"],
                              "remove_all": True}).encode()
        req = urllib.request.Request(
            f"{base}/api/process", data=payload, method="POST",
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            job_id = json.load(r)["job_id"]

        deadline = time.time() + 60
        job = None
        while time.time() < deadline:
            with urllib.request.urlopen(f"{base}/api/jobs/{job_id}", timeout=5) as r:
                job = json.load(r)
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.3)
        check(job and job["status"] == "done", f"job={job}")
        check(job["progress"] == 100, "progress not 100")
        download_url = job["result"]["output"]["download_url"]
        with urllib.request.urlopen(f"{base}{download_url}", timeout=30) as r:
            data = r.read()
        check(len(data) == job["result"]["output"]["size_bytes"], "download size mismatch")
        out_file = ROOT / "output" / job["result"]["output"]["filename"]
        out_file.unlink(missing_ok=True)

        req = urllib.request.Request(
            f"{base}/api/sessions/{inspected['session_id']}", method="DELETE")
        with urllib.request.urlopen(req, timeout=10) as r:
            check(json.load(r)["ok"], "session delete failed")
        return f"health exiftool={health['exiftool']['version']}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
