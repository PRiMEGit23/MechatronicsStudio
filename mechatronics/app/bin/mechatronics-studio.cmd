@echo off
rem Mechatronics Studio (source install). Double-click to start. Uses pythonw so no console window stays open.
set "HERE=%~dp0.."
set "PYTHONPATH=%HERE%;%PYTHONPATH%"
where pythonw >nul 2>nul && (start "" pythonw -m studio %*) || (python -m studio %*)
