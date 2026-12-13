#!/usr/bin/env bash
# 启动 Web 展示层（默认 http://127.0.0.1:8000）。
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 web/app.py
