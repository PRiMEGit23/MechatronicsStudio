@echo off
rem Launcher for Mechatronics Studio on Windows: Add agent… → Custom command → C:\path\to\bin\mstudio-agent.cmd
set "HERE=%~dp0.."
if "%MSTUDIO_TEAM_PYTHON%"=="" (set "PY=python") else (set "PY=%MSTUDIO_TEAM_PYTHON%")
set "PYTHONPATH=%HERE%;%PYTHONPATH%"
"%PY%" -m team_agent %*
