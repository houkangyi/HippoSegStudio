"""在 MDD 测试集上用真实 2.5D 相邻切片验证 2D 封装（显示坐标 H×W 对比）。"""
import sys, os, re
import numpy as np
from PIL import Image
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from hipseg.core import Segmenter2D

D = r"D:\Grade two master\minipaper\Attention u-net\datasets\MDD\files\test\both"
IMG, LAB = os.path.join(D, "original"), os.path.join(D, "label")
s2 = Segmenter2D("2d_bea5")
pat = re.compile(r"(.+)_ACPC_(\d+)\.jpg")
groups = {}
for f in os.listdir(IMG):
    m = pat.match(f)
    if m:
        groups.setdefault(m.group(1), {})[int(m.group(2))] = os.path.join(IMG, f)

def dice(a, b):
    return 2*(a & b).sum()/max(1, a.sum()+b.sum())

for sub in sorted(groups)[:6]:
    zs = sorted(groups[sub]); z = zs[len(zs)//2]
    cur = groups[sub][z]
    prev = groups[sub].get(z-1); nxt = groups[sub].get(z+1)
    with Image.open(cur) as im:
        mask, prob = s2.predict(im.convert("RGB"),
                                neighbor_prev=Image.open(prev).convert("RGB") if prev else None,
                                neighbor_next=Image.open(nxt).convert("RGB") if nxt else None)
    lp = os.path.join(LAB, f"{sub}_B_{z:03d}.jpg")
    if not os.path.exists(lp):
        print("no label", lp); continue
    gt = np.array(Image.open(lp).convert("L")) > 127   # 显示坐标 (H,W)，与 mask 同向
    print(sub, z, "img", Image.open(cur).size, "mask", mask.shape, "gt", gt.shape,
          "Dice", round(float(dice(mask.astype(bool), gt)),4),
          "pred", int(mask.sum()), "gt", int(gt.sum()))
