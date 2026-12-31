@echo off
setlocal
if /i "%~1"=="--console" goto console
"%~dp0core\app\runtime\python.exe" -IBu -X utf8 "%~dp0install13.py" window
exit /b %errorlevel%
:console
"%~dp0core\app\runtime\python.exe" -IBu -X utf8 "%~dp0install13.py" install
set "result=%errorlevel%"
pause
exit /b %result%
