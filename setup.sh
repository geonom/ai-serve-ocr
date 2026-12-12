#!/usr/bin/env bash
# Set up the plugin: one environment (.venv) with FastAPI, RapidOCR and ONNX Runtime -- ready-made packages for macOS,
# Linux and Windows, no system packages, no root. RapidOCR's PP-OCR models come inside its package (~30 MB); nothing
# is downloaded when it runs. Needs uv (https://docs.astral.sh/uv/) or python3 with venv. Re-running is fine.
set -euo pipefail
cd "$(dirname "$0")"
if command -v uv >/dev/null; then
    [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
    uv pip install -q --python .venv/bin/python -r requirements.txt
else
    [ -x .venv/bin/python ] || python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
fi
echo "== check: RapidOCR loads"
.venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR(); print('RapidOCR ready')" 2>&1 | tail -1
