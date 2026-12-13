#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实验五自检：校验 Spark 输出、推荐质量与 SVG 图表合法性。

用法：
    python3 tools/selfcheck.py
退出码 0 表示全部通过；非 0 表示有检查项失败。
"""
import csv
import json
import os
import sys
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "web", "data")
sys.path.insert(0, os.path.join(BASE, "web"))
import charts  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        failures.append(name)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def valid_svg(svg):
    try:
        root = ET.fromstring(svg)
        return root.tag.endswith("svg") and len(list(root)) > 0
    except ET.ParseError:
        return False


def main():
    dash = load("dashboard.json")
    recs_doc = load("recs.json")
    metrics = load("metrics.json")

    # ---------- 结构 ----------
    for k in ("kpis", "genre_stats", "rating_hist", "daily", "top_movies", "active_users", "als"):
        check(f"dashboard 字段 {k}", k in dash)
    for k in ("best_rank", "best_regParam", "train_rmse", "test_rmse", "baseline_rmse", "grid"):
        check(f"metrics 字段 {k}", k in metrics)
    check("top_movies 数量为 10", len(dash["top_movies"]) == 10, str(len(dash["top_movies"])))
    check("genre 覆盖 10 类", len(dash["genre_stats"]) == 10, str(len(dash["genre_stats"])))
    check("评分分布 5 档", len(dash["rating_hist"]) == 5, str(len(dash["rating_hist"])))
    check("时间趋势非空", len(dash["daily"]) > 100, str(len(dash["daily"])))

    # ---------- 推荐 ----------
    users = recs_doc["users"]
    check("推荐覆盖全部用户", len(users) >= 500, str(len(users)))
    check("每位用户 10 条推荐", all(len(u["recs"]) == 10 for u in users),
          str(min(len(u["recs"]) for u in users)))

    rated = {}
    with open(os.path.join(BASE, "data", "ratings.csv"), encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rated.setdefault(row["userId"], set()).add(row["movieId"])
    leak = 0
    unsorted = 0
    for u in users:
        rs = u["recs"]
        if any(r["movieId"] in rated.get(u["userId"], set()) for r in rs):
            leak += 1
        scores = [r["predicted_rating"] for r in rs]
        if scores != sorted(scores, reverse=True):
            unsorted += 1
    check("推荐不含已评分电影", leak == 0, f"违规用户 {leak}")
    check("推荐按预测分降序", unsorted == 0, f"未排序用户 {unsorted}")

    match_ratio = []
    for u in users:
        if u.get("fallback"):
            continue
        top = set(u.get("top_genres", []))
        if not top:
            continue
        hit = sum(1 for r in u["recs"] if top & set(r["genres"].split("|")))
        match_ratio.append(hit / len(u["recs"]))
    avg_ratio = sum(match_ratio) / len(match_ratio) if match_ratio else 0
    check("推荐题材命中率 ≥ 60%", avg_ratio >= 0.6, f"{avg_ratio:.1%}")

    # ---------- 算法有效性 ----------
    check("ALS 测试 RMSE 优于基线",
          metrics["test_rmse"] < metrics["baseline_rmse"],
          f'{metrics["test_rmse"]:.4f} < {metrics["baseline_rmse"]:.4f}')
    check("网格搜索不少于 6 组", len(metrics["grid"]) >= 6, str(len(metrics["grid"])))
    check("最优参数已落盘", metrics["best_rank"] in (4, 8, 12))

    # ---------- SVG 图表 ----------
    genre_items = [(g["genre"], g["count"]) for g in dash["genre_stats"]]
    hist_items = [(f'{h["rating"]} 星', h["count"]) for h in dash["rating_hist"]]
    daily_items = [(x["date"][5:], x["count"]) for x in dash["daily"]]
    sample_prof = next(u["genre_profile"] for u in users if u.get("genre_profile"))
    radar_items = sorted(sample_prof.items(), key=lambda kv: -kv[1])[:6]
    for name, svg in (
        ("bar_chart", charts.bar_chart(genre_items)),
        ("histogram", charts.histogram(hist_items)),
        ("line_chart", charts.line_chart(daily_items)),
        ("donut_chart", charts.donut_chart(hist_items)),
        ("radar_chart", charts.radar_chart(radar_items)),
    ):
        check(f"SVG {name} 合法", valid_svg(svg))

    print("-" * 50)
    if failures:
        print(f"FAILED: {len(failures)} 项 -> {failures}")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
