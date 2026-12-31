@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Video Metadata Tool - Stop

rem ============================================================
rem  Video Metadata Tool - shutdown
rem  Stops ONLY the backend and frontend processes that
rem  START.bat launched (tracked in logs\backend.pid and
rem  logs\frontend.pid). Unrelated Python/Node processes are
rem  never touched.
rem ============================================================

cd /d "%~dp0"

echo ============================================================
echo   Video Metadata Tool - Stopping
echo ============================================================
echo.

set "FOUND=0"
call :stop_one "Backend" "logs\backend.pid"
call :stop_one "Frontend" "logs\frontend.pid"

echo.
if "!FOUND!"=="0" (
    echo Nothing to stop - the Video Metadata Tool is not running
    echo ^(no PID files were found in the logs folder^).
) else (
    echo Done. The Video Metadata Tool has been stopped.
)
echo.
pause
exit /b 0

rem ------------------------------------------------------------
rem  :stop_one  %~1 = display name   %~2 = PID file path
rem ------------------------------------------------------------
:stop_one
set "SVC_NAME=%~1"
set "PID_FILE=%~2"
if not exist "%PID_FILE%" (
    echo [%SVC_NAME%] Not running ^(no PID file^).
    goto :eof
)
set /a FOUND+=1
set "SVC_PID="
set /p SVC_PID=<"%PID_FILE%"
if not defined SVC_PID (
    echo [%SVC_NAME%] PID file was empty - cleaning it up.
    del "%PID_FILE%" >nul 2>&1
    goto :eof
)
rem Validate that the PID is a plain number before using it
echo !SVC_PID!| findstr /R "^[0-9][0-9]*$" >nul
if errorlevel 1 (
    echo [%SVC_NAME%] PID file contained invalid data - cleaning it up.
    del "%PID_FILE%" >nul 2>&1
    goto :eof
)
tasklist /FI "PID eq !SVC_PID!" /NH 2>nul | findstr /C:"!SVC_PID!" >nul
if errorlevel 1 (
    echo [%SVC_NAME%] Process !SVC_PID! is no longer running - cleaning up stale PID file.
    del "%PID_FILE%" >nul 2>&1
    goto :eof
)
echo [%SVC_NAME%] Stopping process !SVC_PID! and its child processes...
rem First ask nicely, then force if it is still alive.
taskkill /PID !SVC_PID! /T >nul 2>&1
timeout /t 2 >nul
tasklist /FI "PID eq !SVC_PID!" /NH 2>nul | findstr /C:"!SVC_PID!" >nul
if not errorlevel 1 (
    taskkill /PID !SVC_PID! /T /F >nul 2>&1
    timeout /t 1 >nul
)
tasklist /FI "PID eq !SVC_PID!" /NH 2>nul | findstr /C:"!SVC_PID!" >nul
if not errorlevel 1 (
    echo [%SVC_NAME%] WARNING: process !SVC_PID! could not be stopped.
    echo              You can end it manually in Task Manager.
) else (
    echo [%SVC_NAME%] Stopped.
)
del "%PID_FILE%" >nul 2>&1
goto :eof
