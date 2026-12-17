@echo off
rem ENCoS Motor GUI launcher.
rem First run: creates .venv and installs requirements (needs internet once).
rem Usage: run_gui.bat            (normal)
rem        run_gui.bat --sim      (virtual motor, no hardware)
setlocal
cd /d "%~dp0"
call "%~dp0tools\setup_env.bat" || goto :fail
".venv\Scripts\python.exe" -m encos_gui %*
if errorlevel 1 pause
goto :eof

:fail
echo.
echo [ERROR] Environment setup failed. See messages above.
pause
exit /b 1
