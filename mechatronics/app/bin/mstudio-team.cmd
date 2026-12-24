@echo off
rem The team on the command line: mstudio-team doctor, setup-lmstudio, ask "..."
set "HERE=%~dp0.."
if "%MSTUDIO_TEAM_PYTHON%"=="" (set "PY=python") else (set "PY=%MSTUDIO_TEAM_PYTHON%")
if exist "%HERE%\..\python\python.exe" if "%MSTUDIO_TEAM_PYTHON%"=="" set "PY=%HERE%\..\python\python.exe"
set "PYTHONPATH=%HERE%;%PYTHONPATH%"
"%PY%" -m mstudio_team %*
