# -*- coding: utf-8 -*-
"""ADNI4 Left/Right 测试集上比较：系统当前双侧模型 vs 仓库中 ADNI4 训练得到的 left_best_model。"""
import os, sys, re, time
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

from attn_unet_1ch import build_attnunet_1ch


def load1ch(path):
    m = build_attnunet_1ch()
    ck = torch.load(path, map_location="cpu", weights_only=False)
    sd = ck.get("ema") or ck.get("model") or ck if isinstance(ck, dict) else ck
    m.load_state_dict(sd, strict=True)
    m.eval()
    return m


@torch.no_grad()
def predict(model, paths, bs=8):
    out = []
    for i in range(0, len(paths), bs):
        xs = []
        for p in paths[i:i + bs]:
            with Image.open(p) as im:
                g = np.array(im.convert("L"), dtype=np.float32).T
            t = torch.from_numpy(g)[None, None]
            a = F.interpolate(t, size=(256, 256), mode="bilinear", align_corners=False)[0, 0].numpy()
            a = np.clip(a, 0, 255)
            lo, hi = float(a.min()), float(a.max())
            xs.append((a - lo) / max(hi - lo, 1e-6))
        x = torch.from_numpy(np.stack(xs))[:, None]
        out.append(torch.softmax(model(x), 1)[:, 1].numpy())
    return np.concatenate(out)


def pair(side):
    d = os.path.join(AUNET, "data", "ADNI4", side, "test")
    imgs = sorted(os.listdir(os.path.join(d, "original")))
    tag = "L" if side == "Left" else "R"
    pairs = []
    for f in imgs:
        if not f.endswith(".jpg"):
            continue
        m = re.match(r"^(.+)_ACPC_(\d+)\.jpg$", f)
        if not m:
            continue
        pre, sid = m.group(1), int(m.group(2))
        lp = os.path.join(d, "label", f"{pre}_{tag}_{sid:03d}.jpg")
        if os.path.exists(lp):
            pairs.append({"image": os.path.join(d, "original", f), "label": lp, "subject": pre})
    return pairs


def gt_of(p):
    with Image.open(p["label"]) as im:
        b = np.array(im.convert("L")).T > 127   # 与网络输入同一 (W,H) 转置坐标
    t = torch.from_numpy(b.astype(np.float32))[None, None]
    a = F.interpolate(t, size=(256, 256), mode="nearest")[0, 0].numpy() > 0.5
    return a


def metrics(probs, pairs):
    per = defaultdict(lambda: np.zeros(3, np.int64))
    dices = []
    for pb, p in zip(probs, pairs):
        gt = p["gt"]
        pr = pb > 0.5
        if not gt.any():
            continue
        dices.append(2 * (pr & gt).sum() / (pr.sum() + gt.sum() + 1e-6))
        c = per[p["subject"]]
        c[0] += int((pr & gt).sum()); c[1] += int((pr & ~gt).sum()); c[2] += int((~pr & gt).sum())
    sub = [(2 * c[0]) / (2 * c[0] + c[1] + c[2] + 1e-6) for c in per.values()]
    return {"n": len(pairs), "subjects": len(per), "dice_slice": round(float(np.mean(dices)), 4),
            "dice_subject": round(float(np.mean(sub)), 4)}


def main():
    app_l = load1ch(os.path.join(ROOT, "hipseg", "weights", "attnunet_2d_bilateral.pth"))
    repo_l = load1ch(os.path.join(AUNET, "weights", "left_best_model.pth"))
    app_r = load1ch(os.path.join(ROOT, "hipseg", "weights", "attnunet_2d_right.pth"))
    for side, models in (("Left", [("app-left", app_l), ("repo-left_best", repo_l)]),
                         ("Right", [("app-right", app_r)])):
        pairs = pair(side)
        for p in pairs:
            p["gt"] = gt_of(p)
        print(f"== ADNI4/{side} test: {len(pairs)} slices")
        for name, m in models:
            t0 = time.time()
            pr = predict(m, [p["image"] for p in pairs])
            print(f"  {name:16s} {time.time()-t0:5.1f}s {metrics(pr, pairs)}")


if __name__ == "__main__":
    main()
