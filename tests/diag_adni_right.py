# -*- coding: utf-8 -*-
"""诊断 3：加入右侧真值标签，正确评估右模型；并生成双侧 GT 对比图。"""
import os, sys, glob, re
import numpy as np
from PIL import Image, ImageDraw
from collections import defaultdict
import torch

ROOT = r"D:\Grade two master\hipseg-system"
sys.path.insert(0, ROOT)
from hipseg.core.infer2d import Segmenter2D, _clean_mask

AUNET = r"D:\Grade two master\minipaper\Attention u-net"
OUT = os.path.join(ROOT, "tests", "mdd_diag")
eng = Segmenter2D("2d_bilateral")


def dice(a, b):
    a = a.astype(bool); b = b.astype(bool)
    s = a.sum() + b.sum()
    return float(2.0 * (a & b).sum() / s) if s else 1.0


def both(pil):
    a = eng._attn_input(pil); x = torch.from_numpy(a[None, None])
    with torch.no_grad():
        pl = torch.softmax(eng.model(x), dim=1)[0, 1].numpy()
        pr = torch.softmax(eng.right_model(x), dim=1)[0, 1].numpy()
    ml = _clean_mask(eng._to_orig_prob(pl, pil))
    mr = _clean_mask(eng._to_orig_prob(pr, pil))
    return ml, mr


def gt_of(base, split, subj, idx):
    lp = os.path.join(AUNET, f"datasets/ADNI_pool/files/{split}/{base}/label/{subj}_{base[0].upper()}_{idx}.jpg")
    if not os.path.exists(lp):
        return None
    return np.array(Image.open(lp).convert("L")) > 127


# 1) 三张失败切片：左右 GT 与两模型分别对比
cases = [("ADNI_002_S_0816_49010_ACPC_063.jpg", "train", "ADNI_002_S_0816_49010", "063"),
         ("ADNI_002_S_0295_13722_ACPC_070.jpg", "train", "ADNI_002_S_0295_13722", "070"),
         ("ADNI_002_S_0729_153075_ACPC_079.jpg", "test", "ADNI_002_S_0729_153075", "079")]
for fn, split, subj, idx in cases:
    ip = os.path.join(AUNET, f"datasets/ADNI_pool/files/{split}/left/original", fn)
    gl = gt_of("left", split, subj, idx); gr = gt_of("right", split, subj, idx)
    pil = Image.open(ip).convert("RGB")
    ml, mr = both(pil)
    print(f"== {fn}  GT_L={int(gl.sum()) if gl is not None else None}px GT_R={int(gr.sum()) if gr is not None else None}px")
    print(f"   left-net  area={int(ml.sum())} dice_vs_L={dice(ml, gl) if gl is not None else None:.3f}  | right-net area={int(mr.sum())} dice_vs_R={dice(mr, gr) if gr is not None else None:.3f}")
    # 合并双侧 GT 与最终输出（小侧丢弃规则后的并集）比较
    if gl is not None and gr is not None:
        gtb = gl | gr
        pred = ((ml > 0) | (mr > 0))
        # 处理重叠与输出一致性
        print(f"   bilateral Dice(输出并集 vs 双侧GT)={dice(pred, gtb):.3f}")

    def ov(mask, color, title, alpha=0.55):
        base = np.array(pil.convert("L").convert("RGB")).astype(np.float32)
        mm = mask.astype(bool); c = np.array(color, dtype=np.float32)
        base[mm] = (1 - alpha) * base[mm] + alpha * c
        im = Image.fromarray(base.clip(0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
        d.rectangle([0, 0, im.width, 14], fill=(0, 0, 0)); d.text((2, 1), title, fill=(255, 255, 255))
        return im
    t1 = ov(gl, (60, 200, 100), "GT left (green)")
    t2 = ov(gr, (60, 150, 240), "GT right (blue)")
    t3 = ov(ml, (230, 60, 64), "left-net pred")
    t4 = ov(mr, (230, 60, 64), "right-net pred")
    W = sum(t.width for t in (t1, t2, t3, t4)); H = t1.height
    cv = Image.new("RGB", (W, H), (0, 0, 0)); xx = 0
    for t in (t1, t2, t3, t4):
        cv.paste(t, (xx, 0)); xx += t.width
    cv.save(os.path.join(OUT, "adni_gtboth_" + idx + ".png"))

# 2) 全量 ADNI_pool test：左右模型分别评估
for base in ("left", "right"):
    imgs = sorted(glob.glob(os.path.join(AUNET, "datasets", "ADNI_pool", "files", "test", base, "original", "*.jpg")))
    ds = []
    for ip in imgs:
        b = os.path.basename(ip)
        m = re.match(r"(.+)_ACPC_(\d+)\.jpg$", b)
        if not m:
            continue
        gt = gt_of(base, "test", m.group(1), m.group(2))
        if gt is None:
            continue
        pil = Image.open(ip).convert("RGB")
        ml, mr = both(pil)
        pred = ml if base == "left" else mr
        ds.append(dice(pred, gt))
    ds = np.array(ds)
    print(f"[ADNI_pool test/{base}] n={len(ds)} Dice mean={ds.mean():.3f} median={np.median(ds):.3f} >0.5={int((ds>0.5).sum())}/{len(ds)} >0.7={int((ds>0.7).sum())} >0.85={int((ds>0.85).sum())}")
