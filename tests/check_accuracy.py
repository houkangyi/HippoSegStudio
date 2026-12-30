"""对照原工程评测口径，验证封装推理指标是否正常。"""
import sys, glob, numpy as np, torch
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from hipseg.core import Segmenter3D

CACHE = r"D:\Grade two master\minipaper\3D RAB-UNet\data\cache"
ORIG = r"D:\Grade two master\minipaper\3D RAB-UNet"
sys.path.insert(0, ORIG)
from src.models import build_model as orig_build
from src.inference import sliding_window_prob as orig_swp, prob_to_label as orig_p2l, postprocess_label as orig_post
from src.data.preprocess import load_cache, normalize as orig_norm


def dice(a, b, c):
    x, y = (a == c), (b == c)
    return 2 * (x & y).sum() / max(1, x.sum() + y.sum())


ck = torch.load(ORIG + r"\weights\f1_rabunet3d_best.pth", map_location="cpu", weights_only=True)
m_orig = orig_build("rabunet3d", nclass=3, ch=(16, 32, 64, 128), bottleneck=256)
m_orig.load_state_dict(ck["model"])
m_orig.eval()

s3 = Segmenter3D("3d_rabunet", patch=64, stride=32)
# 强制两者权重一致（结构相同）
s3.model.load_state_dict(ck["model"])

for p in sorted(glob.glob(CACHE + r"\sub-*.npz"))[:4]:
    img, lab, sp = load_cache(CACHE, p.split("\\")[-1][:-4])
    # 原工程路径
    prob_o = orig_swp(m_orig, img, patch=(64,)*3, stride=(32,)*3, nclass=3, device="cpu")
    lo = orig_post(orig_p2l(prob_o), nclass=3, fill_holes=True)
    # 封装路径
    lm = s3.predict(img, already_normalized=True)
    agree = (lo == lm).mean()
    print(p.split("\\")[-1], "orig dice L/R", round(dice(lo,lab,1),4), round(dice(lo,lab,2),4),
          "| mine dice L/R", round(dice(lm,lab,1),4), round(dice(lm,lab,2),4),
          "| agree", round(float(agree),5),
          "counts orig", [(lo==i).sum() for i in (1,2)], "mine", [(lm==i).sum() for i in (1,2)], flush=True)
