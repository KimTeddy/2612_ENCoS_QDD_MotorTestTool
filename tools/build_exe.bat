@echo off
rem Builds a standalone Windows app folder (no Python needed on the target PC):
rem   dist\ENCoSMotor\ENCoSMotor.exe       (GUI)
rem   dist\ENCoSMotor\encos-cli.exe        (CLI)
rem Copy the whole dist\ENCoSMotor folder to the other PC.
setlocal
cd /d "%~dp0.."
call "%~dp0setup_env.bat" || exit /b 1
where uv >nul 2>nul
if not errorlevel 1 (
    uv pip install --python .venv pyinstaller || exit /b 1
) else (
    ".venv\Scripts\python.exe" -m pip install pyinstaller || exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean tools\encos.spec || exit /b 1
echo.
echo [build] Done: dist\ENCoSMotor\ENCoSMotor.exe
