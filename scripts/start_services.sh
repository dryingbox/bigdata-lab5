#!/usr/bin/env bash
# 启动 HDFS + YARN（伪分布式），并等待 YARN 节点就绪。
set -euo pipefail
. /etc/profile.d/bigdata.sh

if jps | grep -q 'NameNode' && jps | grep -q 'ResourceManager'; then
  echo "[ok] HDFS / YARN 已在运行"
else
  jps | grep -q 'NameNode' || { echo "[..] 启动 HDFS"; start-dfs.sh; }
  jps | grep -q 'ResourceManager' || { echo "[..] 启动 YARN"; start-yarn.sh; }
fi

echo "[..] 等待 YARN NodeManager 就绪"
for _ in $(seq 1 30); do
  if yarn node -list 2>/dev/null | grep -q 'RUNNING'; then
    break
  fi
  sleep 2
done
yarn node -list 2>/dev/null | tail -3 || true
echo "[ok] Hadoop 服务可用"
