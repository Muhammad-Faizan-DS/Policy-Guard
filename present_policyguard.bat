@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0scripts\dev_v3.ps1" -Development -Presentation
if errorlevel 1 pause
