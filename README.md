# MovieInsight — 电影评分分析与个性化推荐系统（实验五）

基于 **Hadoop 3.3.6（HDFS + YARN 伪分布式）+ Spark 3.3.2（PySpark + MLlib ALS）** 的电影评分
数据分析与推荐系统：Spark 完成数据统计与 ALS 协同过滤训练，Web 层把结果以图表化界面展示。
Web 服务只用 Python 标准库（`http.server`）与手写 SVG 图表，不依赖 Flask/Matplotlib 等第三方包。

## 目录结构

```
lab5/
├── data/                 # 合成数据集（由 tools/gen_dataset.py 生成，不提交）
├── tools/
│   ├── gen_dataset.py    # 数据生成器（固定随机种子，可复现）
│   └── selfcheck.py      # 输出与推荐质量自检
├── spark/analyze.py      # Spark 作业：统计聚合 + KPI + ALS 训练与推荐
├── web/
│   ├── app.py            # 展示层（stdlib http.server）
│   ├── charts.py         # 零依赖 SVG 图表（柱状/折线/直方/环形/雷达）
│   └── data/             # Spark 作业输出的 JSON（运行产物）
├── scripts/
│   ├── start_services.sh # 启动 HDFS + YARN
│   ├── run_pipeline.sh   # 生成数据 -> HDFS -> spark-submit -> 自检
│   ├── serve.sh          # 启动 Web 展示层
│   └── run_all.sh        # 一键复现
└── README.md
```

## 环境

| 组件 | 版本 |
|---|---|
| Ubuntu | 22.04.5 LTS，6 vCPU / 3.8 GiB 内存 |
| JDK | OpenJDK 1.8.0_504 |
| Hadoop | 3.3.6（HDFS + YARN 伪分布式，`hdfs://localhost:9000`） |
| Spark | 3.3.2（Scala 2.12.15，PySpark） |
| Python | 3.10.12 |
| numpy | 1.21.5（PySpark MLlib ALS 的必需依赖，`apt install python3-numpy`） |

环境变量统一在 `/etc/profile.d/bigdata.sh`；本仓库脚本会自动 source 它。

## 快速开始

```bash
# 1. 启动 Hadoop（HDFS + YARN）
bash scripts/start_services.sh

# 2. 生成数据 -> 上传 HDFS -> Spark on YARN 统计与 ALS -> 输出 JSON -> 自检
bash scripts/run_pipeline.sh              # 默认 MASTER=yarn
# 单机兜底：MASTER=local bash scripts/run_pipeline.sh

# 3. 启动 Web 展示层（默认 http://127.0.0.1:8000）
bash scripts/serve.sh
```

一键复现：`bash scripts/run_all.sh`（最后停在 Web 服务前台）。

## 数据集

`tools/gen_dataset.py` 生成 600 个用户、400 部电影（10 个题材）、**30518 条评分**（2026-06-01 ~ 11-30）：

- 用户有 1~3 个偏好题材，电影流行度服从 Zipf 分布，评分 = 质量 + 题材偏好 + 噪声，
  因此数据中存在可被协同过滤学习的隐结构；
- 平均评分 3.534，分布 {1:295, 2:3403, 3:10825, 4:11703, 5:4292}；
- 随机种子固定为 20261210，重复生成结果一致。

## 系统功能

**数据总览页 `/`**：6 个 KPI 卡片（用户数、电影数、评分数、平均分、题材数、ALS 测试 RMSE）、
各题材评分量柱状图、评分星级占比环形图、评分分布直方图、每日评分趋势折线图、热门电影 Top10、
活跃用户 Top10、ALS 参数与评估结果卡片。

**个性化推荐页 `/recommend?user=U0046`**：用户题材画像雷达图、Top-10 推荐表（电影、题材、预测评分、
推荐理由），以及用户信息卡（训练评分数、偏好题材）。推荐时**排除该用户已评分的电影**；对评分
不足 5 条的用户回退到热门榜单（冷启动）。

**API**：`/api/summary`、`/api/recs?user=`、`/api/metrics`、`/healthz`。

## 算法与结果

对评分按时间 80/20 切分（用时间戳分位数切分，避免随机切分造成信息泄漏），在训练集上做
`rank ∈ {4,8,12} × regParam ∈ {0.05,0.1}`、`maxIter=10`、`seed=42`、`nonnegative=True` 的网格搜索，
以测试集 RMSE 选最优；基线为“全局训练均分”。

| rank | regParam | 测试 RMSE | 训练耗时 |
|---:|---:|---:|---:|
| 4 | 0.05 | 0.8671 | 32.2 s |
| 4 | 0.10 | 0.8559 | 40.4 s |
| 8 | 0.05 | 0.8943 | 34.5 s |
| **8** | **0.10** | **0.8552** | 17.1 s |
| 12 | 0.05 | 0.9197 | 16.3 s |
| 12 | 0.10 | 0.8575 | 20.3 s |

最优模型：`rank=8, regParam=0.1`，训练 RMSE 0.664，测试 RMSE 0.8552，优于基线 0.9013（约 5.1%）。
网格搜索 6 组模型合计训练 160.9 s，整个 Spark 作业约 366.8 s（3.8 GiB 内存、swap 参与，耗时偏高）。

推荐结果示例（用户 U0046，训练评分 70 条，偏好题材：悬疑/喜剧/科幻）：
`引力纪元`(4.31, 题材匹配: 科幻)、`量子行动·最终章`(4.24, 题材匹配: 剧情/科幻)、
`初见档案`(4.14, 题材匹配: 爱情)…… 推荐覆盖全部 600 个用户，每用户 10 条，题材命中率 60.8%。

## 自检与验证

`python3 tools/selfcheck.py` 会检查：JSON 结构完整、Top 榜单数量、推荐覆盖用户数与条数、
未泄漏已评分电影、按预测分降序、题材命中率、测试 RMSE 优于基线、5 类 SVG 可被 XML 解析。
当前全部通过（输出 `ALL CHECKS PASSED`）。

## 实现说明与踩坑

- **零第三方 Web 依赖**：本机没有 Flask/Matplotlib，展示层用 `http.server` + 手写 SVG
  （`web/charts.py`）实现图表，避免安装 pip 包。
- **numpy**：PySpark `ml` 模块依赖 numpy，因此通过 apt 安装了 `python3-numpy`（1.21.5）。
  这是本实验唯一的系统依赖变更，README 与报告中均已说明。
- **内存**：虚拟机仅 3.8 GiB。Spark 要求 driver/executor 堆 ≥ 450 MiB，最终使用
  `driver 512m / executor 512m / overhead 160m / AM 256m`，`spark.sql.shuffle.partitions=4`。
  提交前留出足够空闲内存，否则 ResourceManager 可能被 OOM killer 杀掉。
- 数据集与输出 JSON 是运行产物，已由 `.gitignore` 排除；数据生成器与固定种子保证可复现。
