# ====================== 三维海马体分割推理 ======================
"""封装 3D RAB-UNet（本文方法）与基础 3D U-Net（降级）。

输入支持：
  - NIfTI (.nii / .nii.gz)：整脑 T1，按固定 ROI [39:167,66:194,95:223] 裁 128³
  - .npz 缓存（img 字段，来自原工程 build_cache.py）
预处理与训练完全一致：非零体素 1%/99% 分位裁剪 + z-score。
推理：滑窗 patch=64 / stride=32 + 高斯权重融合 + argmax + 每类最大连通域后处理。
"""
import sys
from pathlib import Path

import numpy as np
import torch
import nibabel as nib

from .. import config

_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
if str(_MODELS_DIR) not in sys.path:
    sys.path.insert(0, str(_MODELS_DIR))

from networks3d import build_model                    # noqa: E402
from inference3d import sliding_window_prob, prob_to_label, postprocess_label  # noqa: E402


def _normalize_volume(img: np.ndarray) -> np.ndarray:
    """1%/99% 分位裁剪 + z-score，仅统计非零体素（与原 preprocess.normalize 一致）。"""
    sel = img > 0
    if sel.sum() < 100:
        sel = np.ones_like(img, dtype=bool)
    vals = img[sel]
    lo, hi = np.percentile(vals, 1.0), np.percentile(vals, 99.0)
    if hi <= lo:
        hi = lo + 1.0
    img = np.clip(img, lo, hi)
    m, s = float(img[sel].mean()), float(img[sel].std())
    return ((img - m) / (s + 1e-6)).astype(np.float32)


def load_full_volume(path: str):
    """返回原始网格的体数据与间距（供交互切片/三维建模使用）。"""
    p = str(path)
    if p.lower().endswith(".npz"):
        z = np.load(p, allow_pickle=False)
        img = z["img"].astype(np.float32)
        spacing = tuple(float(v) for v in z["spacing"]) if "spacing" in z else (0.8, 0.8, 0.8)
        return img, spacing
    nii = nib.load(p)
    img = np.asanyarray(nii.dataobj).astype(np.float32)
    spacing = tuple(float(z) for z in nii.header.get_zooms()[:3])
    return img, spacing


def load_volume(path: str):
    """返回 (roi_img float32 128³, meta dict)。meta 含 affine/spacing/shape/roi。"""
    p = str(path)
    if p.lower().endswith(".npz"):
        z = np.load(p, allow_pickle=False)
        img = z["img"].astype(np.float32)
        # 注意：原工程 build_cache.py 保存缓存时已做过 normalize，不可再次归一化
        spacing = tuple(float(v) for v in z["spacing"]) if "spacing" in z else (0.8, 0.8, 0.8)
        meta = {"source": "npz", "normalized": True, "spacing": spacing, "affine": None,
                "full_shape": img.shape, "roi_offset": (0, 0, 0)}
        return img, meta

    nii = nib.load(p)
    full = np.asanyarray(nii.dataobj).astype(np.float32)
    spacing = tuple(float(z) for z in nii.header.get_zooms()[:3])
    affine = nii.affine
    roi = config.ROI
    # 若图像尺寸小于训练 ROI，则居中补齐
    pads, starts = [], []
    for dim, sl in zip(full.shape, roi):
        if dim >= sl.stop:
            starts.append(sl.start)
            pads.append((0, 0))
        else:
            starts.append(0)
            need = sl.stop - dim
            pads.append((need // 2, need - need // 2))
    padded = np.pad(full, pads, mode="constant", constant_values=0)
    img = padded[roi[0].start:roi[0].stop, roi[1].start:roi[1].stop, roi[2].start:roi[2].stop]
    img = _normalize_volume(img)   # 原始 NIfTI 需按训练口径归一化
    meta = {"source": "nifti", "normalized": True, "spacing": spacing, "affine": affine,
            "full_shape": full.shape, "roi_offset": tuple(starts),
            "pads": pads, "nii_header": nii.header.copy()}
    return img, meta


class Segmenter3D:
    def __init__(self, model_key: str = "3d_rabunet", device: str | None = None,
                 patch: int | None = None, stride: int | None = None, tta: bool = False):
        self.model_key = model_key
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.patch = int(patch or config.PATCH_3D)
        self.stride = int(stride or config.STRIDE_3D)
        self.tta = bool(tta)
        self.model = None
        self.model_name = ""
        self._load()

    def _load(self):
        path = config.WEIGHTS.get(self.model_key)
        if path is None or not Path(path).exists():
            raise FileNotFoundError(f"找不到 3D 权重: {self.model_key} -> {path}")
        ckpt = torch.load(str(path), map_location="cpu", weights_only=True)
        sd = ckpt.get("model", ckpt) if isinstance(ckpt, dict) else ckpt
        arch = ckpt.get("arch", "rabunet3d") if isinstance(ckpt, dict) else "rabunet3d"

        if self.model_key == "3d_rabunet":
            model = build_model("rabunet3d", nclass=3, ch=(16, 32, 64, 128),
                                bottleneck=256, use_rab=False, use_dm=False, use_gate=False)
            self.model_name = "3D RAB-UNet (本文方法)"
        else:
            model = build_model("unet3d", nclass=3, ch=(16, 32, 64, 128),
                                bottleneck=256, use_rab=False, use_dm=False, use_gate=False)
            self.model_name = "3D U-Net (基础方案)"
        model.load_state_dict(sd, strict=True)
        model.to(self.device).eval()
        self.model = model

    @torch.no_grad()
    def predict(self, roi_img: np.ndarray, postprocess: bool = True,
                already_normalized: bool = True) -> np.ndarray:
        img = roi_img.astype(np.float32)
        if not already_normalized:
            img = _normalize_volume(img)
        prob = sliding_window_prob(
            self.model, img,
            patch=(self.patch,) * 3, stride=(self.stride,) * 3,
            nclass=3, device=self.device, tta=self.tta,
        )
        lab = prob_to_label(prob)
        if postprocess:
            lab = postprocess_label(lab, nclass=3, fill_holes=True)
        return lab.astype(np.uint8)     # 0 背景 / 1 左海马 / 2 右海马


def save_prediction_nifti(label_roi: np.ndarray, meta: dict, out_path: str):
    """把 ROI 预测放回原影像网格并还原标签值 17/53，保存 NIfTI。"""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    roi = config.ROI
    if meta["source"] == "npz":
        full = np.zeros(meta["full_shape"], dtype=np.uint8)
        full[label_roi > 0] = np.where(label_roi[label_roi > 0] == config.LEFT,
                                       config.LEFT_RAW, config.RIGHT_RAW)
        affine = None
        header = None
    else:
        shape = meta["full_shape"]
        padded_shape = tuple(s + p[0] + p[1] for s, p in zip(shape, meta["pads"]))
        block = np.zeros(padded_shape, dtype=np.uint8)
        sub = np.zeros_like(label_roi, dtype=np.uint8)
        sub[label_roi == config.LEFT] = config.LEFT_RAW
        sub[label_roi == config.RIGHT] = config.RIGHT_RAW
        block[roi] = sub
        sl = tuple(slice(p[0], p[0] + s) for s, p in zip(shape, meta["pads"]))
        full = block[sl]
        affine = meta["affine"]
        header = meta.get("nii_header")
    img = nib.Nifti1Image(full, affine, header) if affine is not None else nib.Nifti1Image(full, np.eye(4))
    img.set_data_dtype(np.uint8)
    nib.save(img, str(out_path))
    return str(out_path)
