# ====================== 滑动窗口推理 ======================
"""推理与训练的解耦点：训练用随机 patch，推理必须在无真值条件下覆盖整个 ROI。

128^3 的 ROI 若 patch>=128 则退化为单窗口；整脑（208x300x320）推理时
用 96^3 / stride 64 的滑窗 + 高斯权重，避免拼接缝。
"""

import numpy as np
import torch


def _gaussian_1d(n: int, sigma: float) -> np.ndarray:
    x = np.arange(n, dtype=np.float32) - (n - 1) / 2.0
    return np.exp(-(x ** 2) / (2 * sigma ** 2))


def gaussian_window(shape, sigma_scale: float = 0.125) -> np.ndarray:
    w = np.ones(shape, dtype=np.float32)
    for ax, n in enumerate(shape):
        g = _gaussian_1d(n, max(n * sigma_scale, 1e-3))
        g = g / g.max()
        shape_ = [1, 1, 1]
        shape_[ax] = n
        w = w * g.reshape(shape_)
    return np.maximum(w, 1e-3)


@torch.no_grad()
def _sliding_once(model, volume: np.ndarray, patch=(96, 96, 96),
                  stride=(64, 64, 64), nclass: int = 3,
                  device="cpu", amp_dtype=None):
    """输入 volume: (D,H,W) float32，输出 (nclass,D,H,W) 概率图。"""
    model.eval()
    patch = tuple(min(p, s) for p, s in zip(patch, volume.shape))
    stride = tuple(min(st, p) for st, p in zip(stride, patch))

    # 补齐到"不小于 patch 且 (边长-patch) 能被 stride 整除"，保证最后一窗贴边
    pads = []
    for s, p, st in zip(volume.shape, patch, stride):
        extra = max(0, p - s)
        rem = (s + extra - p) % st
        extra += (st - rem) % st
        pads.append(int(extra))
    pad_width = [(0, e) for e in pads]
    vol = np.pad(volume, pad_width, mode="constant", constant_values=0.0)

    acc = np.zeros((nclass, *vol.shape), dtype=np.float32)
    wsum = np.zeros(vol.shape, dtype=np.float32)
    win = gaussian_window(patch)

    starts = [range(0, max(1, vol.shape[a] - patch[a] + 1), stride[a]) for a in range(3)]
    for z in starts[0]:
        for y in starts[1]:
            for x in starts[2]:
                sl = (slice(z, z + patch[0]), slice(y, y + patch[1]), slice(x, x + patch[2]))
                inp = torch.from_numpy(vol[sl])[None, None].to(device)
                if amp_dtype is not None and device != "cpu":
                    with torch.autocast(device_type="cuda", dtype=amp_dtype):
                        logits = model(inp)
                else:
                    logits = model(inp)
                prob = torch.softmax(logits, dim=1)[0].float().cpu().numpy()
                acc[(slice(None),) + sl] += prob * win
                wsum[sl] += win

    prob = acc / np.maximum(wsum[None], 1e-6)
    prob = prob[:, :volume.shape[0], :volume.shape[1], :volume.shape[2]]
    return prob.astype(np.float32)


@torch.no_grad()
def sliding_window_prob(model, volume: np.ndarray, patch=(96, 96, 96),
                        stride=(64, 64, 64), nclass: int = 3,
                        device="cpu", amp_dtype=None, tta: bool = False,
                        lr_axis: int = 0):
    """滑窗推理；tta=True 时对 8 种翻转做平均（概率域）。

    左右轴翻转必须把 1/2 类互换：翻转后的左海马在解剖位置上与右海马不可区分，
    网络会按"右侧结构"输出类别 2，翻回原空间若不换类就会把左右判反
    （与训练增强里"翻转同步交换标签"是同一件事）。
    其余两轴翻转不改变左右归属。
    """
    if not tta:
        return _sliding_once(model, volume, patch, stride, nclass, device, amp_dtype)

    acc, n = None, 0
    for fx in (0, 1):
        for fy in (0, 1):
            for fz in (0, 1):
                v = volume
                if fx:
                    v = np.flip(v, 0)
                if fy:
                    v = np.flip(v, 1)
                if fz:
                    v = np.flip(v, 2)
                p = _sliding_once(model, np.ascontiguousarray(v), patch, stride,
                                  nclass, device, amp_dtype)
                if fz:
                    p = np.flip(p, 3)
                if fy:
                    p = np.flip(p, 2)
                if fx:
                    p = np.flip(p, 1)
                    idx = list(range(nclass))
                    idx[1], idx[2] = idx[2], idx[1]
                    p = p[idx]
                acc = p if acc is None else acc + p
                n += 1
    return (acc / n).astype(np.float32)


def prob_to_label(prob: np.ndarray) -> np.ndarray:
    return prob.argmax(0).astype(np.uint8)


def postprocess_label(lab: np.ndarray, nclass: int = 3, fill_holes: bool = True) -> np.ndarray:
    """解剖先验后处理：每类只保留最大连通域，并填内部空洞。

    海马是单一连通结构，模型却会同时点亮杏仁核、内嗅区等邻近团块
    （实测最大假阳性为双侧、比海马靠前约 18mm 的成对团块）。
    保留最大连通域可直接去掉这类语义误判，10 例测试上 Dice 提升约 0.05。
    """
    from scipy import ndimage as ndi

    out = np.zeros_like(lab)
    for c in range(1, nclass):
        m = lab == c
        if not m.any():
            continue
        cc, n = ndi.label(m)
        if n > 1:
            sz = ndi.sum(m, cc, range(1, n + 1))
            m = cc == (1 + int(np.argmax(sz)))
        if fill_holes:
            m = ndi.binary_fill_holes(m)
        out[m] = c
    return out.astype(np.uint8)
