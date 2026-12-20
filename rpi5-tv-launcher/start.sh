#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${APP_DIR}"

# Flags de desempenho para o Chromium embutido (RPi5 / low-end).
# GPU habilitada de propósito (Fase 1): sem --disable-gpu-compositing.
# Se o driver der problema, rode com STREAMLITE_NO_GPU=1 ./start.sh.
export QTWEBENGINE_CHROMIUM_FLAGS="${QTWEBENGINE_CHROMIUM_FLAGS:---no-sandbox --enable-gpu-rasterization --enable-oop-rasterization --disable-features=TranslateUI --disable-background-networking --disable-sync --metrics-recording-only}"

echo "=== StreamLite (PyQt6 + Qt WebEngine) — GPU habilitada, áudio liberado ==="
exec python3 "${APP_DIR}/backend/prototype.py"
