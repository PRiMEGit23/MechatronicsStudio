#!/usr/bin/env bash
# start_brain.sh — launch llama-server for the Mechatronics Engineer Agent (16 GB VRAM profile)
#
# Usage:  MODEL=~/models/Qwen4-35B-A3B-Q4_K_M.gguf ./start_brain.sh
# Env overrides: LLAMA_SERVER, MODEL, HOST, PORT, CTX, NGL, N_CPU_MOE, THREADS, EXTRA_ARGS
#
# Every optional flag is probed against `llama-server --help` first, so a build that
# lacks a flag (e.g. --lazy-mode, --spec-type) skips it with a warning instead of
# refusing to start. Required flags (-m, --port, --ctx-size, --jinja) are always passed.
set -euo pipefail

LLAMA_SERVER="${LLAMA_SERVER:-llama-server}"
MODEL="${MODEL:-$HOME/models/Qwen4-35B-A3B-Q4_K_M.gguf}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8080}"
CTX="${CTX:-65536}"
NGL="${NGL:-99}"                 # offload all layers; MoE experts are pushed back to CPU below
N_CPU_MOE="${N_CPU_MOE:-16}"     # MoE layers whose experts stay in RAM; lower = faster, more VRAM
THREADS="${THREADS:-$(nproc 2>/dev/null || echo 8)}"
EXTRA_ARGS="${EXTRA_ARGS:-}"

command -v "$LLAMA_SERVER" >/dev/null 2>&1 || { echo "ERROR: $LLAMA_SERVER not found in PATH"; exit 1; }
[[ -f "$MODEL" ]] || { echo "ERROR: model not found: $MODEL"; exit 1; }

HELP="$("$LLAMA_SERVER" --help 2>&1 || true)"
has() { grep -qE -- "(^|[ ,])$1([ ,=]|$)" <<<"$HELP"; }

ARGS=(-m "$MODEL" --host "$HOST" --port "$PORT" --ctx-size "$CTX" --jinja -t "$THREADS")

opt() {  # opt <flag> [values...]  -> append only if supported
  local flag="$1"; shift
  if has "$flag"; then ARGS+=("$flag" "$@"); else echo "  [skip] $flag not supported by this llama-server build"; fi
}

echo "Probing llama-server flags..."
opt -ngl "$NGL"
opt --load-mode mmap              # memory-map weights (fast start, OS page cache)
opt --lazy-mode on                # lazy tensor loading
opt -ot "per_layer_token_embd=CPU"  # keep per-layer token embeddings in system RAM
opt --n-cpu-moe "$N_CPU_MOE"      # MoE expert tensors of the first N layers on CPU (fits 35B-A3B in 16 GB)
opt -ctk q8_0                     # 8-bit K cache
opt -ctv q8_0                     # 8-bit V cache (needs flash-attn)
opt --flash-attn on
opt --spec-type draft-mtp         # multi-token-prediction self-speculation
opt --spec-draft-n-max 2
opt --metrics

# shellcheck disable=SC2206
[[ -n "$EXTRA_ARGS" ]] && ARGS+=($EXTRA_ARGS)

echo
echo "Starting: $LLAMA_SERVER ${ARGS[*]}"
echo "OpenAI-compatible endpoint -> http://$HOST:$PORT/v1   (health: /health)"
echo "VRAM tuning: out-of-memory -> raise N_CPU_MOE or lower CTX; spare VRAM -> lower N_CPU_MOE."
exec "$LLAMA_SERVER" "${ARGS[@]}"
