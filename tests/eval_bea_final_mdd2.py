# -*- coding: utf-8 -*-
"""验证论文最终模型 bea_final（MDD2，160，2.5D）在系统环境中的推理一致性与单切片退化程度。"""
import os, sys, time, glob, re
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

from bea_unet_final import build_final  # noqa

KEY = re.compile(r"^(sub-\d+)_ACPC_(\d+)$")
SIZE = 160


def load_model(path):
    m = build_final(in_channels=3, num_classes=2, gate_dist_idx=(3,),
                    with_out_dist=True, with_dpc=True)
    ck = torch.load(path, map_location="cpu", weights_only=False)
    sd = ck["ema"] if "ema" in ck else ck
    own = m.state_dict()
    missing = [k for k in own if own[k].is_floating_point() and k not in sd]
    assert not missing, f"missing weights: {missing[:5]}"
    m.load_state_dict(sd, strict=False)
    m.eval()
    m.drop_gate_dist()
    n_inf = sum(p.numel() for p in m.parameters())
    print("loaded", os.path.basename(path), "ema epoch", ck.get("epoch"), "val", ck.get("val_dice_full"), "infer params", n_inf)
    return m


class Store:
    def __init__(self, size=SIZE):
        self.size = size
        self.cache = {}

    def get(self, path):
        a = self.cache.get(path)
        if a is None:
            with Image.open(path) as im:
                g = np.array(im.convert("L"), dtype=np.float32).T
            t = torch.from_numpy(g)[None, None]
            t = F.interpolate(t, size=(self.size, self.size), mode="bilinear", align_corners=False)
            a = np.clip(t[0, 0].numpy(), 0, 255).astype(np.uint8)
            self.cache[path] = a
        return a


def norm(a):
    a = a.astype(np.float32)
    lo, hi = np.percentile(a, (0.5, 99.5))
    return np.clip((a - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)


def gt_of(store, path):
    with Image.open(path) as im:
        b = (np.array(im.convert("L")).T > 127).astype(np.float32)
    t = torch.from_numpy(b)[None, None]
    t = F.interpolate(t, size=(store.size, store.size), mode="nearest")
    return (t[0, 0].numpy() > 0.5)


def pair_files(img_dir, lab_dir):
    out = []
    for f in sorted(os.listdir(img_dir)):
        if not f.endswith(".jpg"):
            continue
        m = KEY.match(f[:-4])
        if not m:
            continue
        sub, a = m.group(1), int(m.group(2))
        lp = os.path.join(lab_dir, f"{sub}_B_{a:03d}.jpg")
        if os.path.exists(lp):
            out.append({"image": os.path.join(img_dir, f), "label": lp, "subject": sub, "sid": a})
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


@torch.no_grad()
def predict(model, pairs, store, mode="25d", bs=8):
    model.eval()
    probs = []
    for i in range(0, len(pairs), bs):
        ch = pairs[i:i + bs]
        xs = []
        for p in ch:
            if mode == "25d":
                c = [p["prev"], p["image"], p["next"]]
            else:
                c = [p["image"], p["image"], p["image"]]
            xs.append(np.stack([norm(store.get(x).astype(np.float32)) for x in c], 0))
        x = torch.from_numpy(np.stack(xs))
        probs.append(torch.softmax(model(x), 1)[:, 1].numpy())
    return np.concatenate(probs)


def metrics(probs, pairs, gts, thr=0.5):
    per = defaultdict(lambda: np.zeros(3, np.int64))
    dices_fg, fp_bg, n_bg, n_fp_bg = [], 0, 0, 0
    for pb, p, gt in zip(probs, pairs, gts):
        pr = pb > thr
        if not gt.any():
            n_bg += 1
            fp_bg += int(pr.sum())
            n_fp_bg += int(pr.any())
            continue
        dices_fg.append(2 * (pr & gt).sum() / (pr.sum() + gt.sum() + 1e-6))
        c = per[p["subject"]]
        c[0] += int((pr & gt).sum()); c[1] += int((pr & ~gt).sum()); c[2] += int((~pr & gt).sum())
    sub = [(2 * c[0]) / (2 * c[0] + c[1] + c[2] + 1e-6) for c in per.values()]
    return {"dice_slice_fg": float(np.mean(dices_fg)), "dice_subject": float(np.mean(sub)),
            "n_fg": len(dices_fg), "n_bg": n_bg, "fp_bg_vox": fp_bg, "bg_fp_slices": n_fp_bg,
            "per_subject": dict(zip(per.keys(), [round(float(x), 4) for x in sub]))}


def main():
    n_sub = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    model = load_model(os.path.join(ROOT, "hipseg", "weights", "bea_final_mdd2.pth"))
    root = os.path.join(AUNET, "data", "MDD2", "fold1", "files", "test", "both")
    pairs = attach(pair_files(os.path.join(root, "original"), os.path.join(root, "label")))
    store = Store()
    subs = sorted(set(p["subject"] for p in pairs))[:n_sub]
    sel = [p for p in pairs if p["subject"] in subs]
    gts = [gt_of(store, p["label"]) for p in sel]
    print(f"subset: {n_sub} subjects, {len(sel)} slices, fg={sum(g.any() for g in gts)}, bg={sum(not g.any() for g in gts)}")
    for mode in ("25d", "single"):
        t0 = time.time()
        pr = predict(model, sel, store, mode)
        dt = time.time() - t0
        m = metrics(pr, sel, gts)
        m.pop("per_subject")
        print(f"[{mode}] {dt:.1f}s ({dt / len(sel) * 1000:.0f} ms/slice) {m}")


if __name__ == "__main__":
    main()
