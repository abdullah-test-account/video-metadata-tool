# Video Metadata Tool

A simple, lightweight, **fully local** Windows application for inspecting, editing, and removing metadata from video files on your own computer.

Select a video, see everything hidden inside it — GPS location, camera/device info, recording dates, author, encoder, comments, and full technical stream details — then edit the fields that can be edited, remove individual fields, or strip all removable metadata in one click. The cleaned video is saved as a new file; **your original is never modified**, and the video/audio streams are copied, not re-encoded, so quality is preserved exactly and processing is fast.

> **Privacy first:** everything runs on your computer. No uploads, no cloud processing, no accounts, no external APIs. The only time the app uses the internet is during one-time setup, to download its dependencies (Python packages, npm packages, ExifTool, and FFmpeg).

---

## Features

- **Complete metadata inspection** — general, video, audio, privacy-related, and container/stream metadata, plus the full raw metadata output.
- **Search and filter** — find any field by name or value; filter by category (General, Video, Audio, Privacy, Technical, and more).
- **Clear field states** — every field is labelled *editable*, *removable*, *read-only*, or *technical (required for playback)*, so you always know what can actually be changed.
- **Edit supported fields** — change values such as title, author/artist, comment/description, and dates where the format allows it, with validation before anything is applied.
- **Remove individual fields** — tick exactly the fields you want gone (for example, just the GPS location).
- **Remove all removable metadata** — one action strips everything that can be removed.
- **No re-encoding** — direct metadata editing where supported, otherwise container remuxing with stream copy (`-c copy`). Resolution, frame rate, audio/video sync, and quality are preserved.
- **Before-and-after comparison** — after processing, original vs. processed metadata is shown side by side: removed, edited, preserved, and anything that could not be modified is reported honestly — never silently claimed as removed.
- **Output verification** — the generated file is re-inspected and its streams checked before the result is reported.
- **Self-contained install** — all dependencies live inside the project folder. Nothing is installed globally, your PATH is never modified, and no administrator rights are needed.

---

## How it works (architecture)

```
┌─────────────────────────────┐        ┌──────────────────────────────┐
│  Browser (your default)     │  HTTP  │  Frontend — Next.js + TS     │
│  http://localhost:3000      │◄──────►│  frontend/  (port 3000)      │
└─────────────────────────────┘        └──────────────┬───────────────┘
                                                      │ HTTP (local only)
                                       ┌──────────────▼───────────────┐
                                       │  Backend — Python + FastAPI  │
                                       │  backend/  (port 8000)       │
                                       └──────┬───────────────┬───────┘
                                              │               │
                                  ┌───────────▼─────┐ ┌───────▼────────┐
                                  │ ExifTool        │ │ FFmpeg/FFprobe │
                                  │ tools/exiftool/ │ │ tools/ffmpeg/  │
                                  │ inspect + edit  │ │ remux + verify │
                                  └─────────────────┘ └────────────────┘
```

- **ExifTool** is the primary metadata engine: it reads the complete metadata and performs direct edits/removals where the container format supports writing.
- **FFmpeg** is used when ExifTool cannot write a format (notably MKV) or when container-level removal is needed: the file is remuxed with stream copy — the compressed video/audio data is copied bit-for-bit, never re-encoded.
- **FFprobe** verifies stream integrity (codec, resolution, frame rate, duration) of the output.

All communication stays on `127.0.0.1` / `localhost`. Processed videos are written to the `output\` folder; temporary files go to `temp\` and are cleaned up; logs go to `logs\`.

---

## Prerequisites

You need two free programs installed on Windows before setup. Everything else is downloaded and installed locally by `SETUP.bat`.

| Requirement | Version | Where to get it |
|---|---|---|
| Python | 3.10 or newer | https://www.python.org/downloads/ — **tick "Add python.exe to PATH"** on the first installer screen |
| Node.js | 18 or newer (20 LTS recommended) | https://nodejs.org/ (npm is included) |

You also need an internet connection **during setup only** (to download dependencies, ExifTool, and the ~119 MB FFmpeg build). After setup, the app works completely offline.

No administrator rights are required at any point.

---

## Installation

1. **Clone or download** this repository and unzip it somewhere you have write access (for example `C:\Users\<you>\video-metadata-tool`). Avoid `C:\Program Files\` — the app installs its dependencies inside its own folder.
2. **Double-click `SETUP.bat`** and wait for it to finish. It will, step by step:
   - check your Python and Node.js versions,
   - create the project folders (`temp\`, `output\`, `logs\`, `config\`, `tools\`),
   - create a Python virtual environment in `backend\.venv\` and install the backend dependencies there,
   - install the frontend dependencies in `frontend\node_modules\` and build the frontend for production,
   - download ExifTool into `tools\exiftool\`,
   - download FFmpeg + FFprobe into `tools\ffmpeg\bin\`,
   - write `config\app.json` and verify every component, then print a summary of the installed versions.
3. **Double-click `START.bat`**. It starts the backend and frontend in the background, waits until both are ready, and opens http://localhost:3000 in your default browser.
4. When you are done, **double-click `STOP.bat`** to shut both servers down.

### The three batch files

| File | What it does |
|---|---|
| `SETUP.bat` | One-time install/repair. Safe to re-run at any time: parts that are already valid are skipped, missing or damaged parts are reinstalled. Re-run it after pulling updates, or if anything looks broken. |
| `START.bat` | Verifies setup, prevents duplicate instances, checks ports 3000/8000 are free, starts backend + frontend hidden (logs in `logs\`), waits for both to respond, opens the browser. The servers keep running after the START window closes. |
| `STOP.bat` | Stops **only** the processes `START.bat` launched (tracked via `logs\backend.pid` / `logs\frontend.pid`). It never kills unrelated Python or Node processes. |

> **Note:** the downloaded ExifTool/FFmpeg binaries, `node_modules`, and the Python virtual environment are **not** committed to Git — `SETUP.bat` downloads/creates them locally on your machine.

---

## Using the app

### Inspect a video

1. Start the app with `START.bat` (it opens in your browser).
2. Drag a video file onto the page, or click to select one from your computer.
3. The metadata explorer lists everything found in the file, grouped into categories:
   - **General** — file name, format, size, duration, creation/modification dates.
   - **Video** — codec, resolution, frame rate, bitrate, pixel format, color information, stream details.
   - **Audio** — codec, sample rate, channels, bitrate, language.
   - **Privacy** — GPS coordinates and location, device/camera information, recording dates, author/ownership, software/encoder, comments and descriptions, and other embedded/container metadata.
   - **Raw** — the complete, unfiltered metadata output, so nothing is hidden from you.
4. Use the **search box** to find a field by name or value, and the **category filter** to narrow the list.

Each field shows whether it is **editable**, **removable**, **read-only**, or **technical** (required for correct playback, e.g. codec and resolution — these are never offered for editing).

### Edit metadata

1. Click an editable field and type the new value. Values are validated before processing (for example, dates must be valid dates).
2. You can reset any edited field back to its original value before applying.
3. Click the process/apply button. A new file is generated (see *Output behaviour* below) and the before-and-after comparison shows exactly what changed.

### Remove individual fields

1. Tick the checkbox next to each removable field you want to delete (you can select several).
2. Click the process/apply button. Only the selected fields are removed; everything else is preserved.

### Remove all removable metadata

1. Click **Remove all metadata**.
2. The app strips every field that can be removed for that format, using direct editing or a stream-copy remux as appropriate.
3. The comparison view then shows what was removed, what was preserved (technical playback data), and — honestly — anything that could not be removed for that format.

### Output behaviour

- **Your original file is never modified.** Processing always creates a new file.
- Output files are saved in the project's **`output\`** folder, keeping the original name with a suffix:
  - `holiday.mp4` → `holiday_cleaned.mp4` (metadata removed)
  - `holiday.mp4` → `holiday_edited.mp4` (metadata edited)
- After processing, the output is re-inspected and verified (file readable, audio/video streams intact, resolution/frame rate unchanged). The comparison table is built from the actual metadata of both files.
- Use the **Open output folder** action in the app to jump straight to the result.
- Temporary working files in `temp\` are cleaned up automatically.

---

## Supported formats and known limitations

Primary supported formats: **MP4, MOV, MKV, AVI**. M4V and WebM are also accepted and tested (M4V behaves like MP4, WebM like MKV).

Metadata capabilities differ per container — no tool can do everything identically everywhere. Known limitations:

| Format | Inspection | Editing / removal | Known limitations |
|---|---|---|---|
| **MP4 / MOV / M4V** | Full (ExifTool + FFprobe) | Direct ExifTool editing for supported QuickTime tags; FFmpeg remux + ExifTool cleanup for full removal | Some tags live in multiple places (container, track, and stream level); the app handles the standard locations and reports anything left over in the comparison. Full removal also deletes the `encoder` tag FFmpeg's muxer re-adds and zeroes creation/modification dates. GPS/location edits are written via FFmpeg (ExifTool cannot update the MP4 location atom). |
| **MKV / WebM** | Full (ExifTool reads MKV; FFprobe for streams) | FFmpeg stream-copy remux (ExifTool cannot write MKV/WebM) | Title/author/comment/GPS/track titles are removed, but the muxer-written `ENCODER` / MuxingApp / WritingApp values cannot be removed with FFmpeg and will remain — the app lists them under "remaining metadata" instead of claiming complete removal. |
| **AVI** | Good (ExifTool + FFprobe) | FFmpeg remux; editable fields limited to title, artist, comment, copyright, genre, date | AVI/RIFF metadata is inherently limited: there is no author/album/location tag, and the RIFF `Software` value written by the muxer cannot be removed — it is reported as remaining. |

General notes:

- **Technical stream data is not "metadata" you can remove** — codec, resolution, frame rate, and similar fields are required for playback and always remain.
- **Stream language/handler tags** (e.g. an audio track labelled `eng`) are part of stream structure; depending on format and processing path they may remain. The comparison view shows them if so.
- If verification finds metadata that could not be removed, the app **says so explicitly** instead of claiming complete removal.

---

## Performance

- Inspection is a metadata-only read — fast even for very large files; the video data is never loaded into memory.
- Editing/removal avoids re-encoding: either the metadata is edited in place in a copy of the container, or FFmpeg remuxes with `-c copy`, which is essentially a file copy at disk speed.
- A multi-gigabyte file typically processes in seconds. The main cost is reading/writing the file once.
- The frontend is served from a production build (created during `SETUP.bat`), so `START.bat` launches quickly.

---

## Troubleshooting

**"Python was not found" during SETUP**
Install Python 3.10+ from https://www.python.org/downloads/ and make sure **"Add python.exe to PATH"** is ticked in the installer. If you already installed it without that option, re-run the Python installer, choose *Modify*, and enable it — or uninstall and reinstall with the box ticked. Then run `SETUP.bat` again. (If Windows opens the Microsoft Store when you type `python`, that is the Windows app-execution alias, not a real Python — install Python as above.)

**"Node.js was not found" / version too old**
Install Node.js 18+ (20 LTS recommended) from https://nodejs.org/, then close and re-run `SETUP.bat`. If Node was just installed, the PATH update may need a fresh window — the batch file opens its own, so simply re-running it is enough; restarting Windows also works.

**Download failed (ExifTool, FFmpeg, pip, or npm)**
Check your internet connection, VPN, proxy, or firewall, then **run `SETUP.bat` again** — it resumes and only retries the missing parts. Corporate networks sometimes block SourceForge, gyan.dev, PyPI, or the npm registry.

**Antivirus / SmartScreen warnings**
`SETUP.bat` downloads genuine `exiftool.exe`, `ffmpeg.exe`, and `ffprobe.exe` binaries. Some antivirus tools flag freshly downloaded executables or quarantine them. If setup says a tool is missing right after downloading, check your antivirus quarantine, restore the file, or add this project folder to its exclusions, then re-run `SETUP.bat`. If Windows SmartScreen appears when a downloaded tool first runs, choose *More info → Run anyway* only if you trust the source (ExifTool from exiftool.org/SourceForge, FFmpeg build from gyan.dev).

**"Port 3000 / 8000 is already in use"**
Another program is using the port the app needs (possibly a previous instance that was not stopped). Run `STOP.bat` first; if that doesn't free it, close the other program or restart Windows. `netstat -ano | findstr :3000` in a command prompt shows the process ID using the port.

**"The application is not fully set up yet" from START.bat**
Run `SETUP.bat` and let it finish successfully, then run `START.bat`.

**The app is already running**
`START.bat` detects its own running processes and just re-opens the browser instead of starting duplicates. Use `STOP.bat` to shut down, then `START.bat` to relaunch.

**Servers did not become ready / blank page**
Check `logs\backend-error.log` and `logs\frontend-error.log` for the actual error. Then run `STOP.bat`, `SETUP.bat`, and `START.bat` in that order. A hard refresh in the browser (Ctrl+F5) also helps after an update.

**A video fails to process or shows little metadata**
The file may be corrupted, truncated, or use an unusual container/codec. Try playing it in a standard player; if it does not play there either, the file itself is damaged. The app reports processing errors with a plain-language message, and detailed tool output is kept in `logs\`.

**Disk space**
Processing creates a full copy of the video in `output\` (plus a temporary working copy). Make sure you have at least ~2× the video's size free.

---

## Project structure

```
video-metadata-tool/
├── SETUP.bat            One-time install / repair (run first)
├── START.bat            Launch backend + frontend, open browser
├── STOP.bat             Stop only this app's processes
├── README.md
├── .gitignore
├── .gitattributes       CRLF line endings for .bat files
│
├── backend/             Python + FastAPI backend (port 8000)
│   ├── main.py
│   ├── requirements.txt
│   ├── core/            Metadata reader/editor/remover, video processor, validation
│   ├── api/  services/  utils/
│   └── .venv/           Local Python environment (created by SETUP, not in Git)
│
├── frontend/            Next.js + TypeScript frontend (port 3000)
│   ├── package.json / package-lock.json
│   ├── src/             app, components, hooks, services, types
│   ├── public/
│   └── node_modules/    Local Node packages (created by SETUP, not in Git)
│
├── tools/               Downloaded by SETUP.bat (not in Git)
│   ├── exiftool/        exiftool.exe + exiftool_files\
│   └── ffmpeg/bin/      ffmpeg.exe, ffprobe.exe
│
├── config/              app.json (written by SETUP) + app.json.example
├── temp/                Temporary processing files (auto-cleaned)
├── output/              Cleaned / edited videos land here
├── logs/                Server logs and PID files
└── tests/               Automated tests (see below)
```

Everything the app needs at runtime lives inside this folder. Deleting the folder removes the app completely; nothing is left behind in the registry, PATH, or system folders.

---

## Development

Prerequisites are the same as above (Python 3.10+, Node.js 18+). Run `SETUP.bat` once so `backend\.venv\`, `frontend\node_modules\`, and `tools\` exist, then you can run the pieces manually:

**Backend** (from the `backend\` folder):

```bat
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Health check: http://127.0.0.1:8000/api/health

**Frontend** (from the `frontend\` folder):

```bat
npm run dev
```

for development with hot reload, or

```bat
npm run build
npm run start -- -p 3000
```

for the production build that `START.bat` serves.

**Configuration:** `config\app.json` (written by `SETUP.bat`; see `config\app.json.example`) holds the ports and the project-relative paths to ExifTool/FFmpeg and the `temp\`/`output\`/`logs\` folders.

### Testing

Automated tests live in `tests\` and are run with:

```bat
backend\.venv\Scripts\python.exe tests\run_tests.py
```

The test suite exercises the real processing engine against generated sample videos in MP4, MOV, MKV, AVI, M4V and WebM (inspection, title/author/artist editing, individual removal, remove-all, location/date editing, output verification, original-file-untouched checks, validation errors, and a live HTTP round-trip through the backend).

Verified 2026-12-31 (ExifTool 13.72, FFmpeg 9.1): **31/31 test cases passed**. Typical timings on small files: inspection ~0.15 s, edit/remove ~0.3–0.75 s, remove-all ~0.3–0.55 s. A 66 MB 1080p MP4 was inspected in ~0.5 s and fully cleaned in ~1.4 s with no re-encoding (elementary-stream checksums identical before/after). The Windows batch scripts were reviewed line by line but, being developed on Linux, their first full execution is on Windows — if `SETUP.bat` hits a problem, re-running it is safe and repairs missing pieces.

---

## Third-party tools and licensing

This project downloads and uses the following third-party software at setup time. The binaries are **not** committed to this repository; `SETUP.bat` fetches them from their official sources, and their respective licenses apply to them.

| Component | Source | License |
|---|---|---|
| **ExifTool** by Phil Harvey | https://exiftool.org/ (Windows build via SourceForge) | Perl Artistic License / GNU GPL (same terms as Perl itself) — see https://exiftool.org/#license |
| **FFmpeg / FFprobe** (essentials build) | https://www.gyan.dev/ffmpeg/builds/ | FFmpeg is LGPL/GPL depending on build configuration; the gyan.dev essentials build includes GPL components — see https://ffmpeg.org/legal.html and the license files in the downloaded build |
| **Next.js / React** | https://nextjs.org/ | MIT |
| **FastAPI** | https://fastapi.tiangolo.com/ | MIT |
| **Python / Node.js** | https://www.python.org/ · https://nodejs.org/ | PSF License / MIT (installed by you as prerequisites) |

If you redistribute this project together with downloaded binaries, make sure you comply with the ExifTool and FFmpeg license terms above (in particular FFmpeg's GPL obligations for this build). The default distribution model of this repo — source only, binaries downloaded by `SETUP.bat` on the user's machine — avoids bundling them.
