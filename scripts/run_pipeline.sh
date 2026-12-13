#!/usr/bin/env bash
# 端到端流水线：生成数据 -> 上传 HDFS -> Spark(YARN) 统计+ALS -> 生成本地 JSON。
#   MASTER=yarn  (默认，伪分布式)   MASTER=local (单机 Spark，兜底)
set -euo pipefail
cd "$(dirname "$0")/.."
. /etc/profile.d/bigdata.sh

MASTER="${MASTER:-yarn}"
IN_HDFS=/lab5/input
OUT_HDFS=/lab5/output

echo "[1/4] 生成合成数据集"
python3 tools/gen_dataset.py data

mkdir -p web/data output

if [ "$MASTER" = "local" ]; then
  INPUT_PATH="file://$PWD/data"
  SPARK_MASTER="local[2]"
  HDFS_ARG=""
  echo "[2/4] 跳过 HDFS 上传（local 模式）"
else
  echo "[2/4] 上传数据到 HDFS"
  hdfs dfs -mkdir -p "$IN_HDFS" "$OUT_HDFS"
  hdfs dfs -put -f data/movies.csv data/ratings.csv "$IN_HDFS/"
  INPUT_PATH="hdfs://localhost:9000$IN_HDFS"
  SPARK_MASTER="yarn"
  HDFS_ARG="hdfs://localhost:9000$OUT_HDFS"
fi

echo "[3/4] 提交 Spark 作业（$SPARK_MASTER）：统计聚合 + ALS 推荐"
if [ "$SPARK_MASTER" = "local" ]; then
  spark-submit --master local[2] --driver-memory 1g \
    --conf spark.sql.shuffle.partitions=4 \
    spark/analyze.py "$INPUT_PATH" web/data 2>&1 | tee output/spark-run.log
else
  spark-submit --master yarn --deploy-mode client \
    --conf spark.yarn.am.memory=320m --conf spark.yarn.am.cores=1 \
    --driver-memory 512m --executor-memory 384m --executor-cores 1 \
    --conf spark.executor.memoryOverhead=192m \
    --conf spark.driver.maxResultSize=256m \
    --conf spark.sql.shuffle.partitions=4 \
    spark/analyze.py "$INPUT_PATH" web/data "$HDFS_ARG" 2>&1 | tee output/spark-run.log
fi

echo "[4/4] 校验输出"
python3 tools/selfcheck.py
ls -lh web/data/
echo "[ok] 流水线完成，运行 scripts/serve.sh 启动 Web 展示层"
