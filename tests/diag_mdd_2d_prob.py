# -*- coding: utf-8 -*-
"""补充诊断：默认双侧模型在 MDD 图像上的左右侧概率、连通域与两侧面积丢弃规则。"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import torch

ROOT = r"D:\Grade two master\hipseg-system"
sys.path.insert(0, ROOT)
from hipseg.core.infer2d import Segmenter2D, _clean_mask

AUNET = r"D:\Grade two master\minipaper\Attention u-net"
eng = Segmenter2D("2d_bilateral")


def stats(prob, name, shape):
    print(f"    {name}: max={prob.max():.3f} mean={prob.mean():.4f} p99={np.percentile(prob,99):.3f} "
          f"area>0.5={int((prob>0.5).sum())} area>0.2={int((prob>0.2).sum())} area>0.1={int((prob>0.1).sum())}")


for orig, lab in [("sub-718318_ACPC_111.jpg", "sub-718318_B_111.jpg"),
                  ("sub-718318_ACPC_148.jpg", "sub-718318_B_148.jpg"),
                  ("sub-718318_ACPC_154.jpg", "sub-718318_B_154.jpg")]:
    ip = os.path.join(AUNET, "datasets", "MDD", "files", "test", "both", "original", orig)
    pil = Image.open(ip).convert("RGB")
    a = eng._attn_input(pil)
    x = torch.from_numpy(a[None, None])
    with torch.no_grad():
        p_l = torch.softmax(eng.model(x), dim=1)[0, 1].numpy()
        p_r = torch.softmax(eng.right_model(x), dim=1)[0, 1].numpy()
    pl = eng._to_orig_prob(p_l, pil); pr = eng._to_orig_prob(p_r, pil)
    ml = _clean_mask(pl); mr = _clean_mask(pr)
    print(f"== {orig} ({pil.size[0]}x{pil.size[1]})")
    stats(pl, "left-net", pil.size); stats(pr, "right-net", pil.size)
    print(f"    after clean: left={int(ml.sum())}px right={int(mr.sum())}px  (small-side discard threshold: max(12, 12% of big))")
    # 未做小侧丢弃前：各侧是否过阈值
    for side, p in (("left", pl), ("right", pr)):
        cc, n = ndi.label(p > 0.5)
        sizes = sorted([int((cc == i).sum()) for i in range(1, n + 1)], reverse=True)[:4]
        print(f"    {side} raw>0.5 comps: {sizes}")
    # 与 GT 比较
    gt = np.array(Image.open(os.path.join(AUNET, "datasets", "MDD", "files", "test", "both", "label", lab)).convert("L")) > 127
    for nm, m in (("left", ml), ("right", mr)):
        inter = int((m.astype(bool) & gt).sum())
        print(f"    cleaned {nm} overlap with GT: {inter}/{int(m.sum())} (GT {int(gt.sum())})")
