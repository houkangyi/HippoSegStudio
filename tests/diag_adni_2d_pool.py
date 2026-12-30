# -*- coding: utf-8 -*-
"""诊断 2：全量 ADNI_pool test/left (721 张) 上默认左模型的 Dice；并按受试者汇总。"""
import os, sys, glob, re
import numpy as np
from PIL import Image
from collections import defaultdict
import torch

ROOT = r"D:\Grade two master\hipseg-system"
sys.path.insert(0, ROOT)
from hipseg.core.infer2d import Segmenter2D, _clean_mask

AUNET = r"D:\Grade two master\minipaper\Attention u-net"
eng = Segmenter2D("2d_bilateral")


def dice(a, b):
    a = a.astype(bool); b = b.astype(bool)
    s = a.sum() + b.sum()
    return float(2.0 * (a & b).sum() / s) if s else 1.0


imgs = sorted(glob.glob(os.path.join(AUNET, "datasets", "ADNI_pool", "files", "test", "left", "original", "*.jpg")))
lab_dir = os.path.join(AUNET, "datasets", "ADNI_pool", "files", "test", "left", "label")
all_d = []
by_subj = defaultdict(list)
for ip in imgs:
    b = os.path.basename(ip)
    m = re.match(r"(.+)_ACPC_(\d+)\.jpg$", b)
    if not m:
        continue
    lp = os.path.join(lab_dir, f"{m.group(1)}_L_{m.group(2)}.jpg")
    if not os.path.exists(lp):
        continue
    gt = np.array(Image.open(lp).convert("L")) > 127
    pil = Image.open(ip).convert("RGB")
    a = eng._attn_input(pil)
    with torch.no_grad():
        pl = torch.softmax(eng.model(torch.from_numpy(a)[None, None]), dim=1)[0, 1].numpy()
    PL = eng._to_orig_prob(pl, pil)
    ml = _clean_mask(PL)
    d = dice(ml, gt)
    all_d.append(d); by_subj[m.group(1)].append(d)

all_d = np.array(all_d)
print(f"ADNI_pool test/left: n={len(all_d)} subjects={len(by_subj)}")
print(f"left-model Dice: mean={all_d.mean():.3f} median={np.median(all_d):.3f} p25={np.percentile(all_d,25):.3f} p75={np.percentile(all_d,75):.3f} >0.5={int((all_d>0.5).sum())}/{len(all_d)} ({100*(all_d>0.5).mean():.0f}%) >0.7={int((all_d>0.7).sum())} >0.85={int((all_d>0.85).sum())}")
for s, ds in sorted(by_subj.items()):
    print(f"  {s}: n={len(ds)} mean={np.mean(ds):.3f} median={np.median(ds):.3f} min={np.min(ds):.3f} max={np.max(ds):.3f}")
