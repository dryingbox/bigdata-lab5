#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""零依赖 SVG 图表生成器（实验五 Web 层使用）。

只依赖 Python 标准库：每个函数返回一段完整 `<svg>...</svg>` 字符串，
可直接嵌入 HTML 由浏览器渲染。所有文本都做 XML 转义，中文使用系统字体栈。

提供的图表：
    bar_chart        柱状图（分类比较）
    line_chart       折线图（时间趋势）
    histogram        直方图（评分分布）
    donut_chart      环形图（占比）
    radar_chart      雷达图（用户题材画像）
"""
import math

FONT = "'Noto Sans CJK SC','Noto Sans SC','AR PL UMing CN','Microsoft YaHei',sans-serif"
PALETTE = ["#2563eb", "#7c3aed", "#db2777", "#ea580c", "#ca8a04",
           "#16a34a", "#0891b2", "#4f46e5", "#be123c", "#0d9488"]
GRID = "#e5e7eb"
TEXT = "#374151"
MUTED = "#6b7280"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _nice_max(v):
    if v <= 0:
        return 1
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * base:
            return m * base
    return 10 * base


def _fmt(v):
    if v >= 10000:
        return f"{v / 10000:.1f}万"
    if v >= 1000:
        return f"{v / 1000:.1f}k"
    return f"{v:g}" if isinstance(v, float) else str(v)


def _axes(w, h, ymax, y_ticks=5, pad_l=52, pad_r=16, pad_t=18, pad_b=46):
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    parts = [f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" '
             f'fill="#ffffff"/>']
    for i in range(y_ticks + 1):
        val = ymax * i / y_ticks
        y = pad_t + plot_h - plot_h * i / y_ticks
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" '
                     f'y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" '
                     f'font-size="11" fill="{MUTED}" font-family="{FONT}">{_fmt(val)}</text>')
    return parts, plot_w, plot_h, pad_l, pad_r, pad_t, pad_b


def bar_chart(items, w=560, h=320, y_label=""):
    """items: [(label, value), ...]"""
    ymax = _nice_max(max((v for _, v in items), default=1))
    parts, plot_w, plot_h, pl, pr, pt, pb = _axes(w, h, ymax)
    n = max(len(items), 1)
    slot = plot_w / n
    bw = slot * 0.58
    for i, (label, value) in enumerate(items):
        x = pl + slot * i + (slot - bw) / 2
        bh = plot_h * (value / ymax) if ymax else 0
        y = pt + plot_h - bh
        color = PALETTE[i % len(PALETTE)]
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                     f'rx="3" fill="{color}" opacity="0.88">'
                     f'<title>{esc(label)}: {_fmt(value)}</title></rect>')
        parts.append(f'<text x="{x + bw / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" '
                     f'font-size="10" fill="{TEXT}" font-family="{FONT}">{_fmt(value)}</text>')
        parts.append(f'<text x="{x + bw / 2:.1f}" y="{pt + plot_h + 18:.1f}" '
                     f'text-anchor="middle" font-size="11" fill="{TEXT}" '
                     f'font-family="{FONT}">{esc(label)}</text>')
    if y_label:
        parts.append(f'<text x="{pl}" y="12" font-size="11" fill="{MUTED}" '
                     f'font-family="{FONT}">{esc(y_label)}</text>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'style="max-width:100%;height:auto">{"".join(parts)}</svg>')


def line_chart(points, w=1080, h=300, y_label="评分数"):
    """points: [(x_label, value), ...]"""
    ymax = _nice_max(max((v for _, v in points), default=1))
    parts, plot_w, plot_h, pl, pr, pt, pb = _axes(w, h, ymax, pad_l=56, pad_b=42)
    n = max(len(points), 1)
    coords = []
    for i, (_, value) in enumerate(points):
        x = pl + plot_w * (i / max(n - 1, 1))
        y = pt + plot_h - plot_h * (value / ymax if ymax else 0)
        coords.append((x, y))
    area = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    if coords:
        parts.append(f'<path d="M{coords[0][0]:.1f},{pt + plot_h} L' +
                     area.replace(" ", " L") +
                     f' L{coords[-1][0]:.1f},{pt + plot_h} Z" fill="#2563eb" opacity="0.12"/>')
        parts.append(f'<polyline points="{area}" fill="none" stroke="#2563eb" stroke-width="2"/>')
    step = max(1, n // 8)
    for i in range(0, n, step):
        x, _ = coords[i]
        label = points[i][0]
        parts.append(f'<line x1="{x:.1f}" y1="{pt + plot_h}" x2="{x:.1f}" '
                     f'y2="{pt + plot_h + 5}" stroke="{MUTED}"/>')
        parts.append(f'<text x="{x:.1f}" y="{pt + plot_h + 20:.1f}" text-anchor="middle" '
                     f'font-size="10" fill="{MUTED}" font-family="{FONT}">{esc(label)}</text>')
    for i in (0, n - 1):
        if 0 <= i < n and i % step != 0:
            x, _ = coords[i]
            parts.append(f'<text x="{x:.1f}" y="{pt + plot_h + 20:.1f}" text-anchor="middle" '
                         f'font-size="10" fill="{MUTED}" font-family="{FONT}">'
                         f'{esc(points[i][0])}</text>')
    for (x, y), (label, value) in zip(coords, points):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="#2563eb">'
                     f'<title>{esc(label)}: {_fmt(value)}</title></circle>')
    if y_label:
        parts.append(f'<text x="{pl}" y="14" font-size="11" fill="{MUTED}" '
                     f'font-family="{FONT}">{esc(y_label)}</text>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'style="max-width:100%;height:auto">{"".join(parts)}</svg>')


def histogram(items, w=560, h=320, y_label="评分数"):
    """items: [(label, value), ...]，用于评分 1~5 星分布。"""
    ymax = _nice_max(max((v for _, v in items), default=1))
    parts, plot_w, plot_h, pl, pr, pt, pb = _axes(w, h, ymax)
    n = max(len(items), 1)
    slot = plot_w / n
    bw = slot * 0.62
    for i, (label, value) in enumerate(items):
        x = pl + slot * i + (slot - bw) / 2
        bh = plot_h * (value / ymax) if ymax else 0
        y = pt + plot_h - bh
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" '
                     f'fill="#2563eb" opacity="0.8"><title>{esc(label)}: {_fmt(value)}</title></rect>')
        parts.append(f'<text x="{x + bw / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" '
                     f'font-size="10" fill="{TEXT}" font-family="{FONT}">{_fmt(value)}</text>')
        parts.append(f'<text x="{x + bw / 2:.1f}" y="{pt + plot_h + 18:.1f}" text-anchor="middle" '
                     f'font-size="11" fill="{TEXT}" font-family="{FONT}">{esc(label)}</text>')
    if y_label:
        parts.append(f'<text x="{pl}" y="12" font-size="11" fill="{MUTED}" '
                     f'font-family="{FONT}">{esc(y_label)}</text>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'style="max-width:100%;height:auto">{"".join(parts)}</svg>')


def donut_chart(items, w=460, h=300, center_label="占比"):
    """items: [(label, value), ...]"""
    total = sum(v for _, v in items) or 1
    cx, cy, r, inner = 150, 150, 100, 60
    parts = []
    angle = -math.pi / 2
    for i, (label, value) in enumerate(items):
        frac = value / total
        if frac <= 0:
            continue
        a1 = angle
        a2 = angle + 2 * math.pi * frac
        large = 1 if (a2 - a1) > math.pi else 0
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
        xi2, yi2 = cx + inner * math.cos(a2), cy + inner * math.sin(a2)
        xi1, yi1 = cx + inner * math.cos(a1), cy + inner * math.sin(a1)
        color = PALETTE[i % len(PALETTE)]
        d = (f"M{x1:.1f},{y1:.1f} A{r},{r} 0 {large} 1 {x2:.1f},{y2:.1f} "
             f"L{xi2:.1f},{yi2:.1f} A{inner},{inner} 0 {large} 0 {xi1:.1f},{yi1:.1f} Z")
        parts.append(f'<path d="{d}" fill="{color}" opacity="0.9">'
                     f'<title>{esc(label)}: {value} ({frac * 100:.1f}%)</title></path>')
        angle = a2
    parts.append(f'<text x="{cx}" y="{cy - 2}" text-anchor="middle" font-size="14" '
                 f'fill="{TEXT}" font-family="{FONT}">{esc(center_label)}</text>')
    parts.append(f'<text x="{cx}" y="{cy + 20}" text-anchor="middle" font-size="12" '
                 f'fill="{MUTED}" font-family="{FONT}">{_fmt(total)}</text>')
    ly = 60
    for i, (label, value) in enumerate(items):
        color = PALETTE[i % len(PALETTE)]
        parts.append(f'<rect x="285" y="{ly - 10}" width="10" height="10" rx="2" fill="{color}"/>')
        parts.append(f'<text x="302" y="{ly}" font-size="12" fill="{TEXT}" '
                     f'font-family="{FONT}">{esc(label)} {value / total * 100:.1f}%</text>')
        ly += 22
    return (f'<svg viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'style="max-width:100%;height:auto">{"".join(parts)}</svg>')


def radar_chart(items, w=420, h=360, max_label="偏好强度"):
    """items: [(label, value), ...]，value 自动归一化到 [0,1]。"""
    cx, cy, r = 210, 185, 120
    vmax = max((v for _, v in items), default=1) or 1
    n = max(len(items), 3)
    parts = []
    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = []
        for i in range(n):
            a = -math.pi / 2 + 2 * math.pi * i / n
            pts.append(f"{cx + r * ring * math.cos(a):.1f},{cy + r * ring * math.sin(a):.1f}")
        parts.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="{GRID}"/>')
    poly = []
    for i, (label, value) in enumerate(items):
        a = -math.pi / 2 + 2 * math.pi * i / n
        ratio = value / vmax
        x, y = cx + r * ratio * math.cos(a), cy + r * ratio * math.sin(a)
        poly.append(f"{x:.1f},{y:.1f}")
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r * math.cos(a):.1f}" '
                     f'y2="{cy + r * math.sin(a):.1f}" stroke="{GRID}"/>')
        lx, ly = cx + (r + 22) * math.cos(a), cy + (r + 22) * math.sin(a)
        anchor = "middle" if abs(math.cos(a)) < 0.3 else ("start" if math.cos(a) > 0 else "end")
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="11" '
                     f'fill="{TEXT}" font-family="{FONT}">{esc(label)}</text>')
    parts.append(f'<polygon points="{" ".join(poly)}" fill="#7c3aed" opacity="0.25" '
                 f'stroke="#7c3aed" stroke-width="2"/>')
    for i, (_, value) in enumerate(items):
        a = -math.pi / 2 + 2 * math.pi * i / n
        ratio = value / vmax
        x, y = cx + r * ratio * math.cos(a), cy + r * ratio * math.sin(a)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#7c3aed"/>')
    parts.append(f'<text x="8" y="16" font-size="11" fill="{MUTED}" '
                 f'font-family="{FONT}">{esc(max_label)}</text>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" xmlns="http://www.w3.org/2000/svg" '
            f'style="max-width:100%;height:auto">{"".join(parts)}</svg>')


def stat_bar(value, max_value, color="#2563eb", width=120):
    """表格内的小条形图（HTML div），用于榜单的可视化点缀。"""
    pct = 0 if not max_value else max(2, min(100, value / max_value * 100))
    return (f'<span class="minibar"><span class="minibar-fill" '
            f'style="width:{pct:.0f}%;background:{color}"></span></span>')
