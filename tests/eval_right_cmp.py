# 比较右侧海马：镜像基线 vs 右侧专用微调模型（同一验证/测试划分，256 空间 Dice）
import os
import sys
import random

import numpy as np
import torch
import torch.nn.functional as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hipseg", "models"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import train_right_model as T  # noqa: E402


@torch.no_grad()
def eval_fn(model, xs, ys, mode="right", bs=8):
    model.eval()
    out = []
    for i in range(0, len(xs), bs):
        x = torch.from_numpy(xs[i:i + bs])[:, None]
        y = torch.from_numpy(ys[i:i + bs])
        if mode == "mirror":
            xf = torch.flip(x, dims=[2])
            logits = model(xf)
            if isinstance(logits, (tuple, list)):
                logits = logits[0]
            prob = torch.softmax(logits, dim=1)[:, 1]
            prob = torch.flip(prob, dims=[1])
        else:
            logits = model(x)
            if isinstance(logits, (tuple, list)):
                logits = logits[0]
            prob = torch.softmax(logits, dim=1)[:, 1]
        pred = (prob >= 0.5).float()
        inter = (pred * y).sum(dim=(1, 2))
        out.append(((2 * inter + 1.0) / (pred.sum(dim=(1, 2)) + y.sum(dim=(1, 2)) + 1.0)).numpy())
    return float(np.concatenate(out).mean())


def main():
    all_train = T.pair_files("train")
    all_test = T.pair_files("test")
    subjects = sorted({s for _, _, s in all_train})
    random.seed(42)
    random.shuffle(subjects)
    val_subj = set(subjects[:10])
    val_pairs = [p for p in all_train if p[2] in val_subj]
    va_x, va_y = T.load_pairs(val_pairs, stride=2, max_n=260)
    te_x, te_y = T.load_pairs(all_test, stride=4, max_n=300)
    print(f"val={len(va_x)} test={len(te_x)}")

    left_path = os.path.join(ROOT, "packaging", "left_best.pth")
    if not os.path.exists(left_path):
        left_path = r"D:\Grade two master\minipaper\Attention u-net\weights\best_model.pth"
    left = T.build_attnunet_1ch()
    sd = torch.load(left_path, map_location="cpu", weights_only=True)
    sd = sd.get("ema") or sd.get("model") or sd
    left.load_state_dict(sd)

    right_path = os.path.join(ROOT, "hipseg", "weights", "attnunet_2d_right.pth")
    right = T.build_attnunet_1ch()
    ck = torch.load(right_path, map_location="cpu", weights_only=True)
    right.load_state_dict(ck.get("model", ck))

    print("left model on val (sanity left-label style): n/a")
    print(f"VAL  mirror={eval_fn(left, va_x, va_y, 'mirror'):.4f}  right_model={eval_fn(right, va_x, va_y, 'right'):.4f}")
    print(f"TEST mirror={eval_fn(left, te_x, te_y, 'mirror'):.4f}  right_model={eval_fn(right, te_x, te_y, 'right'):.4f}")


if __name__ == "__main__":
    main()
