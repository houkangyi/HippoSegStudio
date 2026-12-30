# ====================== 方位感知的三视图切片（RAS 统一坐标） ======================
"""基于 NIfTI affine / 方向信息把体数据统一到 RAS 规范空间，再按解剖平面切片。

约定（与 3D 查看器、网格坐标一致）：
  - 规范体数组形状 (R, A, S)：axis0 指向右侧(+R)，axis1 指向前侧(+A)，axis2 指向头侧(+S)
  - 体素间距取自 affine 列范数（0.8mm 各向同性时为 0.8）
  - 图像显示采用放射学惯例（Radiological）：患者右侧在画面左侧
      axial   : 画面上=前(A) 下=后(P)，左=右(R) 右=左(L)
      coronal : 画面上=上(S) 下=下(I)，左=右(R) 右=左(L)
      sagittal: 画面上=上(S) 下=下(I)，左=前(A) 右=后(P)
  - 左海马统一为 1（红），右海马统一为 2（蓝）
"""
from __future__ import annotations

import io
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image

PLANES = ("axial", "coronal", "sagittal")
PLANE_CN = {"axial": "轴状位", "coronal": "冠状位", "sagittal": "矢状位"}
# 解剖方向标识（与平面显示方向对应）
PLANE_LABELS = {
    "axial": {"top": "A", "bottom": "P", "left": "R", "right": "L"},
    "coronal": {"top": "S", "bottom": "I", "left": "R", "right": "L"},
    "sagittal": {"top": "S", "bottom": "I", "left": "A", "right": "P"},
}
LEFT_RGB = (0xE5, 0x3B, 0x3C)      # 左海马 红
RIGHT_RGB = (0x2F, 0x8F, 0xF2)     # 右海马 蓝


# ---------------- 标签归一 ----------------
def norm_labels(label: np.ndarray, left_value: int = 17, right_value: int = 53) -> np.ndarray:
    """把 FreeSurfer 17/53 或 1/2 统一成 1=左、2=右。"""
    lab = np.asarray(label)
    out = np.zeros(lab.shape, dtype=np.uint8)
    if lab.size == 0:
        return out
    if (lab == left_value).any() or (lab == right_value).any():
        out[lab == left_value] = 1
        out[lab == right_value] = 2
    else:
        out[lab == 1] = 1
        out[lab == 2] = 2
    return out


# ---------------- 读取与规范化 ----------------
def _spacing_from_affine(aff: np.ndarray) -> tuple[float, float, float]:
    z = np.linalg.norm(np.asarray(aff, dtype=float)[:3, :3], axis=0)
    return tuple(float(v) for v in z[:3])


def load_ras_volume(path: str) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float]]:
    """读取 NIfTI/NPZ 并重定向到 RAS 规范空间，返回 (float32 数据, affine, spacing)。"""
    p = str(path)
    if p.lower().endswith(".npz"):
        z = np.load(p, allow_pickle=False)
        img = z["img"].astype(np.float32)
        spacing = tuple(float(v) for v in z["spacing"]) if "spacing" in z else (0.8, 0.8, 0.8)
        aff = np.diag([spacing[0], spacing[1], spacing[2], 1.0])
        return img, aff, spacing
    nii = nib.load(p)
    can = nib.as_closest_canonical(nii)
    data = np.asanyarray(can.dataobj).astype(np.float32)
    aff = np.asarray(can.affine, dtype=float)
    return data, aff, _spacing_from_affine(aff)


def load_ras_label(path: str, target_shape=None, target_affine=None) -> np.ndarray:
    """读取分割标签并规范化到 RAS；若网格与参考体不一致则最近邻重采样。"""
    p = str(path)
    if not p or not Path(p).exists():
        return np.zeros(target_shape or (1, 1, 1), dtype=np.uint8)
    if p.lower().endswith((".nii", ".nii.gz")):
        nii = nib.load(p)
        can = nib.as_closest_canonical(nii)
        arr = np.asanyarray(can.dataobj)
        if target_shape is not None and tuple(arr.shape[:3]) != tuple(target_shape):
            try:
                from nibabel.processing import resample_from_to
                ref = nib.Nifti1Image(np.zeros(target_shape, dtype=np.uint8), target_affine)
                res = resample_from_to(nii, ref, order=0)
                arr = np.asanyarray(res.dataobj)
            except Exception:
                arr = np.zeros(target_shape, dtype=np.uint8)
        return norm_labels(arr)
    if p.lower().endswith(".npy"):
        arr = np.load(p)
        return norm_labels(arr)
    return np.zeros(target_shape or (1, 1, 1), dtype=np.uint8)


# ---------------- 平面切片（放射学显示方向） ----------------
def plane_shape(shape_ras: tuple[int, int, int], plane: str) -> tuple[int, int]:
    """返回该平面图像尺寸 (高, 宽)。"""
    r, a, s = int(shape_ras[0]), int(shape_ras[1]), int(shape_ras[2])
    if plane == "axial":
        return (a, r)       # rows A, cols R
    if plane == "coronal":
        return (s, r)       # rows S, cols R
    return (s, a)           # sagittal: rows S, cols A


def plane_len(shape_ras: tuple[int, int, int], plane: str) -> int:
    return {"axial": int(shape_ras[2]), "coronal": int(shape_ras[1]), "sagittal": int(shape_ras[0])}[plane]


def plane_slice(vol: np.ndarray, plane: str, index: int) -> np.ndarray:
    """从 RAS 规范体切出指定解剖平面，并按放射学方向排布为 2D 图像。"""
    if plane == "axial":
        n = vol.shape[2]
        idx = int(max(0, min(n - 1, int(index))))
        img = vol[:, :, idx].T          # (A, R)
        return img[::-1, ::-1]          # 上=前，左=右
    if plane == "coronal":
        n = vol.shape[1]
        idx = int(max(0, min(n - 1, int(index))))
        img = vol[:, idx, :].T          # (S, R)
        return img[::-1, ::-1]          # 上=上，左=右
    if plane == "sagittal":
        n = vol.shape[0]
        idx = int(max(0, min(n - 1, int(index))))
        img = vol[idx, :, :].T          # (S, A)
        return img[::-1, ::-1]          # 上=上，左=前
    raise ValueError(f"未知平面: {plane}")


# ---------------- 显示窗口与 PNG ----------------
def window_range(vol: np.ndarray) -> tuple[float, float]:
    """全局显示窗（所有切片一致，避免拖动时明暗跳动）。"""
    pos = np.asarray(vol)[np.asarray(vol) > 0]
    if pos.size == 0:
        return (0.0, 1.0)
    lo, hi = np.percentile(pos, (2.0, 99.5))
    if hi <= lo:
        hi = lo + 1.0
    return (float(lo), float(hi))


def to_gray(img2d: np.ndarray, window: tuple[float, float]) -> np.ndarray:
    lo, hi = window
    return (np.clip((np.asarray(img2d, dtype=np.float32) - lo) / max(1e-6, hi - lo), 0, 1) * 255).astype(np.uint8)


def gray_image(img2d: np.ndarray, window: tuple[float, float]) -> Image.Image:
    return Image.fromarray(to_gray(img2d, window), mode="L")


def mask_rgba(label2d: np.ndarray) -> Image.Image:
    """透明底掩膜 RGBA：左海马红、右海马蓝（前端用 opacity 控制透明度）。"""
    lab = norm_labels(label2d)
    h, w = lab.shape[:2]
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    m1 = lab == 1
    m2 = lab == 2
    arr[m1] = (*LEFT_RGB, 235)
    arr[m2] = (*RIGHT_RGB, 235)
    return Image.fromarray(arr, mode="RGBA")


def overlay_image(img2d: np.ndarray, label2d: np.ndarray, window: tuple[float, float],
                  alpha: float = 0.55) -> Image.Image:
    """灰底 MRI + 彩色海马叠加（PNG RGB）。"""
    g = to_gray(img2d, window).astype(np.float32) / 255.0
    rgb = np.stack([g, g, g], axis=-1)
    lab = norm_labels(label2d)
    if lab.shape[:2] == rgb.shape[:2]:
        for cid, col in ((1, LEFT_RGB), (2, RIGHT_RGB)):
            m = lab == cid
            if m.any():
                c = np.array(col, dtype=np.float32) / 255.0
                rgb[m] = (1 - alpha) * rgb[m] + alpha * c
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), mode="RGB")


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def label_focus(label_ras: np.ndarray, shape_ras: tuple[int, int, int]) -> list[int]:
    """各解剖平面上海马体信息最集中的切片序号 [r, a, s]；无标签时取体中心。"""
    lab = norm_labels(label_ras)
    if lab.size and (lab > 0).any():
        r_ax = lab.sum(axis=(1, 2))
        a_ax = lab.sum(axis=(0, 2))
        s_ax = lab.sum(axis=(0, 1))
        if r_ax.max() > 0 and a_ax.max() > 0 and s_ax.max() > 0:
            return [int(np.argmax(r_ax)), int(np.argmax(a_ax)), int(np.argmax(s_ax))]
    return [int(s // 2) for s in shape_ras]


def side_focus(label_ras: np.ndarray, shape_ras: tuple[int, int, int]) -> dict:
    """左右海马各自在各解剖平面上信息最集中的切片序号 [r, a, s]。"""
    lab = norm_labels(label_ras)
    out = {"left": None, "right": None}
    for side, val in (("left", 1), ("right", 2)):
        m = lab == val
        if not m.any():
            continue
        r_ax = m.sum(axis=(1, 2)); a_ax = m.sum(axis=(0, 2)); s_ax = m.sum(axis=(0, 1))
        out[side] = [int(np.argmax(r_ax)), int(np.argmax(a_ax)), int(np.argmax(s_ax))]
    return out


def index_from_world(plane: str, r: int, a: int, s: int) -> int:
    return {"sagittal": int(r), "coronal": int(a), "axial": int(s)}[plane]
