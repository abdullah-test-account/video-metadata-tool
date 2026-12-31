@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Video Metadata Tool - Start

rem ============================================================
rem  Video Metadata Tool - launcher
rem  Starts the Python backend (port 8000) and the Next.js
rem  frontend (port 3000) in the background, waits until both
rem  respond, then opens the app in your default browser.
rem  The servers keep running after this window closes.
rem  Use STOP.bat to shut them down.
rem ============================================================

cd /d "%~dp0"
set "ROOT=%CD%"
set "VMT_ROOT=%ROOT%"

echo ============================================================
echo   Video Metadata Tool - Starting
echo ============================================================
echo.

rem ------------------------------------------------------------
rem  Verify setup has been completed
rem ------------------------------------------------------------
set "SETUP_OK=1"
if not exist "config\.setup-complete" set "SETUP_OK=0"
if not exist "backend\.venv\Scripts\python.exe" set "SETUP_OK=0"
if not exist "frontend\.next\BUILD_ID" set "SETUP_OK=0"
if not exist "tools\exiftool\exiftool.exe" set "SETUP_OK=0"
if not exist "tools\ffmpeg\bin\ffmpeg.exe" set "SETUP_OK=0"
if not exist "tools\ffmpeg\bin\ffprobe.exe" set "SETUP_OK=0"
if "!SETUP_OK!"=="0" (
    echo [ERROR] The application is not fully set up yet.
    echo.
    echo   Please double-click SETUP.bat first and let it finish.
    echo   If you already ran it, run it again - it repairs any
    echo   missing or damaged parts.
    echo.
    pause
    exit /b 1
)
if not exist "logs" mkdir "logs"

rem ------------------------------------------------------------
rem  Prevent duplicate instances (check our own PID files)
rem ------------------------------------------------------------
set "BACK_ALIVE=0"
set "FRONT_ALIVE=0"
if exist "logs\backend.pid" (
    set /p BACK_PID=<"logs\backend.pid"
    if defined BACK_PID (
        tasklist /FI "PID eq !BACK_PID!" /NH 2>nul | findstr /C:"!BACK_PID!" >nul
        if not errorlevel 1 set "BACK_ALIVE=1"
    )
)
if exist "logs\frontend.pid" (
    set /p FRONT_PID=<"logs\frontend.pid"
    if defined FRONT_PID (
        tasklist /FI "PID eq !FRONT_PID!" /NH 2>nul | findstr /C:"!FRONT_PID!" >nul
        if not errorlevel 1 set "FRONT_ALIVE=1"
    )
)
if "!BACK_ALIVE!"=="1" if "!FRONT_ALIVE!"=="1" (
    echo The Video Metadata Tool is already running.
    echo Opening http://localhost:3000 in your browser...
    start "" "http://localhost:3000"
    echo.
    echo Run STOP.bat if you want to shut it down.
    timeout /t 5 >nul
    exit /b 0
)
if "!BACK_ALIVE!"=="1" goto :err_partial
if "!FRONT_ALIVE!"=="1" goto :err_partial

rem Clean up stale PID files from a previous run
if exist "logs\backend.pid" del "logs\backend.pid" >nul 2>&1
if exist "logs\frontend.pid" del "logs\frontend.pid" >nul 2>&1

rem ------------------------------------------------------------
rem  Make sure ports 8000 and 3000 are free
rem ------------------------------------------------------------
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 goto :err_port_backend
netstat -ano | findstr /R /C:":3000 .*LISTENING" >nul
if not errorlevel 1 goto :err_port_frontend

rem ------------------------------------------------------------
rem  Start the backend (hidden, output to logs\)
rem ------------------------------------------------------------
echo Starting backend  (http://127.0.0.1:8000) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=Start-Process -FilePath (Join-Path $env:VMT_ROOT 'backend\.venv\Scripts\python.exe') -ArgumentList '-m','uvicorn','main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory (Join-Path $env:VMT_ROOT 'backend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $env:VMT_ROOT 'logs\backend-console.log') -RedirectStandardError (Join-Path $env:VMT_ROOT 'logs\backend-error.log') -PassThru; Set-Content -Path (Join-Path $env:VMT_ROOT 'logs\backend.pid') -Value $p.Id"
if errorlevel 1 goto :err_start_backend
if not exist "logs\backend.pid" goto :err_start_backend

rem ------------------------------------------------------------
rem  Start the frontend (hidden, output to logs\)
rem  Started through cmd /c so STOP.bat can kill the whole
rem  process tree (cmd -> npm -> node) with taskkill /T.
rem ------------------------------------------------------------
echo Starting frontend (http://localhost:3000) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','npm run start -- -p 3000' -WorkingDirectory (Join-Path $env:VMT_ROOT 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $env:VMT_ROOT 'logs\frontend-console.log') -RedirectStandardError (Join-Path $env:VMT_ROOT 'logs\frontend-error.log') -PassThru; Set-Content -Path (Join-Path $env:VMT_ROOT 'logs\frontend.pid') -Value $p.Id"
if errorlevel 1 goto :err_start_frontend
if not exist "logs\frontend.pid" goto :err_start_frontend

rem ------------------------------------------------------------
rem  Wait until both servers respond (up to about 60 seconds)
rem ------------------------------------------------------------
echo Waiting for both servers to become ready...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; $deadline=(Get-Date).AddSeconds(60); $okB=$false; $okF=$false; while ((Get-Date) -lt $deadline -and (-not $okB -or -not $okF)) { if (-not $okB) { try { $r=Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { $okB=$true; Write-Host '  Backend is ready.' } } catch { } }; if (-not $okF) { try { $r=Invoke-WebRequest -UseBasicParsing 'http://localhost:3000' -TimeoutSec 2; if ($r.StatusCode -eq 200) { $okF=$true; Write-Host '  Frontend is ready.' } } catch { } }; if (-not $okB -or -not $okF) { Write-Host '.' -NoNewline; Start-Sleep -Seconds 1 } }; Write-Host ''; if ($okB -and $okF) { exit 0 } else { Write-Host ('  Backend ready: ' + $okB + '   Frontend ready: ' + $okF); exit 1 }"
if errorlevel 1 goto :err_not_ready

echo.
echo ============================================================
echo   Video Metadata Tool is running!
echo ------------------------------------------------------------
echo   App      : http://localhost:3000
echo   Backend  : http://127.0.0.1:8000  (health: /api/health)
echo   Logs     : logs\backend-console.log
echo              logs\frontend-console.log
echo ------------------------------------------------------------
echo   Opening the app in your default browser...
echo   The servers keep running after this window closes.
echo   Double-click STOP.bat to shut everything down.
echo ============================================================
start "" "http://localhost:3000"
echo.
echo This window will close in 10 seconds (press any key to close now).
timeout /t 10 >nul
exit /b 0

rem ============================================================
rem  Error handlers
rem ============================================================
:err_partial
echo [ERROR] Part of the application is already running, but not all of it.
echo.
echo   Please double-click STOP.bat to shut down the leftover
echo   process, then run START.bat again.
echo.
pause
exit /b 1

:err_port_backend
echo [ERROR] Port 8000 is already in use by another program.
echo.
echo   The backend needs port 8000. Close the program using it
echo   (or restart your computer) and run START.bat again.
echo   Tip: run "netstat -ano ^| findstr :8000" in a command
echo   prompt to see the process ID using the port.
echo.
pause
exit /b 1

:err_port_frontend
echo [ERROR] Port 3000 is already in use by another program.
echo.
echo   The frontend needs port 3000. Close the program using it
echo   (or restart your computer) and run START.bat again.
echo   Tip: run "netstat -ano ^| findstr :3000" in a command
echo   prompt to see the process ID using the port.
echo.
pause
exit /b 1

:err_start_backend
echo.
echo [ERROR] The backend process could not be started.
echo   Try running SETUP.bat again to repair the installation,
echo   then run START.bat. Details may be in logs\backend-error.log.
echo.
pause
exit /b 1

:err_start_frontend
echo.
echo [ERROR] The frontend process could not be started.
echo   The backend may still be running - run STOP.bat to clean up,
echo   then run SETUP.bat and START.bat again.
echo   Details may be in logs\frontend-error.log.
echo.
pause
exit /b 1

:err_not_ready
echo.
echo [ERROR] The servers did not become ready within 60 seconds.
echo.
echo   Check these log files for the actual error:
echo       logs\backend-error.log
echo       logs\frontend-error.log
echo   Then run STOP.bat, followed by SETUP.bat and START.bat.
echo.
pause
exit /b 1
