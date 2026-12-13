#!/usr/bin/env bash
# 一键复现：启动 Hadoop -> 跑 Spark 流水线 -> 启动 Web 展示层。
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/start_services.sh
MASTER="${MASTER:-yarn}" bash scripts/run_pipeline.sh
echo "[..] 流水线完成；Web 层地址 http://127.0.0.1:8000"
exec bash scripts/serve.sh
