@echo off
rem Double-click: start the local model if needed, then open Mechatronics Studio with the engineering team ready.
call "%~dp0sc-eng-team.cmd" studio %*
if errorlevel 1 pause
