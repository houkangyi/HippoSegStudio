# -*- coding: utf-8 -*-
"""诊断：MDD 测试切片（OpenNeuro ds003653）在系统默认 2D 模型下的失败原因。
对比：系统默认 2d_bilateral（ADNI 训练）/ MDD 训练的 Attention U-Net / BEA-UNet v5。
"""
import os, sys, glob
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import torch

ROOT = r"D:\Grade two master\hipseg-system"
sys.path.insert(0, ROOT)
from hipseg.core.infer2d import Segmenter2D, _clean_mask
from hipseg.models.attn_unet_1ch import build_attnunet_1ch

AUNET = r"D:\Grade two master\minipaper\Attention u-net"
OUT = os.path.join(ROOT, "tests", "mdd_diag")
os.makedirs(OUT, exist_ok=True)


def dice(a, b):
    a = a.astype(bool); b = b.astype(bool)
    s = a.sum() + b.sum()
    return 2.0 * (a & b).sum() / s if s else 1.0


def comps(m):
    lab, n = ndi.label(m.astype(bool))
    out = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        out.append((int((lab == i).sum()), int(xs.mean()), int(ys.mean())))
    return sorted(out, reverse=True)



eng = Segmenter2D("2d_bilateral")
try:
    eng_bea = Segmenter2D("2d_bea5")
except Exception as e:
    eng_bea = None
    print("bea5 load fail", e)


def predict_att(model, pil_img):
    a = eng._attn_input(pil_img)
    with torch.no_grad():
        p = torch.softmax(model(torch.from_numpy(a)[None, None]), dim=1)[0, 1].numpy()
    prob = eng._to_orig_prob(p, pil_img)
    return _clean_mask(prob), prob


def overlay(pil, mask, color=(230, 60, 64), alpha=0.55, title=""):
    base = np.array(pil.convert("L").convert("RGB")).astype(np.float32)
    m = mask.astype(bool)
    c = np.array(color, dtype=np.float32)
    base[m] = (1 - alpha) * base[m] + alpha * c
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 14], fill=(0, 0, 0))
    d.text((2, 1), title, fill=(255, 255, 255))
    return im


rows = []
cases = [("sub-718318_ACPC_111.jpg", "sub-718318_B_111.jpg"),
         ("sub-718318_ACPC_148.jpg", "sub-718318_B_148.jpg"),
         ("sub-718318_ACPC_154.jpg", "sub-718318_B_154.jpg")]
for i, (orig, lab) in enumerate(cases):
    ip = os.path.join(AUNET, "datasets", "MDD", "files", "test", "both", "original", orig)
    lp = os.path.join(AUNET, "datasets", "MDD", "files", "test", "both", "label", lab)
    pil = Image.open(ip).convert("RGB")
    gt = np.array(Image.open(lp).convert("L")) > 127
    mb, pb = eng.predict(pil)
    ma = None
    m5, _ = (None, None)
    if eng_bea is not None:
        try:
            m5, _ = eng_bea.predict(pil)
        except Exception as e:
            print("bea predict fail", e)
    print(f"== {orig}  size={pil.size}  GT={int(gt.sum())}px comps={comps(gt)}")
    print(f"   bilateral(ADNI): area={int(mb.sum())} comps={comps(mb)} dice={dice(mb, gt):.3f}")
    if m5 is not None:
        print(f"   bea5-MDD       : area={int(m5.sum())} comps={comps(m5)} dice={dice(m5, gt):.3f}")
    tiles = [overlay(pil, gt * 1, title="GT (SynthSeg)", color=(60, 200, 100)),
             overlay(pil, mb, title="APP default (ADNI bilateral)"),
             overlay(pil, m5 if m5 is not None else np.zeros_like(mb), title="BEA-UNet v5 (MDD)")]
    W = sum(t.width for t in tiles); H = tiles[0].height
    canvas = Image.new("RGB", (W, H), (0, 0, 0))
    x = 0
    for t in tiles:
        canvas.paste(t, (x, 0)); x += t.width
    canvas.save(os.path.join(OUT, f"mdd_{orig.split('_')[-1].replace('.jpg', '')}.png"))
    rows.append((orig, int(gt.sum()), int(mb.sum()), dice(mb, gt), int(m5.sum()) if m5 is not None else 0, dice(m5, gt) if m5 is not None else 0))

print("\n== ADNI reference ==")
ad_img = os.path.join(AUNET, "data", "ADNI", "test", "img")
ad_lab = os.path.join(AUNET, "data", "ADNI", "test", "seg_label")
for p in sorted(glob.glob(os.path.join(ad_img, "*.jpg"))):
    b = os.path.basename(p)
    pil = Image.open(p).convert("RGB")
    gt = np.array(Image.open(os.path.join(ad_lab, b)).convert("L")) > 127
    mb, pb = eng.predict(pil)
    ma = None
    print(f"   {b}: size={pil.size} GT={int(gt.sum())}px comps={comps(gt)} | bilateral area={int(mb.sum())} dice={dice(mb, gt):.3f}")
    tiles = [overlay(pil, gt, title="GT", color=(60, 200, 100)),
             overlay(pil, mb, title="APP default (ADNI)")]
    W = sum(t.width for t in tiles); H = tiles[0].height
    canvas = Image.new("RGB", (W, H), (0, 0, 0)); x = 0
    for t in tiles:
        canvas.paste(t, (x, 0)); x += t.width
    canvas.save(os.path.join(OUT, "adni_" + b.replace(".jpg", ".png")))
print("saved to", OUT)
