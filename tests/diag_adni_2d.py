# -*- coding: utf-8 -*-
"""诊断：默认 2D 模型（ADNI 左模型 + ADNI4 右模型）在 ADNI 训练切片 vs 未见切片上的表现。"""
import os, sys, glob, re
import numpy as np
from PIL import Image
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


def run(pil):
    a = eng._attn_input(pil)
    x = torch.from_numpy(a[None, None])
    with torch.no_grad():
        pl = torch.softmax(eng.model(x), dim=1)[0, 1].numpy()
        pr = torch.softmax(eng.right_model(x), dim=1)[0, 1].numpy()
    PL = eng._to_orig_prob(pl, pil); PR = eng._to_orig_prob(pr, pil)
    return _clean_mask(PL), _clean_mask(PR)


def evaluate(imgs, lab_dir, lab_fmt, tag):
    res = []
    for ip in imgs:
        b = os.path.basename(ip)
        m = re.match(r"(.+)_ACPC_(\d+)\.jpg$", b)
        if not m:
            continue
        lp = os.path.join(lab_dir, lab_fmt.format(subj=m.group(1), idx=m.group(2)))
        if not os.path.exists(lp):
            continue
        gt = np.array(Image.open(lp).convert("L")) > 127
        pil = Image.open(ip).convert("RGB")
        ml, mr = run(pil)
        res.append((b, int(gt.sum()), int(ml.sum()), dice(ml, gt), int(mr.sum()), dice(mr, gt)))
    d_l = [r[3] for r in res]; d_r = [r[5] for r in res]
    print(f"[{tag}] n={len(res)}  left-model Dice mean={np.mean(d_l):.3f} median={np.median(d_l):.3f} (>0.5: {sum(x>0.5 for x in d_l)}/{len(d_l)})"
          f" | right-model vs left-GT mean={np.mean(d_r):.3f}")
    for r in res[:6]:
        print("   ", r)
    return res


# 1) 模型训练切片（data/ADNI/train）—— 用户评价“分割得还行”的 073 / 069 是否就在其中
tr_imgs = sorted(glob.glob(os.path.join(AUNET, "data", "ADNI", "train", "img", "*.jpg")))
tr_res = evaluate(tr_imgs, os.path.join(AUNET, "data", "ADNI", "train", "label"), "{subj}_L_{idx}.jpg", "ADNI train (in-sample, 150)")

# 2) 未见过的相邻切片：用户截图中失败的 3 张 + 原 test 4 张
cases = [
    ("data/ADNI/test/img", "data/ADNI/test/seg_label", "ADNI test"),
]
fails = ["ADNI_002_S_0729_153075_ACPC_079.jpg", "ADNI_002_S_0295_13722_ACPC_070.jpg", "ADNI_002_S_0816_49010_ACPC_063.jpg"]
for f in fails:
    for base, labbase, tag in [("datasets/ADNI_pool/files/test/left/original", "datasets/ADNI_pool/files/test/left/label", "pool test"),
                               ("datasets/ADNI_pool/files/train/left/original", "datasets/ADNI_pool/files/train/left/label", "pool train")]:
        ip = os.path.join(AUNET, base, f)
        if not os.path.exists(ip):
            continue
        m = re.match(r"(.+)_ACPC_(\d+)\.jpg$", f)
        lp = os.path.join(AUNET, labbase, f"{m.group(1)}_L_{m.group(2)}.jpg")
        gt = np.array(Image.open(lp).convert("L")) > 127 if os.path.exists(lp) else None
        if gt is None:
            print("no label", f); continue
        ml, mr = run(Image.open(ip).convert("RGB"))
        ip_train = os.path.join(AUNET, "data", "ADNI", "train", "img", f)
        print(f"[FAIL case] {f} ({tag}) in_train={os.path.exists(ip_train)} GT={int(gt.sum())}px left={int(ml.sum())}px dice={dice(ml, gt):.3f} right={int(mr.sum())}px dice={dice(mr, gt):.3f}")

# 3) 全量 ADNI_pool test left（721 张）评测左模型（采样前 120 张，按文件排序覆盖若干受试者）
pool = sorted(glob.glob(os.path.join(AUNET, "datasets", "ADNI_pool", "files", "test", "left", "original", "*.jpg")))
evaluate(pool[:120], os.path.join(AUNET, "datasets", "ADNI_pool", "files", "test", "left", "label"), "{subj}_L_{idx}.jpg", "ADNI_pool test first 120 (out-of-sample)")
