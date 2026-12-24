@echo off
rem Builds React UI (ui/ -> ds1_router_lock/web_dist) and standalone portable dist\Mawja.exe
setlocal
cd /d "%~dp0"

if not defined PYTHON_EXE set "PYTHON_EXE=py -3"
set "WORKPATH=build"

rem The author's machine keeps the venv, temp files and caches on another drive
if exist "A:\DevStack\venvs\ds1-router-lock\Scripts\python.exe" (
  set "PYTHON_EXE=A:\DevStack\venvs\ds1-router-lock\Scripts\python.exe"
  set "TEMP=A:\DevStack\tmp"
  set "TMP=A:\DevStack\tmp"
  set "PIP_CACHE_DIR=A:\DevStack\tmp\pip-cache"
  set "npm_config_cache=A:\DevStack\tmp\npm-cache"
  set "WORKPATH=A:\DevStack\tmp\pyinstaller-build"
) else (
  %PYTHON_EXE% -m pip install -q -r requirements.txt pyinstaller || exit /b 1
)

if not exist "%WORKPATH%" mkdir "%WORKPATH%"

echo [1/2] Building Mawja Web UI (React + Vite + Tailwind v4)...
pushd ui || exit /b 1
if not exist node_modules call npm ci || (popd & exit /b 1)
call npm run build || (popd & exit /b 1)
popd

if not exist "ds1_router_lock\web_dist\index.html" (
  echo [ERROR] Missing built frontend at ds1_router_lock\web_dist\index.html
  exit /b 1
)

echo [2/2] Packaging standalone portable dist\Mawja.exe (WebView2)...
%PYTHON_EXE% -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name Mawja ^
  --icon assets\icon.ico ^
  --add-data "assets\icon.ico;assets" ^
  --add-data "ds1_router_lock\web_dist;ds1_router_lock\web_dist" ^
  --collect-submodules tplinkrouterc6u ^
  --collect-submodules webview ^
  --collect-data webview ^
  --exclude-module customtkinter ^
  --exclude-module tkinter ^
  --exclude-module numpy ^
  --exclude-module scipy ^
  --exclude-module pandas ^
  --exclude-module matplotlib ^
  --exclude-module setuptools ^
  --exclude-module pkg_resources ^
  --exclude-module pytest ^
  --exclude-module unittest ^
  --workpath "%WORKPATH%" ^
  run.py || exit /b 1

echo [OK] Built portable executable: dist\Mawja.exe
endlocal
