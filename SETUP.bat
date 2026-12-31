@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Video Metadata Tool - Setup

rem ============================================================
rem  Video Metadata Tool - one-time setup
rem  Everything is installed inside this project folder:
rem    backend\.venv\      Python packages (virtual environment)
rem    frontend\node_modules\  Node packages
rem    tools\exiftool\     ExifTool (downloaded)
rem    tools\ffmpeg\       FFmpeg + FFprobe (downloaded)
rem  Nothing is installed globally, PATH is never modified,
rem  and administrator rights are never required.
rem  Safe to re-run: valid parts are skipped, missing or
rem  broken parts are repaired.
rem ============================================================

cd /d "%~dp0"
set "ROOT=%CD%"
set "VMT_ROOT=%ROOT%"

echo ============================================================
echo   Video Metadata Tool - Setup
echo   Project folder: %ROOT%
echo ============================================================
echo.

rem ------------------------------------------------------------
rem  [1/8] Detect Python 3.10 or newer
rem ------------------------------------------------------------
echo [1/8] Checking Python...
set "PY_CMD="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if not defined PY_CMD (
    python --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
)
if not defined PY_CMD goto :err_no_python
%PY_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 goto :err_old_python
for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do set "PY_VER=%%V"
echo       OK: !PY_VER!  (via "!PY_CMD!")
echo.

rem ------------------------------------------------------------
rem  [2/8] Detect Node.js 18 or newer and npm
rem ------------------------------------------------------------
echo [2/8] Checking Node.js and npm...
where node >nul 2>&1
if errorlevel 1 goto :err_no_node
where npm >nul 2>&1
if errorlevel 1 goto :err_no_node
for /f "delims=" %%V in ('node --version 2^>nul') do set "NODE_VER=%%V"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$v=(node --version); if ([int]($v.TrimStart('v').Split('.')[0]) -ge 18) { exit 0 } else { exit 1 }"
if errorlevel 1 goto :err_old_node
for /f "delims=" %%V in ('npm --version 2^>nul') do set "NPM_VER=%%V"
echo       OK: Node !NODE_VER!, npm !NPM_VER!
echo.

rem ------------------------------------------------------------
rem  [3/8] Create project directories
rem ------------------------------------------------------------
echo [3/8] Creating project directories...
for %%D in (temp output logs config tools\exiftool tools\ffmpeg) do (
    if not exist "%%D" mkdir "%%D"
    if not exist "%%D" goto :err_mkdir
)
echo       OK: temp\ output\ logs\ config\ tools\
echo.

rem ------------------------------------------------------------
rem  [4/8] Python virtual environment + backend dependencies
rem  pip install -r is run every time on purpose: pip itself
rem  skips packages that are already satisfied, so re-running
rem  is fast and also repairs a damaged environment.
rem ------------------------------------------------------------
echo [4/8] Setting up Python backend environment...
if not exist "backend\requirements.txt" goto :err_no_requirements
if exist "backend\.venv\Scripts\python.exe" (
    "backend\.venv\Scripts\python.exe" --version >nul 2>&1
    if errorlevel 1 (
        echo       Existing backend\.venv is broken - recreating it...
        rmdir /s /q "backend\.venv"
    )
)
if not exist "backend\.venv\Scripts\python.exe" (
    echo       Creating virtual environment in backend\.venv ...
    %PY_CMD% -m venv "backend\.venv"
    if errorlevel 1 goto :err_venv
)
echo       Upgrading pip inside the virtual environment...
"backend\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto :err_pip
echo       Installing backend dependencies from backend\requirements.txt ...
"backend\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "backend\requirements.txt"
if errorlevel 1 goto :err_pip
echo       OK: backend environment ready.
echo.

rem ------------------------------------------------------------
rem  [5/8] Frontend dependencies + production build
rem  Skipped when node_modules and the build already exist and
rem  package-lock.json has not changed since the last build
rem  (hash stored in config\.frontend-build-stamp).
rem ------------------------------------------------------------
echo [5/8] Setting up frontend...
if not exist "frontend\package.json" goto :err_no_frontend
set "NEED_FRONTEND=1"
if exist "frontend\node_modules" if exist "frontend\.next\BUILD_ID" if exist "config\.frontend-build-stamp" if exist "frontend\package-lock.json" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $h=(Get-FileHash 'frontend\package-lock.json' -Algorithm SHA256).Hash; $s=(Get-Content 'config\.frontend-build-stamp' -Raw).Trim(); if ($h -eq $s) { exit 0 } else { exit 1 } } catch { exit 1 }"
    if not errorlevel 1 set "NEED_FRONTEND=0"
)
if "!NEED_FRONTEND!"=="0" (
    echo       OK: frontend already installed and built - skipping.
) else (
    pushd "frontend"
    if exist "package-lock.json" (
        echo       Installing frontend dependencies with npm ci...
        call npm ci
        if errorlevel 1 (
            echo       npm ci failed - retrying with npm install...
            call npm install
        )
    ) else (
        echo       Installing frontend dependencies with npm install...
        call npm install
    )
    if errorlevel 1 (
        popd
        goto :err_npm
    )
    echo       Building frontend for production ^(npm run build^)...
    call npm run build
    if errorlevel 1 (
        popd
        goto :err_build
    )
    popd
    if exist "frontend\package-lock.json" (
        powershell -NoProfile -ExecutionPolicy Bypass -Command "try { (Get-FileHash 'frontend\package-lock.json' -Algorithm SHA256).Hash | Set-Content 'config\.frontend-build-stamp' } catch { }"
    )
    echo       OK: frontend installed and built.
)
echo.

rem ------------------------------------------------------------
rem  [6/8] ExifTool (downloaded into tools\exiftool)
rem ------------------------------------------------------------
echo [6/8] Checking ExifTool...
set "NEED_EXIF=1"
if exist "tools\exiftool\exiftool.exe" (
    "tools\exiftool\exiftool.exe" -ver >nul 2>&1
    if not errorlevel 1 set "NEED_EXIF=0"
)
if "!NEED_EXIF!"=="1" (
    echo       Downloading ExifTool from exiftool.org / SourceForge...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $root=$env:VMT_ROOT; $tmp=Join-Path $root 'temp\exiftool-download'; if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }; New-Item -ItemType Directory -Force -Path $tmp | Out-Null; try { $ver=(Invoke-WebRequest -UseBasicParsing 'https://exiftool.org/ver.txt' -TimeoutSec 30).Content.Trim() } catch { $ver='13.72' }; if ($ver -notmatch '^\d+\.\d+$') { $ver='13.72' }; Write-Host ('       Downloading ExifTool ' + $ver + ' (64-bit)...'); $zip=Join-Path $tmp 'exiftool.zip'; Invoke-WebRequest -UseBasicParsing ('https://sourceforge.net/projects/exiftool/files/exiftool-' + $ver + '_64.zip/download') -OutFile $zip; Expand-Archive -Path $zip -DestinationPath $tmp -Force; $exe=Get-ChildItem -Path $tmp -Recurse -Filter 'exiftool(-k).exe' | Select-Object -First 1; if (-not $exe) { throw 'exiftool(-k).exe was not found inside the downloaded zip.' }; $dest=Join-Path $root 'tools\exiftool'; New-Item -ItemType Directory -Force -Path $dest | Out-Null; Copy-Item $exe.FullName (Join-Path $dest 'exiftool.exe') -Force; $files=Join-Path $exe.DirectoryName 'exiftool_files'; if (Test-Path $files) { $fd=Join-Path $dest 'exiftool_files'; if (Test-Path $fd) { Remove-Item $fd -Recurse -Force }; Copy-Item $files $fd -Recurse -Force }; Remove-Item $tmp -Recurse -Force"
    if errorlevel 1 goto :err_exiftool
)
"tools\exiftool\exiftool.exe" -ver >nul 2>&1
if errorlevel 1 goto :err_exiftool
for /f "delims=" %%V in ('tools\exiftool\exiftool.exe -ver 2^>nul') do set "EXIF_VER=%%V"
echo       OK: ExifTool !EXIF_VER!
echo.

rem ------------------------------------------------------------
rem  [7/8] FFmpeg + FFprobe (downloaded into tools\ffmpeg\bin)
rem ------------------------------------------------------------
echo [7/8] Checking FFmpeg...
set "NEED_FFMPEG=1"
if exist "tools\ffmpeg\bin\ffmpeg.exe" if exist "tools\ffmpeg\bin\ffprobe.exe" (
    "tools\ffmpeg\bin\ffmpeg.exe" -version >nul 2>&1
    if not errorlevel 1 (
        "tools\ffmpeg\bin\ffprobe.exe" -version >nul 2>&1
        if not errorlevel 1 set "NEED_FFMPEG=0"
    )
)
if "!NEED_FFMPEG!"=="1" (
    echo       Downloading FFmpeg essentials build from gyan.dev ^(about 119 MB^)...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $root=$env:VMT_ROOT; $tmp=Join-Path $root 'temp\ffmpeg-download'; if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }; New-Item -ItemType Directory -Force -Path $tmp | Out-Null; $zip=Join-Path $tmp 'ffmpeg.zip'; Invoke-WebRequest -UseBasicParsing 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile $zip; Expand-Archive -Path $zip -DestinationPath $tmp -Force; $ff=Get-ChildItem -Path $tmp -Recurse -Filter 'ffmpeg.exe' | Select-Object -First 1; if (-not $ff) { throw 'ffmpeg.exe was not found inside the downloaded zip.' }; $probe=Join-Path $ff.DirectoryName 'ffprobe.exe'; if (-not (Test-Path $probe)) { throw 'ffprobe.exe was not found inside the downloaded zip.' }; $dest=Join-Path $root 'tools\ffmpeg\bin'; New-Item -ItemType Directory -Force -Path $dest | Out-Null; Copy-Item $ff.FullName (Join-Path $dest 'ffmpeg.exe') -Force; Copy-Item $probe (Join-Path $dest 'ffprobe.exe') -Force; Remove-Item $tmp -Recurse -Force"
    if errorlevel 1 goto :err_ffmpeg
)
"tools\ffmpeg\bin\ffmpeg.exe" -version >nul 2>&1
if errorlevel 1 goto :err_ffmpeg
for /f "delims=" %%V in ('tools\ffmpeg\bin\ffmpeg.exe -version 2^>nul') do if not defined FFMPEG_VER set "FFMPEG_VER=%%V"
echo       OK: !FFMPEG_VER!
echo.

rem ------------------------------------------------------------
rem  [8/8] Write configuration and verify everything
rem ------------------------------------------------------------
echo [8/8] Writing configuration and verifying installation...
> "config\app.json" echo {
>> "config\app.json" echo   "backendPort": 8000,
>> "config\app.json" echo   "frontendPort": 3000,
>> "config\app.json" echo   "exiftoolPath": "tools/exiftool/exiftool.exe",
>> "config\app.json" echo   "ffmpegPath": "tools/ffmpeg/bin/ffmpeg.exe",
>> "config\app.json" echo   "ffprobePath": "tools/ffmpeg/bin/ffprobe.exe",
>> "config\app.json" echo   "tempDir": "temp",
>> "config\app.json" echo   "outputDir": "output",
>> "config\app.json" echo   "logsDir": "logs"
>> "config\app.json" echo }

rem Final verification of every required piece
set "VERIFY_FAIL=0"
if not exist "backend\.venv\Scripts\python.exe" set "VERIFY_FAIL=1"
if not exist "frontend\.next\BUILD_ID" set "VERIFY_FAIL=1"
if not exist "tools\exiftool\exiftool.exe" set "VERIFY_FAIL=1"
if not exist "tools\ffmpeg\bin\ffmpeg.exe" set "VERIFY_FAIL=1"
if not exist "tools\ffmpeg\bin\ffprobe.exe" set "VERIFY_FAIL=1"
if "!VERIFY_FAIL!"=="1" goto :err_verify

> "config\.setup-complete" echo Setup completed on %DATE% at %TIME%
>> "config\.setup-complete" echo Python: !PY_VER!
>> "config\.setup-complete" echo Node: !NODE_VER! / npm !NPM_VER!
>> "config\.setup-complete" echo ExifTool: !EXIF_VER!
>> "config\.setup-complete" echo FFmpeg: !FFMPEG_VER!

echo.
echo ============================================================
echo   Setup complete!
echo ------------------------------------------------------------
echo   Python    : !PY_VER!
echo   Node.js   : !NODE_VER!  (npm !NPM_VER!)
echo   ExifTool  : !EXIF_VER!
echo   FFmpeg    : !FFMPEG_VER!
echo ------------------------------------------------------------
echo   Everything was installed inside this project folder.
echo   Nothing was installed globally.
echo.
echo   Next step: double-click START.bat to launch the app.
echo ============================================================
echo.
pause
exit /b 0

rem ============================================================
rem  Error handlers
rem ============================================================
:err_no_python
echo.
echo [ERROR] Python was not found on this computer.
echo.
echo   This app needs Python 3.10 or newer. Please install it from:
echo       https://www.python.org/downloads/
echo   IMPORTANT: on the first installer screen, tick the box
echo   "Add python.exe to PATH" before clicking Install.
echo   Then double-click SETUP.bat again.
echo.
pause
exit /b 1

:err_old_python
echo.
echo [ERROR] Your Python version is too old - version 3.10 or newer is required.
for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do echo   Found: %%V
echo.
echo   Please install a current Python from:
echo       https://www.python.org/downloads/
echo   Tick "Add python.exe to PATH" in the installer, then run
echo   SETUP.bat again.
echo.
pause
exit /b 1

:err_no_node
echo.
echo [ERROR] Node.js and/or npm was not found on this computer.
echo.
echo   This app needs Node.js 18 or newer (20 LTS recommended).
echo   Please install it from:
echo       https://nodejs.org/
echo   Then close this window and double-click SETUP.bat again.
echo.
pause
exit /b 1

:err_old_node
echo.
echo [ERROR] Your Node.js version is too old - version 18 or newer is required.
echo   Found: Node !NODE_VER!
echo.
echo   Please install a current Node.js (20 LTS recommended) from:
echo       https://nodejs.org/
echo   Then run SETUP.bat again.
echo.
pause
exit /b 1

:err_mkdir
echo.
echo [ERROR] Could not create the project directories.
echo   Check that you have write permission in this folder and that
echo   the disk is not full, then run SETUP.bat again.
echo.
pause
exit /b 1

:err_no_requirements
echo.
echo [ERROR] backend\requirements.txt is missing.
echo   The project files appear to be incomplete. Please re-download
echo   or re-clone the repository, then run SETUP.bat again.
echo.
pause
exit /b 1

:err_venv
echo.
echo [ERROR] Failed to create the Python virtual environment.
echo   Try deleting the backend\.venv folder (if it exists) and
echo   running SETUP.bat again. If Python was just installed,
echo   restart your computer first.
echo.
pause
exit /b 1

:err_pip
echo.
echo [ERROR] Installing the Python backend dependencies failed.
echo   Common causes: no internet connection, a proxy/firewall
echo   blocking PyPI, or antivirus interference.
echo   Check your connection and run SETUP.bat again - it safely
echo   resumes and only installs what is still missing.
echo.
pause
exit /b 1

:err_no_frontend
echo.
echo [ERROR] frontend\package.json is missing.
echo   The project files appear to be incomplete. Please re-download
echo   or re-clone the repository, then run SETUP.bat again.
echo.
pause
exit /b 1

:err_npm
echo.
echo [ERROR] Installing the frontend dependencies (npm) failed.
echo   Common causes: no internet connection, a proxy/firewall
echo   blocking the npm registry, or antivirus interference.
echo   Check your connection and run SETUP.bat again.
echo.
pause
exit /b 1

:err_build
echo.
echo [ERROR] Building the frontend (npm run build) failed.
echo   Scroll up to see the build error. If it looks like a
echo   corrupted download, delete frontend\node_modules and run
echo   SETUP.bat again.
echo.
pause
exit /b 1

:err_exiftool
echo.
echo [ERROR] Downloading or verifying ExifTool failed.
echo   Check your internet connection (the download comes from
echo   exiftool.org / SourceForge) and run SETUP.bat again - it
echo   will retry only the missing parts.
echo   If your antivirus quarantined exiftool.exe, restore it or
echo   add this project folder to its exclusions, then re-run setup.
echo.
pause
exit /b 1

:err_ffmpeg
echo.
echo [ERROR] Downloading or verifying FFmpeg failed.
echo   The FFmpeg essentials build (about 119 MB) is downloaded
echo   from gyan.dev. Check your internet connection and run
echo   SETUP.bat again - it will retry only the missing parts.
echo   If your antivirus quarantined ffmpeg.exe or ffprobe.exe,
echo   restore them or add this project folder to its exclusions,
echo   then re-run setup.
echo.
pause
exit /b 1

:err_verify
echo.
echo [ERROR] Final verification failed - some components are missing.
echo   Please run SETUP.bat again. If the problem continues, delete
echo   the tools, frontend\node_modules and backend\.venv folders
echo   and run SETUP.bat once more for a clean install.
echo.
pause
exit /b 1
