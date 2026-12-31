@echo off
setlocal
"%~dp0app\runtime\python.exe" -IBu -X utf8 "%~dp0tools\verify_files.py"
set "result=%errorlevel%"
if /i not "%~1"=="--batch" pause
exit /b %result%
