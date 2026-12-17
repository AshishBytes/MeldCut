@echo off
setlocal
cd /d "%~dp0"

powershell.exe -NoProfile -Command "$deadline = (Get-Date).AddSeconds(10); while ((Get-Date) -lt $deadline) { try { $health = Invoke-RestMethod 'http://127.0.0.1:8766/api/health' -TimeoutSec 5; if ($health.application -eq 'MeldCut' -and $health.status -eq 'ready') { exit 0 }; if ($health.application -eq 'AI Video Studio') { exit 2 } } catch {}; Start-Sleep -Milliseconds 250 }; exit 1" >nul 2>nul
if errorlevel 2 (
  echo An older AI Video Studio server is running on http://127.0.0.1:8766.
  echo Please close its window and re-run start.bat to launch MeldCut.
  pause
  exit /b 1
)
if not errorlevel 1 goto :reuse

if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo Python launcher "py" was not found. Install Python 3.11 or newer and try again.
    pause
    exit /b 1
  )
  py -3 -m venv .venv
  if errorlevel 1 goto :error
)

".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo This project requires Python 3.11 or newer. Recreate .venv with an updated Python installation.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -c "import fastapi, multipart, uvicorn, meldcut" >nul 2>nul
if errorlevel 1 (
  echo Installing the local web server dependencies...
  ".venv\Scripts\python.exe" -m pip install -e ".[web]"
  if errorlevel 1 goto :error
)

if not exist "node_modules\vite\bin\vite.js" (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo Node.js and npm are required to build the browser application.
    pause
    exit /b 1
  )
  echo Installing the browser application dependencies...
  call npm install --no-audit --no-fund
  if errorlevel 1 goto :error
)

where npm >nul 2>nul
if errorlevel 1 (
  echo Node.js and npm are required to build the browser application.
  pause
  exit /b 1
)

call npm run web:build
if errorlevel 1 goto :error

rem A second check closes the race where an existing server becomes ready during the build.
powershell.exe -NoProfile -Command "try { $health = Invoke-RestMethod 'http://127.0.0.1:8766/api/health' -TimeoutSec 5; if ($health.application -eq 'MeldCut' -and $health.status -eq 'ready') { exit 0 } } catch {}; exit 1" >nul 2>nul
if not errorlevel 1 goto :reuse

start "" /b powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0scripts\open_web_when_ready.ps1"
echo MeldCut is starting at http://127.0.0.1:8766
echo Close this window to stop the local web server.
".venv\Scripts\python.exe" -m uvicorn meldcut.web.app:app --host 127.0.0.1 --port 8766
exit /b %errorlevel%

:reuse
start "" /b powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0scripts\open_web_when_ready.ps1"
exit /b 0

:error
echo Startup failed. Review the error above.
pause
exit /b 1
