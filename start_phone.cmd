@echo off
call "%~dp0start_windows.cmd" -PhoneSetup %*
exit /b %errorlevel%
