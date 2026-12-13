#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实验五 Spark 作业：电影评分统计 + ALS 协同过滤推荐。

输入（HDFS 或本地目录，含 movies.csv 与 ratings.csv）：
    <input>/movies.csv   movieId,title,genres,year
    <input>/ratings.csv  userId,movieId,rating,timestamp
输出（本地 JSON，供 Web 层读取；同时写一份到 HDFS 作为平台侧产出）：
    <out>/dashboard.json  统计结果（KPI、题材、分布、趋势、榜单）
    <out>/recs.json       每位用户的 Top-10 推荐与题材画像
    <out>/metrics.json    ALS 调参与评估指标

用法：
    spark-submit --master yarn spark/analyze.py <input_dir> <out_dir> [hdfs_out_dir]
"""
import json
import os
import sys
import time

from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.recommendation import ALS
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window

RANKS = (4, 8, 12)
REGS = (0.05, 0.1)
MAX_ITER = 10
TOP_N = 10
COLD_START_MIN = 5


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def fnum(x, n=4):
    return None if x is None else round(float(x), n)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    in_dir, out_dir = sys.argv[1], sys.argv[2]
    hdfs_out = sys.argv[3] if len(sys.argv) > 3 else None
    t0 = time.time()

    spark = (SparkSession.builder
             .appName("lab5-movie-analytics")
             .config("spark.sql.shuffle.partitions", "4")
             .getOrCreate())
    spark.sparkContext.setLogLevel("WARN")

    ratings = (spark.read.option("header", "true").option("inferSchema", "true")
               .csv(f"{in_dir}/ratings.csv"))
    movies = (spark.read.option("header", "true").option("inferSchema", "true")
              .csv(f"{in_dir}/movies.csv"))
    ratings = ratings.withColumn("rating", F.col("rating").cast("int"))
    movies = movies.withColumn("year", F.col("year").cast("int"))
    ratings.cache()
    movies.cache()

    # ---------------- 1. 总体 KPI ----------------
    kpi = ratings.agg(
        F.count("*").alias("n_ratings"),
        F.round(F.avg("rating"), 3).alias("avg_rating"),
        F.countDistinct("userId").alias("n_users"),
        F.countDistinct("movieId").alias("n_movies"),
        F.min("timestamp").alias("ts_min"),
        F.max("timestamp").alias("ts_max"),
    ).first()
    kpi_ts = ratings.agg(
        F.date_format(F.from_unixtime(F.min("timestamp")), "yyyy-MM-dd").alias("d1"),
        F.date_format(F.from_unixtime(F.max("timestamp")), "yyyy-MM-dd").alias("d2"),
    ).first()

    # ---------------- 2. 题材维度 ----------------
    r_genres = (ratings.join(movies.select("movieId", "title", "genres"), "movieId")
                .withColumn("genre", F.explode(F.split("genres", "\\|"))))
    genre_rows = (r_genres.groupBy("genre")
                  .agg(F.count("*").alias("count"),
                       F.round(F.avg("rating"), 3).alias("avg_rating"),
                       F.countDistinct("movieId").alias("n_movies"))
                  .orderBy(F.col("count").desc())
                  .collect())
    genre_stats = [dict(r.asDict()) for r in genre_rows]

    # ---------------- 3. 评分分布 ----------------
    hist = [dict(r.asDict()) for r in
            ratings.groupBy("rating").count().orderBy("rating").collect()]

    # ---------------- 4. 时间趋势 ----------------
    daily = (ratings
             .withColumn("date", F.date_format(F.from_unixtime("timestamp"), "yyyy-MM-dd"))
             .groupBy("date")
             .agg(F.count("*").alias("count"),
                  F.round(F.avg("rating"), 3).alias("avg_rating"))
             .orderBy("date").collect())
    daily = [dict(r.asDict()) for r in daily]

    # ---------------- 5. 热门电影 / 活跃用户 ----------------
    top_movies_rows = (ratings.groupBy("movieId")
                       .agg(F.count("*").alias("n_ratings"),
                            F.round(F.avg("rating"), 3).alias("avg_rating"))
                       .filter(F.col("n_ratings") >= 20)
                       .orderBy(F.col("avg_rating").desc(), F.col("n_ratings").desc())
                       .limit(10).collect())
    movie_meta = {r["movieId"]: r for r in movies.select("movieId", "title", "genres", "year").collect()}
    top_movies = []
    for r in top_movies_rows:
        meta = movie_meta.get(r["movieId"])
        if not meta:
            continue
        top_movies.append({
            "movieId": r["movieId"], "title": meta["title"],
            "genres": meta["genres"], "year": meta["year"],
            "n_ratings": r["n_ratings"], "avg_rating": r["avg_rating"],
        })
    active_users = [dict(r.asDict()) for r in
                    ratings.groupBy("userId")
                    .agg(F.count("*").alias("n_ratings"),
                         F.round(F.avg("rating"), 3).alias("avg_rating"))
                    .orderBy(F.col("n_ratings").desc()).limit(10).collect()]

    # ---------------- 6. 用户题材画像 ----------------
    prof_rows = r_genres.groupBy("userId", "genre").count().collect()
    profiles = {}
    for r in prof_rows:
        d = profiles.setdefault(r["userId"], {})
        d[r["genre"]] = r["count"]

    # ---------------- 7. ALS 协同过滤 ----------------
    r2 = (ratings
          .withColumn("uid", F.regexp_extract("userId", r"U(\d+)", 1).cast("int"))
          .withColumn("mid", F.regexp_extract("movieId", r"M(\d+)", 1).cast("int")))
    threshold = r2.select(F.percentile_approx("timestamp", 0.8).alias("t")).first()["t"]
    train = r2.filter(F.col("timestamp") < threshold).cache()
    test = r2.filter(F.col("timestamp") >= threshold).cache()
    n_train, n_test = train.count(), test.count()

    evaluator = RegressionEvaluator(metricName="rmse", labelCol="rating",
                                    predictionCol="prediction")
    avg_train = train.agg(F.avg("rating")).first()[0]
    baseline_rmse = evaluator.evaluate(
        test.withColumn("prediction", F.lit(float(avg_train))))

    grid = []
    best = None
    for rank in RANKS:
        for reg in REGS:
            t = time.time()
            als = ALS(userCol="uid", itemCol="mid", ratingCol="rating",
                      rank=rank, regParam=reg, maxIter=MAX_ITER,
                      seed=42, nonnegative=True, coldStartStrategy="drop")
            model = als.fit(train)
            rmse = evaluator.evaluate(model.transform(test))
            sec = round(time.time() - t, 2)
            grid.append({"rank": rank, "regParam": reg, "test_rmse": fnum(rmse), "fit_seconds": sec})
            print(f"[ALS] rank={rank} reg={reg} test_rmse={rmse:.4f} ({sec}s)")
            if best is None or rmse < best[0]:
                best = (rmse, rank, reg, model)
    best_rmse, best_rank, best_reg, best_model = best
    train_rmse = evaluator.evaluate(best_model.transform(train))

    # 冷启动用户（训练集评分少于 COLD_START_MIN 条）用热门榜单兜底
    train_counts = {r["uid"]: r["count"] for r in
                    train.groupBy("uid").agg(F.count("*").alias("count")).collect()}
    cold_users = {u for u, c in train_counts.items() if c < COLD_START_MIN}

    pop_rows = (train.groupBy("mid")
                .agg(F.count("*").alias("n"), F.avg("rating").alias("avg"))
                .filter(F.col("n") >= 20)
                .orderBy(F.col("avg").desc(), F.col("n").desc())
                .limit(TOP_N).collect())
    pop = []
    for r in pop_rows:
        mid = r["mid"]
        movie_id = f"M{mid:04d}"
        meta = movie_meta.get(movie_id)
        if meta:
            pop.append({"movieId": movie_id, "title": meta["title"],
                        "genres": meta["genres"],
                        "predicted_rating": fnum(min(5.0, max(0.5, r["avg"])))})

    # 对所有用户 × 未评分电影预测，取 Top-N
    users_df = r2.select("uid").distinct()
    movies_df = r2.select("mid").distinct()
    rated = r2.select("uid", "mid").distinct()
    cand = users_df.crossJoin(movies_df).join(rated, ["uid", "mid"], how="left_anti")
    pred = (best_model.transform(cand)
            .filter(F.col("prediction").isNotNull() & ~F.isnan(F.col("prediction"))))
    w = Window.partitionBy("uid").orderBy(F.col("prediction").desc(), F.col("mid").asc())
    top_rows = (pred.withColumn("rn", F.row_number().over(w))
                .filter(F.col("rn") <= TOP_N)
                .orderBy("uid", "rn")
                .collect())

    rec_map = {}
    for r in top_rows:
        rec_map.setdefault(r["uid"], []).append(r)

    user_summaries = []
    for row in users_df.orderBy("uid").collect():
        uid = row["uid"]
        user_id = f"U{uid:04d}"
        prof = profiles.get(user_id, {})
        top_genres = [g for g, _ in sorted(prof.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
        is_cold = uid in cold_users
        recs = []
        if is_cold:
            for p in pop:
                recs.append(dict(p, reason="冷启动：热门高分推荐"))
        else:
            for r in rec_map.get(uid, []):
                movie_id = f"M{r['mid']:04d}"
                meta = movie_meta.get(movie_id)
                if not meta:
                    continue
                gset = set(meta["genres"].split("|"))
                hit = [g for g in top_genres if g in gset]
                reason = f"题材匹配：{'/'.join(hit)}" if hit else "相似用户也喜欢"
                recs.append({
                    "movieId": movie_id, "title": meta["title"],
                    "genres": meta["genres"],
                    "predicted_rating": fnum(min(5.0, max(0.5, r["prediction"]))),
                    "reason": reason,
                })
        user_summaries.append({
            "userId": user_id, "n_ratings": train_counts.get(uid, 0),
            "top_genres": top_genres, "genre_profile": prof,
            "fallback": is_cold, "recs": recs,
        })

    metrics = {
        "best_rank": best_rank, "best_regParam": best_reg,
        "max_iter": MAX_ITER, "n_train": n_train, "n_test": n_test,
        "train_rmse": fnum(train_rmse), "test_rmse": fnum(best_rmse),
        "baseline_rmse": fnum(baseline_rmse),
        "grid": grid,
        "als_seconds": sum(g["fit_seconds"] for g in grid),
        "cold_start_users": len(cold_users),
    }
    dashboard = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "kpis": {
            "n_users": kpi["n_users"], "n_movies": kpi["n_movies"],
            "n_ratings": kpi["n_ratings"], "avg_rating": fnum(kpi["avg_rating"]),
            "n_genres": len({g["genre"] for g in genre_stats}),
            "date_range": f'{kpi_ts["d1"]} ~ {kpi_ts["d2"]}',
        },
        "genre_stats": genre_stats,
        "rating_hist": hist,
        "daily": daily,
        "top_movies": top_movies,
        "active_users": active_users,
        "als": {k: metrics[k] for k in
                ("best_rank", "best_regParam", "train_rmse", "test_rmse", "baseline_rmse")},
    }
    recs_doc = {"generated_at": dashboard["generated_at"], "users": user_summaries}

    write_json(os.path.join(out_dir, "dashboard.json"), dashboard)
    write_json(os.path.join(out_dir, "recs.json"), recs_doc)
    write_json(os.path.join(out_dir, "metrics.json"), metrics)

    if hdfs_out:
        for name, obj in (("dashboard", dashboard), ("recs", recs_doc), ("metrics", metrics)):
            spark.createDataFrame([(json.dumps(obj, ensure_ascii=False),)], ["value"]) \
                .write.mode("overwrite").text(f"{hdfs_out}/{name}")

    print("=" * 60)
    print(f"users={kpi['n_users']} movies={kpi['n_movies']} ratings={kpi['n_ratings']} "
          f"avg={kpi['avg_rating']}")
    print(f"genres={len(genre_stats)} top={genre_stats[0]['genre']}")
    print(f"ALS best rank={best_rank} reg={best_reg} test_rmse={best_rmse:.4f} "
          f"baseline_rmse={baseline_rmse:.4f}")
    print(f"recs users={len(user_summaries)} cold_start={len(cold_users)}")
    print(f"total_seconds={time.time() - t0:.1f}")
    print("=" * 60)
    spark.stop()


if __name__ == "__main__":
    main()
