# ====================== 右侧海马专用 2D 模型微调 ======================
"""用 ADNI4/Right 的右侧海马标签微调单通道 Attention U-Net。

- 预处理严格对齐推理端：灰度 -> 转置 (W,H) -> 双线性 256 -> 0-1 归一化
- 标签同样转置后用最近邻缩放到 256（二值 0/1）
- 从左侧 best_model.pth 初始化（特征可迁移），仅少量 epoch 微调
- 按受试者划分训练/验证，输出权重到 hipseg/weights/attnunet_2d_right.pth
"""
import os
import re
import sys
import json
import time
import glob
import random
from collections import defaultdict

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "hipseg", "models")
sys.path.insert(0, MODELS)
from attn_unet_1ch import build_attnunet_1ch  # noqa: E402

DATA = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI4\Right"
INIT = os.path.join(ROOT, "hipseg", "weights", "attnunet_2d_right.pth")
if not os.path.exists(INIT):
    INIT = os.path.join(ROOT, "packaging", "right_epoch3.pth")
if not os.path.exists(INIT):
    INIT = r"D:\Grade two master\minipaper\Attention u-net\weights\best_model.pth"
OUT = os.path.join(ROOT, "hipseg", "weights", "attnunet_2d_right.pth")
RESUME = os.path.join(ROOT, "packaging", "right_run2_0726.pth")
LOG = os.path.join(ROOT, "packaging", "train_right3.log")

random.seed(42)
np.random.seed(42)
torch.manual_seed(42)
torch.set_num_threads(14)
DEV = torch.device("cpu")


def log(msg):
    s = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(s, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def pair_files(split):
    orig_dir = os.path.join(DATA, split, "original")
    lab_dir = os.path.join(DATA, split, "label")
    orig = {f: os.path.join(orig_dir, f) for f in os.listdir(orig_dir) if f.lower().endswith(".jpg")}
    pairs = []
    for lf in sorted(os.listdir(lab_dir)):
        if not lf.lower().endswith(".jpg"):
            continue
        # ADNI_..._ACPC_066.jpg <-> ADNI_..._R_066.jpg
        m = re.match(r"(.+)_R_(\d+)\.jpg$", lf)
        if not m:
            continue
        subj, idx = m.group(1), m.group(2)
        of = f"{subj}_ACPC_{idx}.jpg"
        op = orig.get(of)
        if op is None:
            # 兼容少量无 ACPC 命名
            cand = [k for k in orig if k.endswith(f"_{idx}.jpg") and subj.split("_", 4)[-1] in k]
            if cand:
                op = orig[cand[0]]
        if op is not None:
            pairs.append((op, os.path.join(lab_dir, lf), subj))
    return pairs


def prep_img(path):
    with Image.open(path) as im:
        g = np.array(im.convert("L"), dtype=np.float32).T  # (W,H) 对齐推理
    t = torch.from_numpy(g)[None, None]
    t = F.interpolate(t, size=(256, 256), mode="bilinear", align_corners=False)
    a = t[0, 0].numpy()
    lo, hi = float(a.min()), float(a.max())
    a = (a - lo) / max(hi - lo, 1e-6)
    return a.astype(np.float32)


def prep_lab(path):
    with Image.open(path) as im:
        m = (np.array(im.convert("L")) > 127).astype(np.float32).T
    t = torch.from_numpy(m)[None, None]
    t = F.interpolate(t, size=(256, 256), mode="nearest")
    return (t[0, 0].numpy() > 0.5).astype(np.float32)


def load_pairs(pairs, max_n=None, stride=1):
    xs, ys = [], []
    sel = pairs[::stride]
    if max_n:
        sel = sel[:max_n]
    for op, lp, _ in sel:
        try:
            l = prep_lab(lp)
            if l.sum() < 6:          # 跳过几乎无目标的边缘切片
                continue
            x = prep_img(op)
            xs.append(x)
            ys.append(l)
        except Exception:
            continue
    if not xs:
        return np.zeros((0, 256, 256), np.float32), np.zeros((0, 256, 256), np.float32)
    return np.stack(xs), np.stack(ys)


def dice_soft(prob, y):
    inter = (prob * y).sum(dim=(1, 2))
    return (2 * inter + 1.0) / (prob.sum(dim=(1, 2)) + y.sum(dim=(1, 2)) + 1.0)


@torch.no_grad()
def evaluate(model, xs, ys, bs=8):
    """返回硬阈值 Dice（argmax 后）与软 Dice 两个指标。"""
    model.eval()
    hard, soft = [], []
    for i in range(0, len(xs), bs):
        x = torch.from_numpy(xs[i:i + bs])[:, None].to(DEV)
        y = torch.from_numpy(ys[i:i + bs]).to(DEV)
        logits = model(x)
        if isinstance(logits, (tuple, list)):
            logits = logits[0]
        prob = torch.softmax(logits, dim=1)[:, 1]
        pred = (prob >= 0.5).float()
        inter = (pred * y).sum(dim=(1, 2))
        hard.append(((2 * inter + 1.0) / (pred.sum(dim=(1, 2)) + y.sum(dim=(1, 2)) + 1.0)).cpu().numpy())
        soft.append(dice_soft(prob, y).cpu().numpy())
    model.train()
    return (float(np.concatenate(hard).mean()) if hard else 0.0,
            float(np.concatenate(soft).mean()) if soft else 0.0)


def augmented(x, y):
    # 仅轻度空间平移 + 亮度扰动（不做水平翻转，避免左右语义改变）
    dx, dy = random.randint(-6, 6), random.randint(-6, 6)
    x = np.roll(np.roll(x, dx, axis=0), dy, axis=1)
    y = np.roll(np.roll(y, dx, axis=0), dy, axis=1)
    if random.random() < 0.5:
        x = x * random.uniform(0.9, 1.1)
    return x, y


def main():
    t0 = time.time()
    all_train = pair_files("train")
    all_test = pair_files("test")
    subjects = sorted({s for _, _, s in all_train})
    random.shuffle(subjects)
    val_subj = set(subjects[:10])
    train_pairs = [p for p in all_train if p[2] not in val_subj]
    val_pairs = [p for p in all_train if p[2] in val_subj]
    log(f"pairs train={len(train_pairs)} val={len(val_pairs)} test={len(all_test)} val_subj={sorted(val_subj)[:3]}")

    log("loading data ...")
    tr_x, tr_y = load_pairs(train_pairs, stride=3)
    va_x, va_y = load_pairs(val_pairs, stride=2, max_n=260)
    te_x, te_y = load_pairs(all_test, stride=4, max_n=300)
    log(f"loaded train {len(tr_x)} val {len(va_x)} test {len(te_x)} in {time.time()-t0:.1f}s")

    model = build_attnunet_1ch()
    init_path = RESUME if os.path.exists(RESUME) else INIT
    log(f"init from {init_path}")
    sd = torch.load(init_path, map_location="cpu", weights_only=True)
    sd = sd.get("ema") or sd.get("model") or sd
    model.load_state_dict(sd)
    model.to(DEV)
    model.train()

    best = -1.0
    try:
        ck0 = torch.load(init_path, map_location="cpu", weights_only=True)
        if isinstance(ck0, dict) and "val_dice" in ck0:
            best = float(ck0["val_dice"])
    except Exception:
        pass
    log(f"start best_val={best:.4f}")

    opt = torch.optim.Adam(model.parameters(), lr=5.0e-5)
    epochs = 4
    bs = 8
    steps_per_epoch = max(1, len(tr_x) // bs)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs * steps_per_epoch)

    rng = np.random.default_rng(123)
    for ep in range(1, epochs + 1):
        idx = rng.permutation(len(tr_x))
        tot = 0.0
        te = time.time()
        for i in range(0, len(idx) - bs + 1, bs):
            b = idx[i:i + bs]
            xb, yb = [], []
            for j in b:
                xx, yy = augmented(tr_x[j], tr_y[j])
                xb.append(xx)
                yb.append(yy)
            x = torch.from_numpy(np.stack(xb))[:, None].to(DEV)
            y = torch.from_numpy(np.stack(yb)).to(DEV)
            opt.zero_grad()
            logits = model(x)
            if isinstance(logits, (tuple, list)):
                logits = logits[0]
            # 两类交叉熵（同时约束前景与背景通道）+ 前景软 Dice
            prob = torch.softmax(logits, dim=1)[:, 1]
            loss = F.cross_entropy(logits, y.long()) + 0.5 * (1.0 - dice_soft(prob, y).mean())
            loss.backward()
            opt.step()
            sched.step()
            tot += float(loss.item())
        va_hard, va_soft = evaluate(model, va_x, va_y)
        log(f"epoch {ep}/{epochs} loss={tot/max(1,len(tr_x)//bs):.4f} val_hard={va_hard:.4f} val_soft={va_soft:.4f} sec={time.time()-te:.0f}")
        if va_hard > best:
            best = va_hard
            os.makedirs(os.path.dirname(OUT), exist_ok=True)
            torch.save({"model": model.state_dict(), "val_dice": va_hard, "val_soft": va_soft,
                        "epoch": ep, "arch": "attnunet_1ch_right"}, OUT)
            log(f"saved best -> {OUT} (val_hard={va_hard:.4f})")

    ck = torch.load(OUT, map_location="cpu", weights_only=True)
    model.load_state_dict(ck["model"])
    te_hard, te_soft = evaluate(model, te_x, te_y)
    log(f"FINAL test_hard={te_hard:.4f} test_soft={te_soft:.4f} best_val={best:.4f} total_sec={time.time()-t0:.0f}")


if __name__ == "__main__":
    main()
