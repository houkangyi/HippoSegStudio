"""验证 2D 封装与原工程评测口径一致。"""
import sys, os, glob, numpy as np, torch
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from hipseg.core import Segmenter2D
from PIL import Image

DATA = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI4\Left\test"
img_dir = os.path.join(DATA, "original")
lab_dir = os.path.join(DATA, "label")

s2 = Segmenter2D("2d_bea5")

def dice(a, b):
    return 2*(a & b).sum()/max(1, a.sum()+b.sum())

for f in sorted(os.listdir(img_dir))[:6]:
    with Image.open(os.path.join(img_dir, f)) as im:
        mask, prob = s2.predict(im.convert("RGB"))
    lp = os.path.join(lab_dir, f.replace("_ACPC_", "_L_"))
    if not os.path.exists(lp):
        cands = glob.glob(os.path.join(lab_dir, f.split("_ACPC_")[0] + "_L_*.jpg"))
        lp = cands[0] if cands else None
    if lp and os.path.exists(lp):
        gt = np.array(Image.open(lp).convert("L")).T > 127
        import torch.nn.functional as Fn
        gt = Fn.interpolate(torch.from_numpy(gt.astype(np.float32))[None,None], size=(256,256), mode="nearest")[0,0].numpy() > 0.5
        pr256 = Fn.interpolate(torch.from_numpy((prob >= 0.5).astype(np.float32))[None,None], size=(256,256), mode="nearest")[0,0].numpy() > 0.5
        print(f, "Dice", round(float(dice(pr256, gt)),4), "pred px", int(pr256.sum()), "gt px", int(gt.sum()))
    else:
        print(f, "no label; pred px", int(mask.sum()))
