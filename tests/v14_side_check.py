# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, r"D://Grade two master//hipseg-system")
import numpy as np, torch
from PIL import Image
from hipseg.core.infer2d import Segmenter2D, _clean_mask
AU = r"D://Grade two master//minipaper//Attention u-net"
eng = Segmenter2D("2d_bilateral")
def dice(a,b):
    a=a.astype(bool); b=b.astype(bool); s=a.sum()+b.sum()
    return 2.0*(a&b).sum()/s if s else 1.0
def run(name, split, tag):
    ip = os.path.join(AU, "data", "ADNI4", "Left", split, "original", name + ".jpg")
    lp = os.path.join(AU, "data", "ADNI4", "Left", split, "label", name.replace("_ACPC_", "_L_") + ".jpg")
    rp = os.path.join(AU, "data", "ADNI4", "Right", split, "label", name.replace("_ACPC_", "_R_") + ".jpg")
    if not os.path.exists(lp): lp = os.path.join(AU, "data", "ADNI4", "Left", split, "seg_label", name + ".jpg")
    if not os.path.exists(rp): rp = os.path.join(AU, "data", "ADNI4", "Right", split, "seg_label", name + ".jpg")
    pil = Image.open(ip).convert("RGB")
    a = eng._attn_input(pil)
    x = torch.from_numpy(a[None, None])
    with torch.no_grad():
        pl = torch.softmax(eng.model(x), 1)[0, 1].numpy()
        pr = torch.softmax(eng.right_model(x), 1)[0, 1].numpy()
    ml = _clean_mask(eng._to_orig_prob(pl, pil)); mr = _clean_mask(eng._to_orig_prob(pr, pil))
    gl = np.array(Image.open(lp).convert("L")) > 127 if os.path.exists(lp) else None
    gr = np.array(Image.open(rp).convert("L")) > 127 if os.path.exists(rp) else None
    print(tag, name, "left dice", round(dice(ml, gl),4) if gl is not None else None, "right dice", round(dice(mr, gr),4) if gr is not None else None)
run("ADNI_002_S_0729_153075_ACPC_079", "test", "unseen")
run("ADNI_002_S_0295_13722_ACPC_070", "train", "seen")
run("ADNI_002_S_0816_49010_ACPC_063", "train", "seen")
