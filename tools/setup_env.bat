@echo off
rem Creates .venv in the project root and installs requirements if missing.
rem Prefers uv (fast); falls back to the Python launcher "py" or "python".
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import serial, PySide6, pyqtgraph, numpy" >nul 2>nul && exit /b 0
    echo [setup] Installing missing packages...
    goto :install
)

echo [setup] Creating virtual environment (.venv)...
where uv >nul 2>nul
if not errorlevel 1 (
    uv venv .venv --python 3.12 || exit /b 1
    goto :install
)
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv || exit /b 1
    goto :install
)
where python >nul 2>nul
if not errorlevel 1 (
    python -m venv .venv || exit /b 1
    goto :install
)
echo [setup] Python 3.10+ not found. Install Python from https://www.python.org/ (check "Add to PATH")
echo         or install uv: https://docs.astral.sh/uv/
exit /b 1

:install
where uv >nul 2>nul
if not errorlevel 1 (
    uv pip install --python .venv -r requirements.txt || exit /b 1
) else (
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
)
echo [setup] Done.
exit /b 0
