# -*- coding: utf-8 -*-
"""在旧版 MDD 数据集（datasets/MDD，208×245 左右、256×256 输入）上比较：
   - BEA-UNet v5（bea5_mdd_f1.pth，训练域即此数据集）
   - BEA-UNet final（本次论文最终模型，MDD2 固定 ROI、160 输入）
分别测 2.5D 真相邻层 与 单切片三通道复制（系统部署时的形态）。
"""
import os, sys, time, re
from collections import defaultdict

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

ROOT = r"D:\Grade two master\hipseg-system"
AUNET = r"D:\Grade two master\minipaper\Attention u-net"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "hipseg", "models"))
torch.set_num_threads(4)

from bea_unet_final import build_final
from bea_unet_v5 import build_v5

KEY = re.compile(r"^(sub-\d+)_ACPC_(\d+)$")


class Store:
    def __init__(self, size):
        self.size = size
        self.cache = {}

    def get(self, path):
        k = (path, self.size)
        a = self.cache.get(k)
        if a is None:
            with Image.open(path) as im:
                g = np.array(im.convert("L"), dtype=np.float32).T   # 与训练一致：先转置再 resize
            t = torch.from_numpy(g)[None, None]
            t = F.interpolate(t, size=(self.size, self.size), mode="bilinear", align_corners=False)
            a = np.clip(t[0, 0].numpy(), 0, 255).astype(np.uint8)   # (H,W) 与系统 _resize 前转置等价
            self.cache[k] = a
        return a

    def gt(self, path, img_path):
        k = ("gt", path, img_path)
        a = self.cache.get(k)
        if a is None:
            with Image.open(path) as im:
                b = (np.array(im.convert("L")).T > 127).astype(np.float32)
            t = torch.from_numpy(b)[None, None]
            t = F.interpolate(t, size=(self.size, self.size), mode="nearest")
            a = (t[0, 0].numpy() > 0.5)
            self.cache[k] = a
        return a


def norm(a):
    a = a.astype(np.float32)
    lo, hi = np.percentile(a, (0.5, 99.5))
    return np.clip((a - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)


def pair_files(d):
    out = []
    for f in sorted(os.listdir(os.path.join(d, "original"))):
        if not f.endswith(".jpg"):
            continue
        m = KEY.match(f[:-4])
        if not m:
            continue
        sub, a = m.group(1), int(m.group(2))
        lp = os.path.join(d, "label", f"{sub}_B_{a:03d}.jpg")
        if os.path.exists(lp):
            out.append({"image": os.path.join(d, "original", f), "label": lp, "subject": sub, "sid": a})
    return out


def attach(pairs):
    g = defaultdict(dict)
    for p in pairs:
        g[p["subject"]][p["sid"]] = p["image"]
    for p in pairs:
        m = g[p["subject"]]
        p["prev"] = m.get(p["sid"] - 1, p["image"])
        p["next"] = m.get(p["sid"] + 1, p["image"])
    return pairs


def load_final():
    m = build_final(in_channels=3, num_classes=2, gate_dist_idx=(3,), with_out_dist=True, with_dpc=True)
    ck = torch.load(os.path.join(ROOT, "hipseg", "weights", "bea_final_mdd2.pth"), map_location="cpu", weights_only=False)
    m.load_state_dict(ck["ema"], strict=False); m.eval(); m.drop_gate_dist()
    return m


def load_v5():
    m = build_v5(in_channels=3, num_classes=2, dist_gate_idx=(3,))
    ck = torch.load(os.path.join(ROOT, "hipseg", "weights", "bea5_mdd_f1.pth"), map_location="cpu", weights_only=False)
    sd = ck.get("ema") or ck.get("model") or ck
    missing, unexpected = m.load_state_dict(sd, strict=False)
    assert not missing, missing[:5]
    if hasattr(m, "remove_training_only_heads"):
        m.remove_training_only_heads()
    m.eval()
    return m


@torch.no_grad()
def predict(model, pairs, store, size, mode, bs=8):
    model.eval()
    probs = []
    for i in range(0, len(pairs), bs):
        xs = []
        for p in pairs[i:i + bs]:
            c = [p["prev"], p["image"], p["next"]] if mode == "25d" else [p["image"]] * 3
            xs.append(np.stack([norm(store.get(x).astype(np.float32)) for x in c], 0))
        probs.append(torch.softmax(model(torch.from_numpy(np.stack(xs))), 1)[:, 1].numpy())
    return np.concatenate(probs)


def metrics(probs, pairs, store):
    per = defaultdict(lambda: np.zeros(3, np.int64))
    dices, fp_bg, n_bg = [], 0, 0
    for pb, p in zip(probs, pairs):
        gt = store.gt(p["label"], p["image"])
        pr = pb > 0.5
        if not gt.any():
            n_bg += 1; fp_bg += int(pr.sum()); continue
        dices.append(2 * (pr & gt).sum() / (pr.sum() + gt.sum() + 1e-6))
        c = per[p["subject"]]
        c[0] += int((pr & gt).sum()); c[1] += int((pr & ~gt).sum()); c[2] += int((~pr & gt).sum())
    sub = [(2 * c[0]) / (2 * c[0] + c[1] + c[2] + 1e-6) for c in per.values()]
    return {"dice_slice": round(float(np.mean(dices)), 4), "dice_subject": round(float(np.mean(sub)), 4),
            "n_fg": len(dices), "n_bg": n_bg, "fp_bg_vox": fp_bg}


def main():
    n_sub = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    d = os.path.join(AUNET, "datasets", "MDD", "files", "test", "both")
    pairs = attach(pair_files(d))
    subs = sorted(set(p["subject"] for p in pairs))[:n_sub]
    sel = [p for p in pairs if p["subject"] in subs]
    print(f"old-MDD subset: {n_sub} subjects, {len(sel)} slices")
    m_final, m_v5 = load_final(), load_v5()
    s160, s256 = Store(160), Store(256)
    tests = [
        ("bea_final(160) 2.5D", m_final, s160, "25d"),
        ("bea_final(160) single", m_final, s160, "single"),
        ("bea5(256) 2.5D", m_v5, s256, "25d"),
        ("bea5(256) single", m_v5, s256, "single"),
    ]
    for name, m, st, mode in tests:
        t0 = time.time()
        pr = predict(m, sel, st, st.size, mode)
        dt = time.time() - t0
        print(f"{name:24s} {dt:5.1f}s {metrics(pr, sel, st)}")


if __name__ == "__main__":
    main()
