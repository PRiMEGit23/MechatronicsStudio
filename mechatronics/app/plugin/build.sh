#!/usr/bin/env bash
# Build the Mechatronics Mechatronics Studio plugin: C -> wasm32 core module -> WebAssembly component -> .zip
set -euo pipefail
cd "$(dirname "$0")"
python3 spec.py
[ -d gen ] || wit-bindgen c wit --world panel-plugin --out-dir gen
ZIG="python3 -m ziglang"
$ZIG cc -target wasm32-wasi -O2 -I.  -Wl,--no-entry -Wl,--export-dynamic -mexec-model=reactor \
    -o build/core.wasm gen/panel_plugin.c plugin.c build/describe.c gen/panel_plugin_component_type.o
wasm-tools component new build/core.wasm -o build/mechatronics.wasm
wasm-tools validate build/mechatronics.wasm
rm -rf build/pkg && mkdir -p build/pkg/mechatronics
cp build/plugin.json build/mechatronics.wasm build/pkg/mechatronics/
cp -r build/layouts build/pkg/mechatronics/
(cd build/pkg && rm -f ../mechatronics.zip && zip -qr ../mechatronics.zip mechatronics)
echo "built build/mechatronics.zip ($(stat -c%s build/mechatronics.zip) bytes)"
