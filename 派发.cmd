@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if "%~1"=="" goto usage
set "mode=read"
if /i "%~2"=="write" set "mode=write"
if not "%~2"=="" if /i not "%~2"=="read" if /i not "%~2"=="write" goto usage
if not "%~3"=="" if /i not "%~3"=="cli" goto usage
"D:\ds\resources\runtime\primary-runtime\dependencies\python\python.exe" -I -B -X utf8 "%~dp0main.py" dispatch "%~1" --mode %mode%
exit /b %errorlevel%
:usage
echo Usage: "%~nx0" TASK_ID [read or write]
exit /b 2
