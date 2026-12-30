# -*- coding: utf-8 -*-
"""论文图5.7：领域规则约束的智能问答机制示意图（简洁流程图，可与图5.1、图5.4 同风格）。"""
import subprocess
from html import escape
from pathlib import Path

FIG = Path(__file__).resolve().parent.parent / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
TMP = Path(__file__).resolve().parent / "_tmp_fig57"
TMP.mkdir(parents=True, exist_ok=True)

W, H = 1420, 922
FONT = "'Microsoft YaHei','SimHei',sans-serif"

C = {
    "ink": "#1F2937", "sub": "#44505F", "arrow": "#5F6B7A", "line": "#6B7685",
    # 输入/处理
    "blue": "#EAF1FA", "blue_e": "#9DB9DA", "blue_t": "#1F4E79",
    "card": "#F7F9FC", "card_e": "#B7C4D6",
    # 规则
    "teal": "#E8F5F4", "teal_e": "#7FB8B4", "teal_t": "#155E5C",
    "rule_bg": "#F5FBFA", "rule_e": "#86BDBA",
    # 外部大模型
    "gold": "#FBEFE2", "gold_e": "#DCB58C", "gold_t": "#94561A",
    # 输出
    "green": "#E8F3E6", "green_e": "#A9CBA4", "green_t": "#2F6B3C",
    # 回退
    "gray": "#F4F6F8", "gray_e": "#9AA6B5", "gray_t": "#3A4250",
}

out = []
add = out.append
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
add('<defs>')
add('<marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
    '<path d="M0,0.8 L9,5 L0,9.2 z" fill="#5F6B7A"/></marker>')
add('<marker id="arrD" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
    '<path d="M0,0.8 L9,5 L0,9.2 z" fill="#8A94A6"/></marker>')
add('</defs>')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')


def txt(x, y, s, size=14, fill=None, weight="normal", anchor="middle"):
    add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill or C["ink"]}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')


def node(x, y, w, h, title, subs, fill, edge, tcolor, tsize=19.5, ssize=13.6, subfill=None):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{edge}" stroke-width="1.6"/>')
    lines = 1 + len(subs)
    blk = 27 + len(subs) * 22
    top = y + (h - blk) / 2
    txt(x + w / 2, top + 20, title, tsize, tcolor, "bold")
    for i, s in enumerate(subs):
        txt(x + w / 2, top + 27 + 18 + i * 22, s, ssize, subfill or C["sub"])


def arrow(x1, y1, x2, y2, dashed=False, gray=False):
    col = "#8A94A6" if gray else C["arrow"]
    mk = "arrD" if gray else "arr"
    da = ' stroke-dasharray="7 5"' if dashed else ""
    add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="2.1"{da} marker-end="url(#{mk})"/>')


# ---- 1. 用户提问 + 历史对话 ----
node(240, 28, 440, 58, "用户提问 + 历史对话", [], C["blue"], C["blue_e"], C["blue_t"], 20)
arrow(460, 86, 460, 110)

# ---- 2. 意图识别 ----
node(225, 112, 470, 66, "意图识别", ["结合用户问题与历史对话，判定分析任务类型"], C["blue"], C["blue_e"], C["blue_t"])
arrow(460, 178, 460, 204)

# ---- 3. 分析任务 ----
ty = 206
add(f'<rect x="110" y="{ty}" width="700" height="100" rx="12" fill="{C["card"]}" stroke="{C["card_e"]}" stroke-width="1.4"/>')
txt(460, ty + 29, "分析任务", 17.5, C["blue_t"], "bold")
chips = ["体积差异分析", "形态特征解释", "分割结果评价", "综合影像分析"]
cw, cgap = 156, 12
startx = 110 + (700 - (4 * cw + 3 * cgap)) / 2
for i, c in enumerate(chips):
    cx = startx + i * (cw + cgap)
    add(f'<rect x="{cx:.1f}" y="{ty+44}" width="{cw}" height="38" rx="8" fill="#FFFFFF" stroke="{C["blue_e"]}" stroke-width="1.3"/>')
    txt(cx + cw / 2, ty + 69, c, 15.5, C["ink"], "bold")
arrow(460, 306, 460, 334)

# ---- 4. 读取结构化量化信息 ----
node(160, 336, 600, 88, "读取当前影像的结构化量化信息", [
    "3D：体积 · 左右体积比 · 不对称指数",
    "2D：面积 · 轮廓 · 双侧面积差异（来自分割结果）",
], C["card"], C["card_e"], C["ink"])
arrow(460, 424, 460, 454)

# ---- 5. 领域规则初步分析 ----
node(160, 456, 600, 96, "领域规则约束下的初步分析", [
    "按分析任务匹配领域规则，进行确定性计算与分级",
    "形成指标事实与初步结论，作为大模型生成的事实依据",
], C["teal"], C["teal_e"], C["teal_t"])

# ---- 右侧：领域规则库 ----
rx, ry, rw, rh = 860, 336, 490, 194
add(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="12" fill="{C["rule_bg"]}" stroke="{C["rule_e"]}" stroke-width="1.6" stroke-dasharray="7 5"/>')
txt(rx + rw / 2, ry + 34, "领域规则库（面向海马体形态量化）", 17.5, C["teal_t"], "bold")
add(f'<line x1="{rx+22}" y1="{ry+48}" x2="{rx+rw-22}" y2="{ry+48}" stroke="{C["rule_e"]}" stroke-width="1.2" stroke-dasharray="4 4"/>')
rules = [
    "3D：z = (V − μ) / σ（μ、σ 为参考体积均值与标准差）",
    "z < 0 表示该侧体积低于参考均值，|z| 反映偏离程度",
    "结合左右体积比与不对称指数辅助解释双侧差异",
    "2D：围绕切片面积、轮廓及双侧面积差异展开分析",
    "限制由局部切片信息推断整体体积与萎缩程度",
]
for i, r in enumerate(rules):
    by = ry + 72 + i * 25
    add(f'<circle cx="{rx+26}" cy="{by-5}" r="2.6" fill="{C["teal"]}"/>')
    txt(rx + 38, by, r, 13.6, C["sub"], anchor="start")
# 规则库 -> 初步分析
arrow(856, 504, 764, 504)
txt(810, 494, "规则匹配", 12.5, C["teal_t"])

# ---- 6. 外部大语言模型 ----
arrow(460, 552, 460, 582)
node(160, 584, 600, 104, "外部大语言模型生成（可选）", [
    "输入：系统提示词 + 用户问题 + 结构化量化信息 + 初步分析结果",
    "仅启用并配置后调用 · 输出须与指标及初步分析一致",
], C["gold"], C["gold_e"], C["gold_t"], subfill="#6A4A24")
arrow(460, 688, 460, 714)

# ---- 7. 自然语言回答 ----
node(160, 716, 600, 74, "自然语言回答", ["结合初步分析与指标事实，生成流畅、可解释的回复"],
     C["gold"], C["gold_e"], C["gold_t"], ssize=13.4, subfill="#6A4A24")
arrow(460, 790, 460, 818)

# ---- 8. 最终返回 ----
node(160, 820, 600, 70, "返回最终回答（问答界面展示）", ["标注指标依据与分析来源，供研究者参考"],
     C["green"], C["green_e"], C["green_t"], ssize=13.4, subfill="#3F5645")

# ---- 9. 回退路径 ----
arrow(760, 636, 856, 636)
txt(808, 626, "未启用或失败", 12.5, "#5A6674")
node(860, 584, 490, 132, "返回本地领域规则生成的分析结果", [
    "外部大模型未配置、未启用或调用失败时",
    "直接采用确定性规则推理结果（回退路径，不依赖网络）",
], C["gray"], C["gray_e"], C["gray_t"], 17.5, 13.6)
# 虚线折线汇入最终回答
add(f'<polyline points="1105,716 1105,855 766,855" fill="none" stroke="#8A94A6" stroke-width="2.0" stroke-dasharray="7 5" marker-end="url(#arrD)"/>')

add('</svg>')
svg = "\n".join(out)
(FIG / "fig5_7_rule_qa.svg").write_text(svg, encoding="utf-8")

CSS = ("html,body{margin:0;padding:0;background:#ffffff;}"
       ".wrap{width:1420px;background:#ffffff;padding:0;}"
       ".cap{height:66px;display:flex;align-items:center;justify-content:center;"
       "font-family:'Microsoft YaHei','SimHei',sans-serif;font-size:25px;font-weight:600;color:#111;letter-spacing:.6px;}")


def make_html(with_caption: bool) -> Path:
    cap = '<div class="cap">图5.7&nbsp;&nbsp;领域规则约束的智能问答机制示意图</div>' if with_caption else ""
    html = f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body><div class='wrap'>{svg}{cap}</div></body></html>"
    p = TMP / ("with_cap.html" if with_caption else "no_cap.html")
    p.write_text(html, encoding="utf-8")
    return p


CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def shot(html: Path, out_png: Path, h: int):
    subprocess.run([
        CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=2", f"--window-size={W},{h}",
        f"--screenshot={out_png}", html.as_uri(),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


shot(make_html(True), FIG / "fig5_7_rule_qa.png", H + 66)
shot(make_html(False), FIG / "fig5_7_rule_qa_nocaption.png", H)
print("done")
