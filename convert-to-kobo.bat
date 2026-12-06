@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0convert-to-kobo.ps1" %*
exit /b %ERRORLEVEL%
