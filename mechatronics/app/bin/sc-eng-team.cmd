@echo off
rem Launcher for Mechatronics Studio on Windows: Add agent… → Custom command → C:\path\to\bin\sc-eng-team.cmd
set "HERE=%~dp0.."
if "%SC_TEAM_PYTHON%"=="" (set "PY=python") else (set "PY=%SC_TEAM_PYTHON%")
set "PYTHONPATH=%HERE%;%PYTHONPATH%"
"%PY%" -m team_agent %*
