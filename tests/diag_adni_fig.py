# -*- coding: utf-8 -*-
"""生成 ADNI 失败切片对比图：原图 / GT(左,绿) / 系统默认预测(红)。"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
import torch
ROOT = r"D:\Grade two master\hipseg-system"
sys.path.insert(0, ROOT)
from hipseg.core.infer2d import Segmenter2D

AUNET = r"D:\Grade two master\minipaper\Attention u-net"
OUT = os.path.join(ROOT, "tests", "mdd_diag")
os.makedirs(OUT, exist_ok=True)
eng = Segmenter2D("2d_bilateral")

def overlay(pil, mask, color, title, alpha=0.55):
    base = np.array(pil.convert("L").convert("RGB")).astype(np.float32)
    m = mask.astype(bool); c = np.array(color, dtype=np.float32)
    base[m] = (1 - alpha) * base[m] + alpha * c
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 14], fill=(0, 0, 0)); d.text((2, 1), title, fill=(255, 255, 255))
    return im

cases = [("ADNI_002_S_0816_49010_ACPC_063.jpg", "datasets/ADNI_pool/files/train/left", "ADNI_002_S_0816_49010_L_063.jpg"),
         ("ADNI_002_S_0295_13722_ACPC_070.jpg", "datasets/ADNI_pool/files/train/left", "ADNI_002_S_0295_13722_L_070.jpg"),
         ("ADNI_002_S_0729_153075_ACPC_079.jpg", "datasets/ADNI_pool/files/test/left", "ADNI_002_S_0729_153075_L_079.jpg")]
for fn, base, lab in cases:
    ip = os.path.join(AUNET, base, "original", fn)
    lp = os.path.join(AUNET, base, "label", lab)
    pil = Image.open(ip).convert("RGB")
    gt = np.array(Image.open(lp).convert("L")) > 127
    mask, prob = eng.predict(pil)
    # 单独左/右模型
    a = eng._attn_input(pil); x = torch.from_numpy(a[None, None])
    with torch.no_grad():
        pl = torch.softmax(eng.model(x), dim=1)[0, 1].numpy()
        pr = torch.softmax(eng.right_model(x), dim=1)[0, 1].numpy()
    ml = eng._to_orig_prob(pl, pil) > 0.5
    mr = eng._to_orig_prob(pr, pil) > 0.5
    tiles = [overlay(pil, gt, (60, 200, 100), "GT (left, green)"),
             overlay(pil, ml, (230, 60, 64), "left-net >0.5"),
             overlay(pil, mr, (60, 120, 240), "right-net >0.5"),
             overlay(pil, mask, (230, 60, 64), "APP output")]
    W = sum(t.width for t in tiles); H = tiles[0].height
    canvas = Image.new("RGB", (W, H), (0, 0, 0)); x = 0
    for t in tiles:
        canvas.paste(t, (x, 0)); x += t.width
    canvas.save(os.path.join(OUT, "adni_fail_" + fn.split("_")[-1].replace(".jpg", "") + ".png"))
    print("saved", fn)
