@echo off
call "%~dp0start_windows.cmd" -Update %*
exit /b %errorlevel%
