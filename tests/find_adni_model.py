"""在用户给的 ADNI 切片上对比候选 2D 权重，找出能输出双侧海马的模型。"""
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from skimage import measure

SRC = Path(r"D:\Grade two master\minipaper\Attention u-net\src")
W = Path(r"D:\Grade two master\minipaper\Attention u-net\weights")
OUTS = Path(r"D:\Grade two master\minipaper\Attention u-net\outputs")
IMG = Path(r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_002_S_0295_13722_ACPC_073.jpg")
GT = Path(r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\seg_label\ADNI_002_S_0295_13722_ACPC_073.jpg")
sys.path.insert(0, str(SRC))

import config  # noqa: E402
from model import create_model  # noqa: E402
from bea_unet import BEAUNet  # noqa: E402
from bea_unet_v5 import build_v5  # noqa: E402
from bea_unet_v11 import build_v11  # noqa: E402

torch.set_num_threads(4)


def gray256(path):
    im = Image.open(path).convert("L").resize((256, 256), Image.BILINEAR)
    a = np.array(im).astype(np.float32)
    lo, hi = a.min(), a.max()
    return (a - lo) / max(hi - lo, 1e-6)


def dice(a, b):
    a, b = a.astype(bool), b.astype(bool)
    return (2 * (a & b).sum() + 1e-6) / (a.sum() + b.sum() + 1e-6)


def comps(mask):
    lab = measure.label(mask)
    out = []
    for r in measure.regionprops(lab):
        if r.area >= 20:
            out.append((int(r.area), tuple(int(x) for x in r.bbox)))
    return sorted(out, reverse=True)


gt = (np.array(Image.open(GT).convert("L").resize((256, 256), Image.NEAREST)) > 127)
print("GT components:", comps(gt), "pixels:", int(gt.sum()))

x1 = gray256(IMG)
x3 = np.stack([x1, x1, x1], axis=0)


def load_model(path, builder):
    ck = torch.load(path, map_location="cpu", weights_only=True)
    m = builder()
    sd = ck.get("ema") or ck.get("model") or ck if isinstance(ck, dict) else ck
    if isinstance(sd, dict):
        msd = m.state_dict()
        sd = {k: v for k, v in sd.items() if k in msd and getattr(v, "shape", None) == msd[k].shape}
    m.load_state_dict(sd)
    m.eval()
    return m


def predict(model, x):
    t = torch.from_numpy(x[None, None].astype(np.float32)) if x.ndim == 2 else torch.from_numpy(x[None].astype(np.float32))
    with torch.no_grad():
        out = model(t)
    if isinstance(out, (tuple, list)):
        out = out[0]
    p = torch.softmax(out, dim=1)[0, 1].numpy()
    return p


candidates = [
    ("attn_hippo", W / "attention_unet_hippocampus.pth", lambda: create_model(), 1),
    ("best_model", W / "best_model.pth", lambda: create_model(), 1),
    ("left_best", W / "left_best_model.pth", lambda: create_model(), 1),
    ("bea_adni4", W / "bea_unet_adni4_best.pth", lambda: BEAUNet(), 1),
    ("bea_demo", W / "bea_unet_demo.pth", lambda: BEAUNet(), 1),
    ("bea_randomsplit", W / "bea_unet_randomsplit_best.pth", lambda: BEAUNet(), 1),
    ("v5_cn", W / "suite_bea5_cn_best.pth", lambda: build_v5(), 3),
    ("v5_mdd(CURRENT)", W / "suite_bea5_mdd_f1_best.pth", lambda: build_v5(), 3),
    ("v11_AD", OUTS / "ds_AD_bea11_v11" / "best.pth", lambda: build_v11(), 3),
    ("v11_CN", OUTS / "ds_CN_bea11_v11" / "best.pth", lambda: build_v11(), 3),
]

for name, path, builder, ch in candidates:
    if not path.exists():
        print(name, "MISSING", path)
        continue
    try:
        m = load_model(path, builder)
        p = predict(m, x1 if ch == 1 else x3)
        pred = p >= 0.5
        print(f"{name:18s} dice={dice(pred, gt):.4f} px={int(pred.sum()):5d} "
              f"comps={comps(pred)[:4]} pmax={p.max():.3f}", flush=True)
        Image.fromarray((pred * 255).astype(np.uint8)).save(
            Path(r"D:\Grade two master\hipseg-system\tests\adni_candidates") / f"{name}.png")
    except Exception as e:
        print(f"{name:18s} ERROR {type(e).__name__}: {e}", flush=True)
