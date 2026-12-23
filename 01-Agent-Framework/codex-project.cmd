@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "cli=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe"
if not exist "%cli%" set "cli=%USERPROFILE%\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe"
if not exist "%cli%" exit /b 3
set "probe="
if /i "%~1"=="check" set "probe=mcp get experiment_ds"
"%cli%" -c "mcp_servers.experiment_ds.command='D:\ds\resources\runtime\primary-runtime\dependencies\python\python.exe'" -c "mcp_servers.experiment_ds.args=['-I','-B','-X','utf8','D:\experiment\main.py','mcp']" -c "mcp_servers.experiment_ds.cwd='D:\experiment'" %probe%
exit /b %errorlevel%
