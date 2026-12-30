# ====================== 结果可视化 ======================
"""生成 2D 叠加图、3D 三视图与伪彩立体渲染图（PNG，供前端直接展示）。"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

from . import sliceview as sv


def overlay_2d(image: Image.Image, mask: np.ndarray, prob: np.ndarray | None = None,
               alpha: float = 0.55, out_path: str | None = None) -> Image.Image:
    """原图（灰）+ 海马掩膜（红半透明叠加）；同时给出轮廓更清晰。"""
    base = np.array(image.convert("L")).astype(np.float32) / 255.0
    base = np.stack([base] * 3, axis=-1)
    m = mask.astype(bool)
    color = np.array([0.94, 0.16, 0.20])
    ov = base.copy()
    ov[m] = (1 - alpha) * base[m] + alpha * color
    # 概率热力（可选）
    rgba = (ov * 255).clip(0, 255).astype(np.uint8)
    img = Image.fromarray(rgba)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path)
    return img


def mask_preview_2d(mask: np.ndarray, out_path: str | None = None) -> Image.Image:
    img = Image.fromarray((mask.astype(np.uint8) * 255))
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path)
    return img


def _gray(x):
    lo, hi = np.percentile(x, (1, 99))
    return np.clip((x - lo) / max(1e-6, hi - lo), 0, 1)


def norm_labels(label: np.ndarray) -> np.ndarray:
    """把 17/53（FreeSurfer）或 1/2 标签统一成 1=左、2=右。"""
    return sv.norm_labels(label)


def triplanar_3d(volume: np.ndarray, label: np.ndarray, out_path: str,
                 left_color="#ff4d4f", right_color="#40a9ff",
                 focus: list | None = None):
    """轴状/冠状/矢状三视图（RAS 统一方向 + 放射学惯例 + R/L、A/P、S/I 标识）。

    要求 volume 与 label 为同一 RAS 规范网格（sliceview.load_ras_* 输出）。
    """
    vol = np.asarray(volume, dtype=np.float32)
    lab = sv.norm_labels(label)
    if lab.shape[:3] != vol.shape[:3]:
        lab = np.zeros(vol.shape[:3], dtype=np.uint8)
    shape = (vol.shape[0], vol.shape[1], vol.shape[2])
    if focus is None:
        focus = sv.label_focus(lab, shape)
    focus = [int(focus[0]), int(focus[1]), int(focus[2])]
    window = sv.window_range(vol)
    palettes = {"axial": focus[2], "coronal": focus[1], "sagittal": focus[0]}
    titles = {"axial": "Axial 轴状位", "coronal": "Coronal 冠状位", "sagittal": "Sagittal 矢状位"}
    axis_letter = {"axial": "S", "coronal": "A", "sagittal": "R"}
    rc = {
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"],
        "axes.unicode_minus": False,
    }
    with plt.rc_context(rc):
        fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.7), facecolor="white")
        for ax, plane in zip(axes, ("axial", "coronal", "sagittal")):
            idx = palettes[plane]
            rgb = np.asarray(sv.overlay_image(sv.plane_slice(vol, plane, idx),
                                              sv.plane_slice(lab, plane, idx), window, alpha=0.55))
            ax.imshow(rgb, interpolation="nearest")
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_color("#c9d2dc")
                sp.set_linewidth(0.8)
            ax.set_title(f"{titles[plane]}  ({axis_letter[plane]}={idx})",
                         fontsize=11.5, color="#1f2a37", pad=8)
            lb = sv.PLANE_LABELS[plane]
            kw = dict(transform=ax.transAxes, fontsize=10, color="#0f6373", fontweight="bold",
                      ha="center", va="center", zorder=5,
                      bbox=dict(facecolor="white", alpha=0.82, boxstyle="round,pad=0.18", edgecolor="none"))
            ax.text(0.5, 0.972, lb["top"], **kw)
            ax.text(0.5, 0.028, lb["bottom"], **kw)
            ax.text(0.032, 0.5, lb["left"], **kw)
            ax.text(0.968, 0.5, lb["right"], **kw)
        fig.suptitle("海马体分割三视图  |  红=左海马  蓝=右海马  |  放射学视角（画面左侧=患者右侧）",
                     fontsize=12.5, y=0.975, color="#1f2a37")
        fig.tight_layout(rect=[0.01, 0.01, 0.99, 0.93])
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=150, facecolor="white")
        plt.close(fig)
    return out_path


def volume_render_3d(label: np.ndarray, out_path: str, angle: int = 35,
                     max_voxels: int = 64):
    """用降采样体素做伪 3D 立体渲染（无需 GPU / 外部查看器）。"""
    label = norm_labels(label)
    step = max(1, int(np.ceil(max(label.shape) / max_voxels)))
    small = label[::step, ::step, ::step]
    filled = np.zeros(small.shape, dtype=bool)
    colors = np.zeros(small.shape + (4,), dtype=float)
    colors[small == 1] = [0.94, 0.20, 0.24, 0.95]
    colors[small == 2] = [0.18, 0.60, 0.95, 0.95]
    filled[small > 0] = True

    fig = plt.figure(figsize=(6.5, 6.5))
    ax = fig.add_subplot(111, projection="3d")
    ax.voxels(filled, facecolors=colors, edgecolor="none", shade=True)
    ax.view_init(elev=22, azim=angle)
    ax.set_axis_off()
    ax.set_title("海马体三维形态", fontsize=13, pad=10)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return out_path


def volume_render_sequence(label: np.ndarray, out_dir: str, n: int = 8,
                           max_voxels: int = 56):
    """多视角渲染，用于生成旋转 GIF。"""
    out = []
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for i in range(n):
        p = str(Path(out_dir) / f"view_{i:02d}.png")
        volume_render_3d(label, p, angle=int(i * 360 / n), max_voxels=max_voxels)
        out.append(p)
    return out


def make_rotation_gif(frames: list, out_path: str, duration: int = 380):
    imgs = [Image.open(p).convert("RGB") for p in frames]
    imgs[0].save(out_path, save_all=True, append_images=imgs[1:],
                 duration=duration, loop=0, optimize=True)
    return out_path


def slice_overlay_png(volume: np.ndarray, label: np.ndarray, axis: int, index: int) -> Image.Image:
    """兼容旧接口：axis 0/1/2 = 矢状/冠状/轴状（RAS 空间），返回彩色叠加图。"""
    plane = {0: "sagittal", 1: "coronal", 2: "axial"}.get(int(axis) % 3, "axial")
    vol = np.asarray(volume, dtype=np.float32)
    lab = np.asarray(label)
    if lab.shape[:3] != vol.shape[:3]:
        lab = np.zeros(vol.shape[:3], dtype=np.uint8)
    window = sv.window_range(vol)
    img2 = sv.plane_slice(vol, plane, index)
    lab2 = sv.plane_slice(sv.norm_labels(lab), plane, index)
    return sv.overlay_image(img2, lab2, window, alpha=0.55)


def interactive_brain_frames(volume: np.ndarray, label: np.ndarray, out_dir: str,
                             n_frames: int = 24, max_voxels: int = 48) -> list:
    """生成可旋转的脑外壳 + 海马体三维帧（离线、无需 WebGL）。

    脑外壳用阈值+腐蚀得到边界，投影后填充成实心灰色轮廓并按深度做明暗；
    海马用红/蓝色素叠加，按方位角逐帧渲染。
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    step = max(1, int(np.ceil(max(volume.shape) / max_voxels)))
    zoom = 1.0 / step
    vol = ndi.zoom(volume, zoom, order=1, prefilter=False)
    # 标签用块最大值降采样，避免小海马结构被最近邻采样抹掉
    pad = tuple((-s) % step for s in label.shape)
    lp = np.pad(label, [(0, p) for p in pad], mode="constant")
    shp = tuple(s // step for s in lp.shape)
    lab = lp.reshape(shp[0], step, shp[1], step, shp[2], step).max(axis=(1, 3, 5)).astype(np.uint8)
    pos = vol[vol > 0]
    # 训练数据约 80% 体素非零（含低强度背景），取较高分位才能勾出真实脑轮廓
    thr = float(np.percentile(pos, 55)) if pos.size else 0.0
    brain = vol > thr
    shell = brain & ~ndi.binary_erosion(brain, iterations=1)
    shell_coords = np.argwhere(shell)
    lab_coords = np.argwhere(lab > 0)
    lab_vals = lab[lab > 0]
    if lab_coords.size == 0:
        return []

    canvas = 260
    center = (np.array(vol.shape, dtype=np.float32) - 1) / 2.0
    scale = canvas * 0.74 / max(vol.shape)
    elev = np.deg2rad(18.0)
    ce, se = np.cos(elev), np.sin(elev)
    paths = []

    def project(coords, angle):
        ca, sa = np.cos(angle), np.sin(angle)
        x = coords[:, 0] - center[0]
        y = coords[:, 1] - center[1]
        z = coords[:, 2] - center[2]
        xr = x * ca - y * sa
        yr = x * sa + y * ca
        px, py = xr, -z * ce + yr * se
        dep = yr * ce + z * se
        ix = np.rint(px * scale + canvas / 2).astype(np.int32)
        iy = np.rint(-py * scale + canvas / 2).astype(np.int32)
        ok = (ix >= 0) & (ix < canvas) & (iy >= 0) & (iy < canvas)
        return ix[ok], iy[ok], dep[ok]

    for i in range(int(n_frames)):
        angle = np.deg2rad(i * 360.0 / n_frames)
        img = np.full((canvas, canvas, 3), 255, dtype=np.uint8)

        if shell_coords.size:
            sx, sy, sd = project(shell_coords, angle)
            if sd.size:
                pmask = np.zeros((canvas, canvas), dtype=bool)
                pmask[sy, sx] = True
                pmask = ndi.binary_dilation(pmask, iterations=2)
                pmask = ndi.binary_fill_holes(pmask)
                pmask = ndi.binary_erosion(pmask, iterations=1)
                dbuf = np.full((canvas, canvas), -1e9, dtype=np.float32)
                np.maximum.at(dbuf, (sy, sx), sd)
                dmin, dmax = float(sd.min()), float(sd.max())
                shade = np.clip((dbuf - dmin) / max(1e-6, dmax - dmin), 0, 1)
                gray = (182 + 62 * shade).astype(np.uint8)
                solid = np.stack([gray, gray, gray], axis=-1)
                img[pmask] = solid[pmask]

        lx, ly, ld = project(lab_coords, angle)
        if ld.size:
            pix_x = np.concatenate([lx + dx for dx in (0, 1, 2) for _ in (0, 1, 2)])
            pix_y = np.concatenate([ly + dy for dy in (0, 1, 2) for _ in (0, 1, 2)])
            dep = np.tile(ld, 9)
            vals = np.tile(lab_vals, 9)
            ok = (pix_x >= 0) & (pix_x < canvas) & (pix_y >= 0) & (pix_y < canvas)
            pix_x, pix_y, dep, vals = pix_x[ok], pix_y[ok], dep[ok], vals[ok]
            lin = pix_y * canvas + pix_x
            order = np.argsort(dep)
            lin_sorted = lin[order]
            rev = lin_sorted[::-1]
            _, first = np.unique(rev, return_index=True)
            chosen = order[len(order) - 1 - first]
            pixels = lin_sorted[first]
            colors = np.full((chosen.size, 3), (41, 148, 242), dtype=np.uint8)
            colors[vals[chosen] == 1] = (239, 46, 61)
            img[pix_y.flat[first], pix_x.flat[first]] = colors

        p = out / f"view_{i:02d}.png"
        Image.fromarray(img).save(str(p))
        paths.append(str(p))
    return paths
