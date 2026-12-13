#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成实验五使用的合成电影评分数据集（可复现）。

设计目标：
  * 400 部电影，覆盖 10 种题材；600 位用户各有 1~3 个偏好题材；
  * 约 3 万条评分，评分由「电影质量 + 用户题材偏好 + 噪声」决定，
    使推荐结果可验证（Top-10 应集中在用户偏好题材上）；
  * 时间戳分布在 2026-06-01 ~ 2026-11-30，含工作日/周末差异与缓慢增长趋势，
    供仪表盘画评分趋势图。

用法：
    python3 tools/gen_dataset.py [输出目录]
输出：
    <dir>/movies.csv   movieId,title,genres,year
    <dir>/ratings.csv  userId,movieId,rating,timestamp
"""
import csv
import os
import random
import sys
from datetime import datetime, timedelta

SEED = 20261210
N_USERS = 600
N_MOVIES = 400
START = datetime(2026, 6, 1)
DAYS = 183  # 6 月 1 日 ~ 11 月 30 日

GENRES = ["动作", "喜剧", "剧情", "科幻", "动画", "恐怖", "爱情", "悬疑", "纪录片", "犯罪"]

# 每个题材一组词，用于拼标题
WORDS = {
    "动作": ["极速", "烈焰", "铁血", "风暴", "雷霆", "暗影", "追猎", "破晓"],
    "喜剧": ["欢乐", "乌龙", "爆笑", "开心", "逗趣", "神奇", "糊涂", "欢喜"],
    "剧情": ["岁月", "人间", "归途", "长夜", "远方", "回望", "山河", "静水"],
    "科幻": ["星际", "量子", "深空", "机械", "时光", "银河", "引力", "未来"],
    "动画": ["森林", "云端", "小鹿", "星球", "奇幻", "飞行", "童话", "彩虹"],
    "恐怖": ["午夜", "迷雾", "幽宅", "惊魂", "暗门", "低语", "阴影", "诡屋"],
    "爱情": ["盛夏", "初见", "晚风", "心动", "樱花", "星语", "暖冬", "月光"],
    "悬疑": ["谜案", "无声", "线索", "第七", "密室", "迷雾", "碎影", "终局"],
    "纪录片": ["大地", "海洋", "文明", "万物", "山河", "四季", "微光", "足迹"],
    "犯罪": ["罪恶", "暗流", "边缘", "迷局", "黑金", "无声", "对峙", "余罪"],
}
SUFFIX = ["行动", "日记", "之歌", "之城", "计划", "密码", "传说", "档案", "纪元", "启示录"]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "data")
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    rnd = random.Random(SEED)

    # ---------- 电影 ----------
    movies = []
    used_titles = set()
    for i in range(1, N_MOVIES + 1):
        g1 = GENRES[i % len(GENRES)]
        g2 = GENRES[rnd.randrange(len(GENRES))] if rnd.random() < 0.35 else None
        genres = [g1] + ([g2] if g2 and g2 != g1 else [])
        year = rnd.randint(1990, 2024)
        while True:
            title = f"{rnd.choice(WORDS[g1])}{rnd.choice(SUFFIX)}"
            if title not in used_titles:
                used_titles.add(title)
                break
        if rnd.random() < 0.5:
            title = f"{title} {rnd.choice(['(上)', '(下)', '·重制版', '·最终章'])}".strip()
            title = title.replace(" ·", "·")
        quality = clamp(rnd.gauss(3.45, 0.55), 2.0, 4.9)
        popularity = 1.0 / (i ** 0.65) * rnd.uniform(0.7, 1.3)
        movies.append({
            "movieId": f"M{i:04d}", "title": title,
            "genres": "|".join(genres), "year": year,
            "quality": quality, "popularity": popularity, "genres_list": genres,
        })

    # ---------- 用户偏好 ----------
    users = []
    for u in range(1, N_USERS + 1):
        pref = rnd.sample(GENRES, rnd.randint(1, 3))
        users.append({"userId": f"U{u:04d}", "pref": pref})

    # ---------- 评分 ----------
    rows = []
    for user in users:
        pref = set(user["pref"])
        n = rnd.randint(20, 80)
        weights = []
        for m in movies:
            aff = 1.0 if pref & set(m["genres_list"]) else 0.0
            w = (0.6 + 3.2 * aff) * (m["popularity"] + 0.05) * rnd.uniform(0.6, 1.4)
            weights.append(w)
        chosen = set()
        while len(chosen) < n:
            pick = rnd.choices(movies, weights=weights, k=1)[0]
            chosen.add(pick["movieId"])
        for mid in chosen:
            m = next(mm for mm in movies if mm["movieId"] == mid)
            aff = 1.0 if pref & set(m["genres_list"]) else 0.0
            val = 0.95 + 0.60 * m["quality"] + 0.85 * aff + rnd.gauss(0, 0.70)
            rating = int(clamp(round(val), 1, 5))
            # 时间：越靠后越活跃，周末更多
            day = int(DAYS * (rnd.random() ** 0.82))
            date = START + timedelta(days=day)
            if date.weekday() >= 5 and rnd.random() < 0.35:
                date += timedelta(days=rnd.choice([-1, 1]))
            ts = date.replace(hour=rnd.randint(8, 23), minute=rnd.randint(0, 59),
                              second=rnd.randint(0, 59))
            rows.append((user["userId"], mid, rating, int(ts.timestamp())))

    rows.sort(key=lambda r: (r[0], r[3]))

    movies_path = os.path.join(out_dir, "movies.csv")
    ratings_path = os.path.join(out_dir, "ratings.csv")
    with open(movies_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["movieId", "title", "genres", "year"])
        for m in movies:
            w.writerow([m["movieId"], m["title"], m["genres"], m["year"]])
    with open(ratings_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["userId", "movieId", "rating", "timestamp"])
        w.writerows(rows)

    n_users = len({r[0] for r in rows})
    avg = sum(r[2] for r in rows) / len(rows)
    print(f"movies={len(movies)} users={n_users} ratings={len(rows)} avg_rating={avg:.3f}")
    print(f"wrote {movies_path}")
    print(f"wrote {ratings_path}")


if __name__ == "__main__":
    main()
