@echo off
rem Start the release build with the staged bundle (target\mechatronics-stage\mechatronics).
rem Build first: cargo build --release --locked -p solidcraft -p solidcraft-cli --bins
title Mechatronics Studio - dev run
set "MECHATRONICS_HOME=%~dp0target\mechatronics-stage\mechatronics"
set "RUST_BACKTRACE=1"
if not exist "%MECHATRONICS_HOME%\app" (
  echo The bundle is not staged: %MECHATRONICS_HOME%
  pause
  exit /b 1
)
if not exist "%~dp0target\release\solidcraft.exe" (
  echo target\release\solidcraft.exe is missing. Build it first.
  pause
  exit /b 1
)
"%~dp0target\release\solidcraft.exe" %*
if errorlevel 1 pause
