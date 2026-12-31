@echo off
setlocal
"%~dp0core\app\runtime\python.exe" -IBu -X utf8 "%~dp0install13.py" install
set "result=%errorlevel%"
pause
exit /b %result%
