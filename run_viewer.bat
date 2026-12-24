@echo off
rem ENCoS CSV viewer launcher (no motor needed).
rem First run: creates .venv and installs requirements (needs internet once).
rem Usage: run_viewer.bat              (empty window)
rem        run_viewer.bat file.csv     (or drop a CSV file onto this .bat)
setlocal
cd /d "%~dp0"
call "%~dp0tools\setup_env.bat" || goto :fail
".venv\Scripts\python.exe" -m encos_gui.viewer_app %*
if errorlevel 1 pause
goto :eof

:fail
echo.
echo [ERROR] Environment setup failed. See messages above.
pause
exit /b 1
