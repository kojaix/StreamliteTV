#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${APP_DIR}"

# Flags de desempenho para o Chromium embutido (RPi5 / low-end)
export QTWEBENGINE_CHROMIUM_FLAGS="${QTWEBENGINE_CHROMIUM_FLAGS:---no-sandbox --disable-gpu-compositing --disable-features=TranslateUI --disable-background-networking --disable-sync --metrics-recording-only}"

echo "=== StreamLite (PyQt6 + Qt WebEngine) — modo desempenho ==="
exec python3 "${APP_DIR}/backend/prototype.py"
