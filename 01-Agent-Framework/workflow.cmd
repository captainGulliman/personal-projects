@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "runner=D:\ds\resources\runtime\primary-runtime\dependencies\python\python.exe"
if not exist "%runner%" exit /b 3
"%runner%" -I -B -X utf8 "%~dp0main.py" %*
exit /b %errorlevel%
