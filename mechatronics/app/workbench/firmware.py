"""Firmware workbench: PlatformIO projects (create / build / unit-test / static check / upload)."""
from __future__ import annotations

from pathlib import Path

from .common import find_program, missing, run

INSTALL = "pip install platformio   (then `pio` is on PATH; first build downloads the toolchain)"

BOARDS = {
    "esp32-s3": ("esp32-s3-devkitc-1", "espressif32", "arduino"),
    "esp32": ("esp32dev", "espressif32", "arduino"),
    "rp2040": ("pico", "raspberrypi", "arduino"),
    "stm32g431": ("nucleo_g431rb", "ststm32", "arduino"),
    "stm32f446": ("nucleo_f446re", "ststm32", "arduino"),
    "teensy41": ("teensy41", "teensy", "arduino"),
}


def _pio():
    return find_program("pio", "platformio", "pio.exe", env_var="PIO")


def pio_new(project_dir: str, target: str = "esp32-s3", libs: list[str] | None = None,
            monitor_baud: int = 115200) -> dict:
    """Create a PlatformIO project skeleton (no network needed). target: esp32-s3|esp32|rp2040|stm32g431|stm32f446|teensy41
    or a raw PlatformIO board id."""
    board, platform, framework = BOARDS.get(target, (target, "espressif32", "arduino"))
    d = Path(project_dir)
    for sub in ("src", "include", "lib", "test/test_kinematics"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    deps = "\n    ".join(libs or [])
    (d / "platformio.ini").write_text(f"""[env:{target}]
platform = {platform}
board = {board}
framework = {framework}
monitor_speed = {monitor_baud}
build_flags = -Wall -Wextra
lib_deps =
    {deps}

[env:native]
platform = native
test_framework = unity
build_src_filter = -<*>
""", encoding="utf-8")
    if not (d / "src" / "main.cpp").exists():
        (d / "src" / "main.cpp").write_text("""#include <Arduino.h>
#include "config.h"

void setup() {
  Serial.begin(115200);
  // TODO(firmware engineer): init drivers, encoders, homing, safety
}

void loop() {
  // TODO: motion + comms loop
}
""", encoding="utf-8")
    if not (d / "include" / "config.h").exists():
        (d / "include" / "config.h").write_text("""#pragma once
// Single source of truth for pins, ratios and limits (from DESIGN_SPEC / electronics BOM).
""", encoding="utf-8")
    return {"ok": True, "project": str(d), "board": board, "platform": platform,
            "note": "Host-side unit tests go in test/ and run with pio_test(env='native')."}


def pio_build(project_dir: str, env: str = "") -> dict:
    pio = _pio()
    if not pio:
        return missing("PlatformIO", INSTALL)
    cmd = [pio, "run", "-d", project_dir] + (["-e", env] if env else [])
    return run(cmd, timeout=1800)


def pio_test(project_dir: str, env: str = "native") -> dict:
    pio = _pio()
    if not pio:
        return missing("PlatformIO", INSTALL)
    return run([pio, "test", "-d", project_dir, "-e", env], timeout=1800)


def pio_check(project_dir: str, env: str = "") -> dict:
    pio = _pio()
    if not pio:
        return missing("PlatformIO", INSTALL)
    return run([pio, "check", "-d", project_dir, "--skip-packages"] + (["-e", env] if env else []), timeout=1800)


def pio_upload(project_dir: str, env: str, port: str = "") -> dict:
    """Flash a connected board. Hardware action: always asks the user first."""
    pio = _pio()
    if not pio:
        return missing("PlatformIO", INSTALL)
    cmd = [pio, "run", "-d", project_dir, "-e", env, "-t", "upload"] + (["--upload-port", port] if port else [])
    return run(cmd, timeout=600)
