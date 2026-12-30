# -*- coding: utf-8 -*-
import sys, os, time
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
import numpy as np
from PIL import Image
from hipseg.core.infer2d import Segmenter2D, pick_2d_model, segment_2d

AU = r"D:\Grade two master\minipaper\Attention u-net"


def dice(a, b):
    a = a.astype(bool); b = b.astype(bool); s = a.sum() + b.sum()
    return 2.0 * (a & b).sum() / s if s else 1.0


import glob
_od = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "original")
_ld = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "label")
p1 = p1b = None
for _f in sorted(glob.glob(os.path.join(_od, "sub-718216_ACPC_*.jpg"))):
    _sid = _f[-7:-4]
    _lp = os.path.join(_ld, f"sub-718216_B_{_sid}.jpg")
    if os.path.exists(_lp):
        _g = np.array(Image.open(_lp).convert("L")) > 127
        if _g.sum() > 150:
            if p1 is None: p1 = _f
            elif p1b is None: p1b = _f; break
print("chosen MDD2:", os.path.basename(p1), os.path.basename(p1b))
p2 = os.path.join(AU, "datasets", "MDD", "files", "test", "both", "original", "sub-718318_ACPC_148.jpg")
p3 = os.path.join(AU, "data", "ADNI", "test", "img", "ADNI_002_S_0295_13722_ACPC_073.jpg")
for p in (p1, p2, p3):
    print("pick", os.path.basename(p), "->", pick_2d_model(p))

for key, p in (("2d_bea_final", p1), ("2d_bea_final", p1b), ("2d_bea5", p2), ("2d_bilateral", p3)):
    t0 = time.time(); eng = Segmenter2D(key); tload = time.time() - t0
    t0 = time.time()
    mask, prob = eng.predict(Image.open(p).convert("RGB"))
    dt = time.time() - t0
    print(f"{key}: load {tload:.2f}s predict {dt:.2f}s mask area {int(mask.sum())} prob max {prob.max():.3f} name={eng.model_name}")

m1, _, n1 = segment_2d(p1, "2d_bea_final")
g1 = np.array(Image.open(os.path.join(_ld, "sub-718216_B_" + p1[-7:-4] + ".jpg")).convert("L")) > 127
print("MDD2 081 GT area", int(g1.sum()), "dice vs GT:", round(dice(m1, g1), 4), n1)
m1b, _, _ = segment_2d(p1b, "2d_bea_final")
g1b = np.array(Image.open(os.path.join(_ld, "sub-718216_B_" + p1b[-7:-4] + ".jpg")).convert("L")) > 127
print("MDD2 080 GT area", int(g1b.sum()), "dice vs GT:", round(dice(m1b, g1b), 4))

m2, _, n2 = segment_2d(p2, "2d_bea5")
g2 = np.array(Image.open(os.path.join(AU, "datasets", "MDD", "files", "test", "both", "label", "sub-718318_B_148.jpg")).convert("L")) > 127
print("MDD old 148 GT area", int(g2.sum()), "dice vs GT:", round(dice(m2, g2), 4), n2)

# ADNI 之前的三张“失败切片”：新左模型 vs 左右真值并集
def run_adni(name, side_dir):
    ip = os.path.join(AU, "data", "ADNI4", side_dir[0], side_dir[1], "original", name + ".jpg")
    lp = os.path.join(AU, "data", "ADNI4", side_dir[0], side_dir[1], "label", name.replace("_ACPC_", "_L_" if side_dir[0]=="Left" else "_R_") + ".jpg")
    if not (os.path.exists(ip) and os.path.exists(lp)):
        print("missing", name, side_dir); return
    m, _, _ = segment_2d(ip, "2d_bilateral")
    g = np.array(Image.open(lp).convert("L")) > 127
    print(f"ADNI {name} [{side_dir[0]}/{side_dir[1]}] mask={int(m.sum())} gt={int(g.sum())} dice={dice(m,g):.4f}")

eng = Segmenter2D("2d_bilateral")
for nm, sd in (("ADNI_002_S_0729_153075_ACPC_079", ("Left","test")),
               ("ADNI_002_S_0295_13722_ACPC_070", ("Left","train")),
               ("ADNI_002_S_0816_49010_ACPC_063", ("Left","train"))):
    run_adni(nm, sd)
