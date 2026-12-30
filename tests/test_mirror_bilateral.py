"""验证：用左侧模型 + 水平翻转得到右侧海马掩膜。"""
import sys
import numpy as np
import torch

sys.path.insert(0, r"D:\Grade two master\minipaper\Attention u-net\src")
from dataset import get_val_transforms
from model import create_model
from skimage import measure

IMG = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_002_S_0295_13722_ACPC_073.jpg"
LAB_L = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\train\label\ADNI_002_S_0295_13722_L_073.jpg"
LAB_R = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI4\Right\train\label\ADNI_002_S_0295_13722_R_073.jpg"

tf = get_val_transforms()
d = tf({"image": IMG, "label": LAB_L})
dr = tf({"image": IMG, "label": LAB_R})
x = d["image"][None]
gL = d["label"][0].numpy() > 0.5
gR = dr["label"][0].numpy() > 0.5

m = create_model()
sd = torch.load(r"D:\Grade two master\minipaper\Attention u-net\weights\best_model.pth",
                map_location="cpu", weights_only=True)
m.load_state_dict(sd)
m.eval()


def pred(t):
    with torch.no_grad():
        out = m(t)
    return torch.softmax(out, dim=1)[0, 1].numpy() >= 0.5


def dice(a, b):
    return (2 * (a & b).sum() + 1e-6) / (a.sum() + b.sum() + 1e-6)


pL = pred(x)
print("left dice", round(float(dice(pL, gL)), 4), "px", int(pL.sum()))

for axis in (1, 2):
    xf = torch.flip(x, dims=(axis,))
    pf = pred(xf)
    pr = np.flip(pf, axis=axis - 1 if axis >= 1 else 0)
    print(f"flip dim {axis}: right dice={dice(pr, gR):.4f} px={int(pr.sum())} "
          f"overlap_left={int((pr & pL).sum())}")
    cs = sorted([(int(r.area), tuple(int(v) for v in r.bbox))
                 for r in measure.regionprops(measure.label(pr)) if r.area > 20], reverse=True)
    print("  comps", cs[:3])
print("gR comps", sorted([(int(r.area), tuple(int(v) for v in r.bbox))
                          for r in measure.regionprops(measure.label(gR)) if r.area > 20], reverse=True)[:3])
