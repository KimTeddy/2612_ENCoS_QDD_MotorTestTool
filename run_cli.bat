@echo off
rem ENCoS Motor CLI launcher.  Examples:
rem   run_cli.bat ports
rem   run_cli.bat --port COM5 id
rem   run_cli.bat --port COM5 --id 1 query
rem   run_cli.bat --port COM5 --id 1 run --mode speed --value 10 --duration 5
setlocal
cd /d "%~dp0"
call "%~dp0tools\setup_env.bat" || exit /b 1
".venv\Scripts\python.exe" -m tools.cli %*
