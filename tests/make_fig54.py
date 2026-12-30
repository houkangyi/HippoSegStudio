# -*- coding: utf-8 -*-
"""把三张三维可视化截图合成为论文图5.4（(a)(b)(c) 三联图 + 题注）。"""
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
TMP = ROOT / "tests" / "_tmp_fig54"
TMP.mkdir(parents=True, exist_ok=True)

SRC = [
    r"D:\WeiChat\Documents\xwechat_files\wxid_v4gjgjpn312m12_e268\temp\RWTemp\2026-12\db12e03576bdeb9dec4717ae7ba68c45\4f5383606596cf6de9036c00ecb97d58.png",
    r"D:\WeiChat\Documents\xwechat_files\wxid_v4gjgjpn312m12_e268\temp\RWTemp\2026-12\db12e03576bdeb9dec4717ae7ba68c45\8dbe8ef91396438a8ba2da2b15e9050d.png",
    r"D:\WeiChat\Documents\xwechat_files\wxid_v4gjgjpn312m12_e268\temp\RWTemp\2026-12\db12e03576bdeb9dec4717ae7ba68c45\4938e7b1d6f67635cf6e8a8f7925d9e3.png",
]

# 1) 前两张保持原样；第三张海马体占比很小，按主体居中裁剪成 320x224，使双联海马与其他两图观感均衡
p1 = Image.open(SRC[0]).convert("RGB")
p2 = Image.open(SRC[1]).convert("RGB")
p3 = Image.open(SRC[2]).convert("RGB")
# 主体（红/蓝海马）包围盒约 x 204-358, y 157-234，中心 (281, 196)
box = (121, 84, 441, 308)  # 320 x 224
p3c = p3.crop(box)
# 统一第三幅的深色背景到与前两幅一致的 #0e131c，避免三联网出现色差
import numpy as np
_arr = np.asarray(p3c).astype(np.float32)
_bg = np.median(np.concatenate([_arr[:3].reshape(-1, 3), _arr[-3:].reshape(-1, 3)]), axis=0)
_target = np.array([14, 19, 28], dtype=np.float32)
_diff = np.abs(_arr - _bg).max(axis=2)
_w = np.clip((_diff - 6.0) / 18.0, 0.0, 1.0)[..., None]
_rec = _target * (1.0 - _w) + _arr * _w
p3c = Image.fromarray(np.clip(_rec, 0, 255).astype(np.uint8))
paths = []
for name, im in (("panel_a.png", p1), ("panel_b.png", p2), ("panel_c.png", p3c)):
    out = TMP / name
    im.save(out)
    paths.append(out.as_uri())

CSS = """
html,body{margin:0;padding:0;background:#ffffff;}
.wrap{width:1560px;padding:30px 36px 24px;box-sizing:border-box;
      font-family:'Microsoft YaHei','SimHei',sans-serif;background:#ffffff;}
.grid{display:flex;gap:20px;justify-content:space-between;align-items:flex-start;}
.panel{flex:1 1 0;min-width:0;text-align:center;}
.imgbox{width:100%;height:340px;background:#0e131c;border-radius:6px;overflow:hidden;
        display:flex;align-items:center;justify-content:center;}
.imgbox img{width:100%;height:100%;object-fit:contain;display:block;}
.sub{margin-top:13px;font-size:23px;font-weight:500;color:#1b1b1b;letter-spacing:.5px;line-height:1.25;}
.caption{margin-top:26px;text-align:center;font-size:25px;font-weight:600;color:#111;letter-spacing:.6px;line-height:1.3;}
"""


def make_html(with_caption: bool) -> Path:
    caption = ('<div class="caption">图5.4&nbsp;&nbsp;海马体三维交互可视化结果</div>' if with_caption else "")
    labels = ["(a) 完整大脑", "(b) 半透明大脑", "(c) 双侧海马体"]
    panels = ""
    bgs = ["#0e131c", "#0e131c", "#0e131c"]
    for uri, lab, bg in zip(paths, labels, bgs):
        panels += f'<div class="panel"><div class="imgbox" style="background:{bg}"><img src="{uri}"></div><div class="sub">{lab}</div></div>'
    html = f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body><div class='wrap'><div class='grid'>{panels}</div>{caption}</div></body></html>"
    p = TMP / ("fig54_caption.html" if with_caption else "fig54_plain.html")
    p.write_text(html, encoding="utf-8")
    return p


CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def shot(html: Path, out_png: Path, h_css: int):
    url = html.as_uri()
    subprocess.run([
        CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=2", f"--window-size=1560,{h_css}",
        f"--screenshot={out_png}", url,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# 带题注：30 + 340 + 13+29 + 26+34 + 24 ≈ 496
with_cap = FIG / "fig5_4_3d_visualization.png"
plain = FIG / "fig5_4_3d_panels_nocaption.png"
shot(make_html(True), with_cap, 500)
shot(make_html(False), plain, 442)

for f in (with_cap, plain):
    im = Image.open(f)
    print(f.name, im.size)
