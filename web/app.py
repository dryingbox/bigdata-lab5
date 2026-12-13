#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实验五 Web 展示层：电影评分分析与个性化推荐系统。

只依赖 Python 标准库（http.server + 手写 SVG），无需 Flask/matplotlib。
启动：
    python3 web/app.py            # 默认 8000 端口
    PORT=8080 python3 web/app.py
路由：
    /                     仪表盘（KPI、图表、榜单、算法评估）
    /recommend?user=U0001 用户画像 + Top-10 推荐
    /api/summary          仪表盘 JSON
    /api/recs?user=U0001  推荐 JSON（不带 user 返回全部）
    /api/metrics          ALS 指标 JSON
    /healthz              健康检查
"""
import html
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import charts  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "127.0.0.1")

_cache = {}


def load_json(name):
    path = os.path.join(DATA_DIR, name)
    st = os.stat(path)
    key = (st.st_mtime, st.st_size)
    if _cache.get(name + ":key") != key:
        with open(path, encoding="utf-8") as f:
            _cache[name] = json.load(f)
        _cache[name + ":key"] = key
    return _cache[name]


def e(v):
    return html.escape(str(v))


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f4f6fb;color:#1f2937;font-family:'Noto Sans CJK SC','Noto Sans SC','AR PL UMing CN','Microsoft YaHei',sans-serif;font-size:14px}
a{color:#2563eb;text-decoration:none}
header{position:sticky;top:0;z-index:9;background:rgba(255,255,255,.94);border-bottom:1px solid #e5e7eb;backdrop-filter:blur(8px)}
.wrap{max-width:1240px;margin:0 auto;padding:0 24px}
.nav{display:flex;align-items:center;gap:28px;height:60px}
.brand{font-size:17px;font-weight:700;color:#111827;letter-spacing:.2px}
.brand span{color:#2563eb}
.nav a{padding:6px 2px;color:#4b5563;font-weight:500}
.nav a.active{color:#2563eb;border-bottom:2px solid #2563eb}
.nav .spacer{flex:1}
.nav .meta{color:#9ca3af;font-size:12px}
h1{font-size:22px;margin:26px 0 4px}
h2{font-size:16px;margin:0 0 14px;color:#111827}
.sub{color:#6b7280;margin:0 0 18px;font-size:13px}
.cards{display:grid;grid-template-columns:repeat(6,1fr);gap:14px;margin:18px 0 22px}
.card{background:#fff;border:1px solid #e8ecf3;border-radius:14px;padding:14px 16px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card .k{color:#6b7280;font-size:12px;margin-bottom:6px}
.card .v{font-size:23px;font-weight:700;color:#111827}
.card .v small{font-size:12px;color:#9ca3af;font-weight:500;margin-left:3px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.grid3{display:grid;grid-template-columns:1.15fr .85fr;gap:18px}
.panel{background:#fff;border:1px solid #e8ecf3;border-radius:14px;padding:18px 20px 12px;box-shadow:0 1px 2px rgba(16,24,40,.04);margin-bottom:18px}
.panel .hd{display:flex;align-items:baseline;justify-content:space-between;margin-bottom:8px}
.panel .hd .tip{color:#9ca3af;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{color:#6b7280;font-weight:600;text-align:left;padding:8px 8px;border-bottom:1px solid #eef1f6;white-space:nowrap}
td{padding:8px 8px;border-bottom:1px solid #f3f5f9;vertical-align:middle}
tr:last-child td{border-bottom:none}
.rank{display:inline-flex;width:22px;height:22px;border-radius:50%;background:#eef2ff;color:#2563eb;align-items:center;justify-content:center;font-weight:700;font-size:12px}
.rank.top{background:#2563eb;color:#fff}
.tag{display:inline-block;background:#f1f5f9;color:#475569;border-radius:6px;padding:1px 7px;font-size:12px;margin-right:4px}
.score{font-weight:700;color:#ea580c}
.minibar{display:block;width:100%;height:6px;background:#eef2f7;border-radius:4px;overflow:hidden;margin-top:4px}
.minibar-fill{display:block;height:100%;border-radius:4px}
select{padding:8px 12px;border:1px solid #d7dce6;border-radius:10px;background:#fff;font-size:13px;color:#111827;font-family:inherit}
.btn{display:inline-block;padding:8px 14px;border-radius:10px;background:#2563eb;color:#fff;font-size:13px;border:none;cursor:pointer}
.note{background:#fffbeb;border:1px solid #fde68a;color:#92400e;border-radius:10px;padding:10px 14px;font-size:13px;margin:10px 0}
.foot{color:#9ca3af;font-size:12px;text-align:center;padding:26px 0 36px}
@media(max-width:1000px){.cards{grid-template-columns:repeat(3,1fr)}.grid2,.grid3{grid-template-columns:1fr}}
"""


def page(title, active, body):
    nav = [
        ("/", "数据总览", active == "dash"),
        ("/recommend", "个性化推荐", active == "rec"),
    ]
    links = "".join(
        f'<a class="{"active" if on else ""}" href="{href}">{label}</a>'
        for href, label, on in nav)
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · MovieInsight</title><style>{CSS}</style></head>
<body>
<header><div class="wrap"><div class="nav">
  <div class="brand">Movie<span>Insight</span></div>
  {links}<div class="spacer"></div>
  <div class="meta">Spark on YARN · ALS 协同过滤</div>
</div></div></header>
<main class="wrap">{body}
<div class="foot">实验五 · 基于 Hadoop/Spark 的电影评分分析与个性化推荐系统 · 数据为合成数据集</div>
</main></body></html>"""


def fmt_int(v):
    try:
        return f"{int(v):,}"
    except (TypeError, ValueError):
        return e(v)


def render_dashboard():
    d = load_json("dashboard.json")
    k = d["kpis"]
    m = d.get("als", {})
    cards = [
        ("用户数", fmt_int(k["n_users"]), "位"),
        ("电影数（有评分）", fmt_int(k["n_movies"]), "部"),
        ("评分记录", fmt_int(k["n_ratings"]), "条"),
        ("平均评分", f'{k["avg_rating"]:.2f}', "/ 5"),
        ("题材数", fmt_int(k["n_genres"]), "类"),
        ("ALS 测试 RMSE", f'{m.get("test_rmse", 0):.4f}', ""),
    ]
    card_html = "".join(
        f'<div class="card"><div class="k">{e(a)}</div>'
        f'<div class="v">{e(b)}<small>{e(c)}</small></div></div>'
        for a, b, c in cards)

    genre_items = [(g["genre"], g["count"]) for g in d["genre_stats"]]
    hist_items = [(f'{h["rating"]} 星', h["count"]) for h in d["rating_hist"]]
    daily_items = [(x["date"][5:], x["count"]) for x in d["daily"]]

    genre_bar = charts.bar_chart(genre_items, y_label="各题材评分数")
    rating_donut = charts.donut_chart(hist_items, center_label="评分星级")
    rating_hist = charts.histogram(hist_items, y_label="评分记录数")
    trend_line = charts.line_chart(daily_items, y_label="每日评分数")

    max_avg = max((x["avg_rating"] for x in d["top_movies"]), default=5)
    movie_rows = "".join(
        f'<tr><td><span class="rank {"top" if i == 1 else ""}">{i}</span></td>'
        f'<td>{e(x["title"])}<div style="color:#9ca3af;font-size:12px">'
        f'{e(x["movieId"])} · {e(x["year"])}</div></td>'
        f'<td>{e(x["genres"].replace("|", " / "))}</td>'
        f'<td><span class="score">{x["avg_rating"]:.2f}</span>'
        f'{charts.stat_bar(x["avg_rating"], max_avg)}</td>'
        f'<td>{fmt_int(x["n_ratings"])}</td></tr>'
        for i, x in enumerate(d["top_movies"], 1))
    user_rows = "".join(
        f'<tr><td><span class="rank {"top" if i == 1 else ""}">{i}</span></td>'
        f'<td>{e(x["userId"])}</td><td>{fmt_int(x["n_ratings"])}</td>'
        f'<td>{x["avg_rating"]:.2f}</td></tr>'
        for i, x in enumerate(d["active_users"], 1))

    alg = (f'<div class="panel"><div class="hd"><h2>推荐算法评估</h2>'
           f'<span class="tip">ALS 网格搜索 · 时间切分 80/20</span></div>'
           f'<div class="cards" style="grid-template-columns:repeat(4,1fr);margin:6px 0 4px">'
           f'<div class="card"><div class="k">最优 rank</div><div class="v">{e(m.get("best_rank"))}</div></div>'
           f'<div class="card"><div class="k">最优 regParam</div><div class="v">{e(m.get("best_regParam"))}</div></div>'
           f'<div class="card"><div class="k">测试集 RMSE</div><div class="v">{m.get("test_rmse", 0):.4f}</div></div>'
           f'<div class="card"><div class="k">全局均分基线 RMSE</div><div class="v">{m.get("baseline_rmse", 0):.4f}</div></div>'
           f'</div><p class="sub" style="margin:6px 0 0">测试集 RMSE 低于基线，说明 ALS 学到用户-电影潜在因子；'
           f'训练集 RMSE {m.get("train_rmse", 0):.4f}。</p></div>')

    body = f"""
<h1>电影评分数据总览</h1>
<p class="sub">数据区间 {e(k["date_range"])} · 生成时间 {e(d["generated_at"])} · 数据来源：HDFS /lab5/input</p>
<div class="cards">{card_html}</div>
<div class="panel"><div class="hd"><h2>各题材评分数量</h2><span class="tip">Spark DataFrame 聚合</span></div>{genre_bar}</div>
<div class="grid2">
  <div class="panel"><div class="hd"><h2>评分星级占比</h2></div>{rating_donut}</div>
  <div class="panel"><div class="hd"><h2>评分分布</h2></div>{rating_hist}</div>
</div>
<div class="panel"><div class="hd"><h2>每日评分趋势</h2><span class="tip">2026-06-01 ~ 2026-11-30</span></div>{trend_line}</div>
<div class="grid2">
  <div class="panel"><div class="hd"><h2>热门电影 Top 10</h2><span class="tip">评分数 ≥ 20，按均分排序</span></div>
    <table><thead><tr><th>#</th><th>电影</th><th>题材</th><th>平均分</th><th>评分数</th></tr></thead>
    <tbody>{movie_rows}</tbody></table></div>
  <div class="panel"><div class="hd"><h2>活跃用户 Top 10</h2><span class="tip">按评分条数</span></div>
    <table><thead><tr><th>#</th><th>用户</th><th>评分数</th><th>平均分</th></tr></thead>
    <tbody>{user_rows}</tbody></table></div>
</div>
{alg}
"""
    return page("数据总览", "dash", body)


def render_recommend(user_id=None, notice=""):
    doc = load_json("recs.json")
    users = doc["users"]
    by_id = {u["userId"]: u for u in users}
    if user_id not in by_id:
        user_id = users[0]["userId"]
        if notice == "":
            notice = ""
    u = by_id[user_id]
    options = "".join(
        f'<option value="{e(x["userId"])}" {"selected" if x["userId"] == user_id else ""}>'
        f'{e(x["userId"])}（{x["n_ratings"]} 条评分）</option>'
        for x in users)

    prof = u.get("genre_profile", {})
    top = sorted(prof.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    radar = charts.radar_chart(top, max_label="题材偏好强度") if top else "<p>暂无画像</p>"

    cold = ('<div class="note">该用户训练集评分不足 5 条，系统回退到「热门高分」推荐（冷启动策略）。</div>'
            if u.get("fallback") else "")
    max_score = max((r["predicted_rating"] or 0 for r in u["recs"]), default=5) or 5
    def genre_tags(genres):
        return "".join(f'<span class="tag">{e(g)}</span>' for g in genres.split("|"))

    rec_rows = "".join(
        f'<tr><td><span class="rank {"top" if i == 1 else ""}">{i}</span></td>'
        f'<td>{e(r["title"])}<div style="color:#9ca3af;font-size:12px">{e(r["movieId"])}</div></td>'
        f'<td>{genre_tags(r["genres"])}</td>'
        f'<td><span class="score">{r["predicted_rating"]:.2f}</span>'
        f'{charts.stat_bar(r["predicted_rating"], max_score, "#ea580c")}</td>'
        f'<td>{e(r["reason"])}</td></tr>'
        for i, r in enumerate(u["recs"], 1))

    top_tags = "".join(f'<span class="tag">{e(g)}</span>' for g in u.get("top_genres", []))
    body = f"""
<h1>个性化推荐</h1>
<p class="sub">选择用户查看其题材画像与 ALS 预测的 Top-10 电影；预测分数已排除该用户已评分过的电影。</p>
<form method="get" action="/recommend" style="margin:0 0 16px">
  <label style="color:#6b7280;font-size:13px;margin-right:8px">用户</label>
  <select name="user" onchange="this.form.submit()">{options}</select>
  <noscript><button class="btn" type="submit">查看</button></noscript>
</form>
{notice}
{cold}
<div class="grid3">
  <div class="panel"><div class="hd"><h2>{e(user_id)} 的 Top-10 推荐</h2>
    <span class="tip">按预测评分降序</span></div>
    <table><thead><tr><th>#</th><th>电影</th><th>题材</th><th>预测评分</th><th>推荐理由</th></tr></thead>
    <tbody>{rec_rows}</tbody></table></div>
  <div>
    <div class="panel"><div class="hd"><h2>题材画像</h2></div>{radar}</div>
    <div class="panel"><div class="hd"><h2>用户信息</h2></div>
      <table><tbody>
        <tr><th style="width:96px">用户</th><td>{e(user_id)}</td></tr>
        <tr><th>训练评分</th><td>{fmt_int(u["n_ratings"])} 条</td></tr>
        <tr><th>偏好题材</th><td>{top_tags or "—"}</td></tr>
        <tr><th>推荐条数</th><td>{len(u["recs"])}</td></tr>
      </tbody></table></div>
  </div>
</div>
"""
    return page("个性化推荐", "rec", body)


class Handler(BaseHTTPRequestHandler):
    server_version = "MovieInsight/1.0"

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            path = parsed.path
            if path == "/healthz":
                return self._send(200, json.dumps({"ok": True}), "application/json")
            if path == "/api/summary":
                return self._send(200, json.dumps(load_json("dashboard.json"),
                                                 ensure_ascii=False), "application/json")
            if path == "/api/metrics":
                return self._send(200, json.dumps(load_json("metrics.json"),
                                                  ensure_ascii=False), "application/json")
            if path == "/api/recs":
                doc = load_json("recs.json")
                user = (qs.get("user") or [None])[0]
                if user:
                    hit = [u for u in doc["users"] if u["userId"] == user]
                    return self._send(200 if hit else 404,
                                      json.dumps(hit[0] if hit else {"error": "user not found"},
                                                 ensure_ascii=False), "application/json")
                return self._send(200, json.dumps(doc, ensure_ascii=False), "application/json")
            if path == "/":
                return self._send(200, render_dashboard())
            if path == "/recommend":
                return self._send(200, render_recommend((qs.get("user") or [None])[0]))
            return self._send(404, "<h1>404</h1><p>页面不存在，<a href='/'>返回首页</a></p>")
        except FileNotFoundError:
            return self._send(503,
                              "<h1>数据尚未生成</h1><p>请先运行 <code>scripts/run_pipeline.sh</code>。</p>")
        except Exception as exc:  # noqa: BLE001
            return self._send(500, f"<h1>服务器错误</h1><pre>{e(exc)}</pre>")

    def log_message(self, fmt, *args):
        sys.stderr.write("[web] " + fmt % args + "\n")


def main():
    missing = [n for n in ("dashboard.json", "recs.json", "metrics.json")
               if not os.path.exists(os.path.join(DATA_DIR, n))]
    if missing:
        print(f"[warn] 缺少数据文件: {', '.join(missing)}，请先运行 Spark 作业。")
    print(f"[web] MovieInsight 已启动: http://{HOST}:{PORT}/")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
