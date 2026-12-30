# -*- coding: utf-8 -*-
"""生成论文图5.1：海马体分割与智能辅助分析系统总体架构图（SVG + PNG）。"""
from pathlib import Path
from html import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1640, 1072
FONT = "'Microsoft YaHei','SimHei','Noto Sans CJK SC',sans-serif"
C = {
    "bg": "#FFFFFF",
    "line": "#B7C4D6",
    "ink": "#1F2937",
    "sub": "#4B5563",
    "blue": "#2B5B9E",
    "blue_l": "#EAF1FA",
    "blue_h": "#DCE8F7",
    "teal": "#1F7A78",
    "teal_l": "#E8F5F4",
    "gold": "#A5691F",
    "gold_l": "#FBF3E6",
    "slate": "#4A5568",
    "slate_l": "#F1F3F6",
}

parts = []
add = parts.append

add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
add('<defs>')
for name, color in (("arr", C["blue"]), ("arrg", "#8A9BB3")):
    add(
        f'<marker id="{name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
    )
add('<filter id="sh" x="-5%" y="-8%" width="110%" height="120%"><feDropShadow dx="0" dy="1.5" stdDeviation="2.2" flood-color="#1F2937" flood-opacity="0.10"/></filter>')
add('</defs>')
add(f'<rect width="{W}" height="{H}" fill="{C["bg"]}"/>')


def text(x, y, s, size=14, fill=None, weight="normal", anchor="start"):
    fill = fill or C["ink"]
    add(
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
        f'text-anchor="{anchor}">{escape(s)}</text>'
    )


def layer(x, y, w, h, title, en, color, light, items, box_h, cols, big=False):
    """绘制一层：标题条 + 若干模块卡片。items 为 (标题, [行...]) 列表。"""
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#FFFFFF" stroke="{C["line"]}" stroke-width="1.6"/>')
    # 标题条
    add(f'<path d="M{x+12},{y} h{w-24} a12,12 0 0 1 12,12 v30 h-{w} v-30 a12,12 0 0 1 12,-12 z" fill="{color}"/>')
    add(f'<rect x="{x}" y="{y+20}" width="{w}" height="22" fill="{color}"/>')
    text(x + 18, y + 28, title, 19, "#FFFFFF", "bold")
    text(x + 18 + len(title) * 20 + 14, y + 27, en, 12, "#E7EEF8")
    # 卡片
    pad = 16
    gap = 14
    n = len(items)
    # 按列数计算每列宽度，支持标题独占一行(cols=[...])的简单方式：cols 为每行列数列表
    if isinstance(cols, int):
        cols = [cols]
    if big:
        rows = [items]
    else:
        rows = []
        i = 0
        for cn in cols:
            rows.append(items[i:i + cn])
            i += cn
    area_x = x + pad
    area_w = w - 2 * pad
    rows_top = y + 48
    rows_bottom = y + h - pad
    row_gap = 12
    if len(rows) == 1:
        row_hs = [rows_bottom - rows_top]
    else:
        avail = rows_bottom - rows_top - row_gap * (len(rows) - 1)
        # 最后一行（数据层）给固定高度，其余均分
        row_hs = [avail * 0.5, avail * 0.5] if len(rows) == 2 else [avail / len(rows)] * len(rows)
    cy = rows_top
    for r, row in enumerate(rows):
        rh = row_hs[r]
        cn = len(row)
        bw = (area_w - gap * (cn - 1)) / cn
        for c, (t, lines) in enumerate(row):
            bx = area_x + c * (bw + gap)
            if big:
                add(f'<rect x="{bx:.1f}" y="{cy:.1f}" width="{bw:.1f}" height="{rh:.1f}" rx="9" fill="{light}" stroke="{color}" stroke-opacity="0.38" stroke-width="1.3"/>')
                add(f'<rect x="{bx:.1f}" y="{cy:.1f}" width="{bw:.1f}" height="36" rx="9" fill="{color}" fill-opacity="0.12"/>')
                add(f'<rect x="{bx:.1f}" y="{cy+18:.1f}" width="{bw:.1f}" height="18" fill="{color}" fill-opacity="0.12"/>')
                text(bx + 14, cy + 24, t, 16.5, C["ink"], "bold")
                ly = cy + 36 + 28
                for ln in lines:
                    add(f'<circle cx="{bx+18:.1f}" cy="{ly-4.5:.1f}" r="2.4" fill="{color}"/>')
                    text(bx + 28, ly, ln, 13.2, C["sub"])
                    ly += 25
            else:
                hbox = min(rh, box_h)
                add(f'<rect x="{bx:.1f}" y="{cy:.1f}" width="{bw:.1f}" height="{hbox:.1f}" rx="8" fill="{light}" stroke="{color}" stroke-opacity="0.35" stroke-width="1.2"/>')
                text(bx + bw / 2, cy + (25 if lines else hbox / 2 + 6), t, 15.5, C["ink"], "bold", "middle")
                if lines:
                    text(bx + bw / 2, cy + 47, lines[0], 12.2, C["sub"], "normal", "middle")
        cy += rh + row_gap


def arrows(x1, x2, y_top, y_bot, label):
    """层间双向箭头与居中标签。"""
    for x in (x1, x2):
        add(f'<line x1="{x}" y1="{y_top+3}" x2="{x}" y2="{y_bot-3}" stroke="{C["blue"]}" stroke-width="2.2" marker-start="url(#arr)" marker-end="url(#arr)"/>')
    cx = (x1 + x2) / 2
    tw = len(label) * 13.5 + 26
    add(f'<rect x="{cx-tw/2:.1f}" y="{(y_top+y_bot)/2-14:.1f}" width="{tw:.1f}" height="28" rx="14" fill="#FFFFFF" stroke="{C["line"]}" stroke-width="1.2"/>')
    text(cx, (y_top + y_bot) / 2 + 5, label, 13, C["blue"], "bold", "middle")


M = 40
IW = W - 2 * M

# ---------------- 第 1 层：用户交互层 ----------------
y1, h1 = 30, 168
l1 = [
    ("影像导入", ["2D 切片 / 3D T1 体积"]),
    ("任务管理", ["提交 · 进度 · 状态"]),
    ("可视化展示", ["多视角切片 · 三维交互"]),
    ("量化结果展示", ["指标卡片 · 左右对比"]),
    ("智能问答", ["抑郁脑影像领域模型"]),
    ("辅助报告", ["HTML / PDF 报告"]),
]
layer(M, y1, IW, h1, "用户交互层", "User Interaction Layer", C["blue"], C["blue_l"], l1, 96, 6)

# ---------------- 第 2 层：业务服务层 ----------------
y2, h2 = 264, 168
l2 = [
    ("用户认证与会话", ["登录校验 · 会话管理"]),
    ("病例与影像管理", ["上传 · 检索 · 元数据"]),
    ("分割任务调度", ["队列 · 模型自动路由"]),
    ("可视化服务", ["切片接口 · 网格服务"]),
    ("量化与报告服务", ["指标汇总 · 报告生成"]),
    ("问答与模型配置", ["上下文构建 · API 配置"]),
]
layer(M, y2, IW, h2, "业务服务层", "Business Service Layer（FastAPI RESTful API）", C["blue"], C["blue_l"], l2, 96, 6)

# ---------------- 第 3 层：算法分析层 ----------------
y3, h3 = 532, 262
l3 = [
    ("海马体分割模块", [
        "2D 分割：BEA-UNet 最终版 / v5",
        "ADNI 双侧 Attention U-Net",
        "按数据域自动匹配模型权重",
        "3D 分割：3D RAB-UNet 滑窗推理",
        "预处理 · 后处理（连通域等）",
    ]),
    ("三维表面重建与可视化模块", [
        "二维多视角：轴状位 / 冠状位 / 矢状位",
        "脑组织提取：deepbet 全脑掩膜",
        "表面重建：Marching Cubes",
        "网格简化 · Taubin 平滑",
        "Three.js 交互：半透明 / 剖面 / 联动",
    ]),
    ("形态量化分析模块", [
        "2D：面积 · 周长 · 长短轴 · 圆形度",
        "3D：体积 · 表面积 · 长径 · 质心",
        "双侧不对称指数 · 左右体积比",
        "有金标准：Dice / IoU / HD95 / ASSD",
        "指标结构化输出（JSON）",
    ]),
    ("智能辅助分析模块", [
        "量化指标组织为结构化上下文",
        "领域规则：参考范围 · z 分 · 分级",
        "本地领域模型（离线推理）",
        "外部大语言模型 API（可选）",
        "调用失败自动回退本地模型",
    ]),
]
layer(M, y3, IW, h3, "算法分析层", "Algorithm Analysis Layer（PyTorch）", C["teal"], C["teal_l"], l3, 0, 4, big=True)

# ---------------- 第 4 层：数据存储层 ----------------
y4, h4 = 860, 176
add(f'<rect x="{M}" y="{y4}" width="{IW}" height="{h4}" rx="12" fill="#FFFFFF" stroke="{C["line"]}" stroke-width="1.6"/>')
add(f'<path d="M{M+12},{y4} h{IW-24} a12,12 0 0 1 12,12 v30 h-{IW} v-30 a12,12 0 0 1 12,-12 z" fill="{C["slate"]}"/>')
add(f'<rect x="{M}" y="{y4+20}" width="{IW}" height="22" fill="{C["slate"]}"/>')
text(M + 18, y4 + 28, "数据存储层", 19, "#FFFFFF", "bold")
text(M + 18 + 5 * 20 + 14, y4 + 27, "Data Storage Layer（SQLite + 本地文件）", 12, "#E7EEF8")

groups = [
    ("SQLite 数据库（hipseg.db）", 3, ["病例与影像信息", "任务状态与模型记录", "量化指标与结果索引"]),
    ("本地文件存储（user_data）", 4, ["原始 MRI 影像", "分割掩膜与概率图", "三维网格与可视化图", "分析报告（HTML/PDF）"]),
]
gx = M + 16
gw_total = IW - 32
ggap = 14
widths = [gw_total * 0.42, gw_total * 0.58 - ggap]
gy = y4 + 50
gh = h4 - 50 - 14
for (gtitle, n, chips), gw in zip(groups, widths):
    add(f'<rect x="{gx:.1f}" y="{gy}" width="{gw:.1f}" height="{gh}" rx="9" fill="{C["slate_l"]}" stroke="{C["slate"]}" stroke-opacity="0.35" stroke-width="1.2"/>')
    text(gx + 12, gy + 22, gtitle, 13.5, C["slate"], "bold")
    cgap = 10
    cw = (gw - 24 - cgap * (n - 1)) / n
    cy = gy + 34
    ch = gh - 34 - 12
    for i, name in enumerate(chips):
        cx = gx + 12 + i * (cw + cgap)
        add(f'<rect x="{cx:.1f}" y="{cy}" width="{cw:.1f}" height="{ch}" rx="7" fill="#FFFFFF" stroke="{C["line"]}" stroke-width="1.1"/>')
        text(cx + cw / 2, cy + ch / 2 + 5, name, 13.8, C["ink"], "bold", "middle")
    gx += gw + ggap

# 层间双向箭头
arrows(500, 1140, y1 + h1, y2, "请求 / 结果返回")
arrows(500, 1140, y2 + h2, y3, "任务调度 / 分割与量化结果")
arrows(500, 1140, y3 + h3, y4, "影像与结果读写")

add('</svg>')

svg = "\n".join(parts)
(OUT / "fig5_1_architecture.svg").write_text(svg, encoding="utf-8")
html = (
    "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
    "html,body{margin:0;padding:0;background:#fff;}svg{display:block;}"
    "</style></head><body>" + svg + "</body></html>"
)
(OUT / "fig5_1_architecture.html").write_text(html, encoding="utf-8")
print("written", OUT)
