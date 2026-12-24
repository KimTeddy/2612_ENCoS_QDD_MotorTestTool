@echo off
rem Builds two standalone Windows app folders (no Python needed on the target PC):
rem   dist\integrated\ENCoSMotor\   ENCoSMotor.exe (GUI with the CSV viewer tab), encos-cli.exe
rem   dist\separate\ENCoSMotor\     ENCoSMotor.exe (GUI without the viewer tab), ENCoSViewer.exe, encos-cli.exe
rem Copy a whole ENCoSMotor folder to the other PC.
setlocal
cd /d "%~dp0.."
call "%~dp0setup_env.bat" || exit /b 1
where uv >nul 2>nul
if not errorlevel 1 (
    uv pip install --python .venv pyinstaller || exit /b 1
) else (
    ".venv\Scripts\python.exe" -m pip install pyinstaller || exit /b 1
)
for %%V in (integrated separate) do (
    echo [build] %%V
    set "ENCOS_VARIANT=%%V"
    ".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --distpath "dist\%%V" --workpath "build\%%V" tools\encos.spec || exit /b 1
)
echo.
echo [build] Done: dist\integrated\ENCoSMotor\ENCoSMotor.exe, dist\separate\ENCoSMotor\ENCoSViewer.exe
