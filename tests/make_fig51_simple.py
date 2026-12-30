# -*- coding: utf-8 -*-
"""论文图5.1 简化版（四层色带 + 模块卡片 + 向下箭头）。"""
from pathlib import Path
from html import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

W = 1500
M = 60                       # 左右留白
IW = W - 2 * M
BAND_H = 128
GAP = 46
TOP = 44
H = TOP + 4 * BAND_H + 3 * GAP + TOP

FONT = "'Microsoft YaHei','SimHei','Noto Sans CJK SC',sans-serif"

LAYERS = [
    {
        "title": "用户交互层",
        "fill": "#E8F0FA", "edge": "#9DB9DA", "title_c": "#1F4E79",
        "chips": ["数据管理", "海马体分割", "结果可视化", "形态量化", "智能问答"],
    },
    {
        "title": "业务服务层",
        "fill": "#F1F2F4", "edge": "#B9BEC6", "title_c": "#3A4250",
        "chips": ["影像管理", "任务调度", "模型调用", "结果管理"],
    },
    {
        "title": "算法分析层",
        "fill": "#FBEFE2", "edge": "#DCB58C", "title_c": "#94561A",
        "chips": ["二维/三维分割", "三维表面重建", "形态量化", "智能辅助分析"],
    },
    {
        "title": "数据存储层",
        "fill": "#E8F3E6", "edge": "#A9CBA4", "title_c": "#2F6B3C",
        "chips": ["MRI 影像", "分割掩膜", "量化指标", "分析报告"],
    },
]

out = []
add = out.append
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
add('<defs>')
add('<filter id="chipShadow" x="-4%" y="-12%" width="108%" height="132%">'
    '<feDropShadow dx="0" dy="1.6" stdDeviation="2" flood-color="#1F2937" flood-opacity="0.10"/></filter>')
add('<marker id="arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
    '<path d="M0,1 L9,5 L0,9 z" fill="#6B7685"/></marker>')
add('</defs>')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')

for i, L in enumerate(LAYERS):
    y = TOP + i * (BAND_H + GAP)
    # 层背景
    add(f'<rect x="{M}" y="{y}" width="{IW}" height="{BAND_H}" rx="14" fill="{L["fill"]}"/>')
    # 层标题（居中）
    add(f'<text x="{W/2}" y="{y+40}" font-size="25" font-weight="bold" fill="{L["title_c"]}" text-anchor="middle" letter-spacing="2">{escape(L["title"])}</text>')
    # 模块卡片
    chips = L["chips"]
    n = len(chips)
    pad = 44
    gap = 18
    ch = 50
    cw = (IW - 2 * pad - gap * (n - 1)) / n
    cy = y + BAND_H - ch - 20
    for j, name in enumerate(chips):
        cx = M + pad + j * (cw + gap)
        add(f'<rect x="{cx:.1f}" y="{cy}" width="{cw:.1f}" height="{ch}" rx="8" fill="#FFFFFF" '
            f'stroke="{L["edge"]}" stroke-width="1.2" filter="url(#chipShadow)"/>')
        add(f'<text x="{cx+cw/2:.1f}" y="{cy+ch/2+7:.1f}" font-size="19" fill="#1F2937" text-anchor="middle">{escape(name)}</text>')
    # 层间箭头
    if i < len(LAYERS) - 1:
        y1 = y + BAND_H + 7
        y2 = y + BAND_H + GAP - 7
        add(f'<line x1="{W/2}" y1="{y1}" x2="{W/2}" y2="{y2}" stroke="#6B7685" stroke-width="2.4" marker-end="url(#arrow)"/>')

add('</svg>')

svg = "\n".join(out)
(OUT / "fig5_1_architecture_simple.svg").write_text(svg, encoding="utf-8")
(OUT / "fig5_1_architecture_simple.html").write_text(
    "<!DOCTYPE html><html><head><meta charset='utf-8'><style>html,body{margin:0;padding:0;background:#fff;}svg{display:block;}</style></head><body>"
    + svg + "</body></html>", encoding="utf-8")
print("written", OUT, W, H)
