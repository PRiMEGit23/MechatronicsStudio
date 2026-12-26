@echo off
rem Double-click: runs the whole test in Windows Sandbox. Nothing is installed on this computer.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
pause
