# ====================== 三维曲面网格导出（真实T1脑组织表面 + 海马体）======================
"""基于受试者原始三维 T1 影像重建脑组织表面与双侧海马体三维网格（WebGL 交互）。

流程（v4）：
  1) 脑提取：deepbet（T1 全脑提取，CPU 约 5 s）得到全脑包络；失败时退回几何近似并显式标记。
  2) 脑组织表面：在全脑包络内对 T1 做偏置估计无关的自适应灰度阈值（包络内 38% 分位）
     + 形态学清理，得到近似软脑膜/脑实质掩膜；高斯平滑后 Marching Cubes 提取等值面。
     该表面保留 T1 可分辨的脑沟、脑回起伏；不是 FreeSurfer 等皮层重建算法结果，
     在元数据中标记 approx_surface=True 并在界面注明“近似脑组织表面重建”。
  3) 左右海马：由分割标签（1/17=左，2/53=右）独立生成网格，与脑表面共用同一物理坐标空间。
  4) 头皮外壳：可选参考层（默认隐藏），由 T1 皮肤界面阈值近似生成。
  5) 坐标：以体数据中心为原点的物理毫米坐标，右手系映射到 three.js：
        X = -(R - c_R)  （正方向=患者左侧）
        Y =  (S - c_S)  （正方向=头侧）
        Z =  (A - c_A)  （正方向=前侧）
     所有部件使用相同映射与全局归一化比例，保证解剖位置对应。
  6) 压缩：顶点量化 int16，面索引 int32 文本；JSON 体积约 2–3 MB/例。

缓存：网格 JSON 中写入输入签名 sig（由服务层计算，包含影像/标签 mtime、版本），
      服务层命中缓存后直接返回，不重复执行脑提取与 Marching Cubes。
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy import ndimage as ndi
from skimage import measure

from .. import config

MESH_VERSION = 4
MESH_ALGO = "t1-deepbet-iso-v4"


# ---------------- 标签与连通域 ----------------
def _norm_labels(label: np.ndarray, left_value: int = 17, right_value: int = 53) -> np.ndarray:
    """把 FreeSurfer 17/53 或已归一的 1/2 统一为 1=左、2=右。"""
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


def _largest_cc(mask: np.ndarray) -> np.ndarray:
    lab, n = ndi.label(mask)
    if n <= 1:
        return mask.astype(bool)
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    return lab == int(np.argmax(sizes))


# ---------------- 脑提取 ----------------
def _deepbet_mask(volume: np.ndarray) -> np.ndarray:
    """deepbet（T1 全脑提取）返回全脑包络掩膜；未安装/模型缺失时抛异常。"""
    from deepbet.bet import BrainExtraction

    mp = config.WEIGHTS_DIR / "deepbet_model.pt"
    bp = config.WEIGHTS_DIR / "deepbet_bbox.pt"
    if not mp.exists() or not bp.exists():
        raise FileNotFoundError("deepbet 模型权重缺失")
    be = BrainExtraction(no_gpu=True, model_path=str(mp), bbox_model_path=str(bp))
    x = np.ascontiguousarray(volume, dtype=np.float32)
    prob = be.run_model(x.copy())
    mask = np.asarray(prob > 0.5, dtype=bool)
    mask = _largest_cc(mask)
    mask = ndi.binary_fill_holes(mask)
    return mask


def _head_mask(volume: np.ndarray, ds: int = 2) -> np.ndarray:
    """头部外表面（皮肤/软组织）掩膜，仅作可选参考层。"""
    v = volume[::ds, ::ds, ::ds].astype(np.float32)
    pos = v[v > 0]
    if pos.size == 0:
        return np.zeros(v.shape, dtype=bool)
    p99 = float(np.percentile(pos, 99))
    thr = max(1e-6, 0.055 * p99)
    sm = ndi.gaussian_filter(v, sigma=0.8)
    m = sm > thr
    m = ndi.binary_opening(m, iterations=1)
    m = ndi.binary_closing(m, iterations=1)
    m = ndi.binary_fill_holes(m)
    m = _largest_cc(m)
    return m


def _approx_envelope(volume: np.ndarray, label: np.ndarray) -> np.ndarray:
    """降级方案：头部掩膜向内距离变换得到近似全脑包络（标注为近似）。"""
    head = _head_mask(volume, ds=1)
    if not head.any():
        return np.ones(volume.shape, dtype=bool)
    dist = ndi.distance_transform_edt(head)
    core = dist > 12.0  # 1 体素=0.8mm 时约 9.6mm 向内
    lab = _norm_labels(label)
    if (lab > 0).any():
        cen = np.round(np.argwhere(lab > 0).mean(0)).astype(int)
        if not core[tuple(cen)]:
            for d in np.arange(12.0, 3.0, -2.0):
                if dist[tuple(cen)] >= d:
                    core = dist > d
                    break
    core[:, :, :int(core.shape[2] * 0.12)] = False
    core = _largest_cc(core)
    core = ndi.binary_fill_holes(core)
    return core


def extract_brain_envelope(volume: np.ndarray, label: np.ndarray | None = None) -> tuple[np.ndarray, str, bool]:
    """返回 (全脑包络 bool 掩膜, 方法名, 是否近似)。"""
    try:
        mask = _deepbet_mask(volume)
        if mask.sum() > 5000:
            return mask, "deepbet T1 全脑提取", False
    except Exception:
        pass
    lab = _norm_labels(label) if label is not None else np.zeros((1,), np.uint8)
    return _approx_envelope(volume, lab), "几何近似（头部掩膜距离变换）", True


# ---------------- 网格提取与简化 ----------------
def _taubin_smooth(verts: np.ndarray, faces: np.ndarray, iterations: int = 2,
                   lam: float = 0.5, mu: float = -0.53) -> np.ndarray:
    """Taubin λ/μ 非收缩平滑：去除 Marching Cubes 台阶伪影，保持体积与沟回起伏。"""
    if len(verts) == 0 or len(faces) == 0 or iterations <= 0:
        return verts
    n = len(verts)
    e = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    e = np.vstack([e, e[:, ::-1]])
    A = sp.coo_matrix((np.ones(len(e), dtype=np.float32), (e[:, 0], e[:, 1])),
                      shape=(n, n)).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(axis=1)).ravel()
    deg[deg == 0] = 1.0
    P = A.multiply(1.0 / deg[:, None]).tocsr()
    v = verts.astype(np.float64)
    for _ in range(int(iterations)):
        v = v + lam * (P.dot(v) - v)
        v = v + mu * (P.dot(v) - v)
    return v.astype(np.float32)


def _decimate(verts: np.ndarray, faces: np.ndarray, target_faces: int) -> tuple[np.ndarray, np.ndarray]:
    nf = len(faces)
    if target_faces <= 0 or nf <= target_faces:
        return verts.astype(np.float32), faces.astype(np.int32)
    try:
        import fast_simplification
        reduction = max(0.05, min(0.95, 1.0 - float(target_faces) / nf))
        v2, f2 = fast_simplification.simplify(verts.astype(np.float64), faces.astype(np.int32),
                                              target_reduction=float(reduction))
        return np.asarray(v2, dtype=np.float32), np.asarray(f2, dtype=np.int32)
    except Exception:
        return verts.astype(np.float32), faces.astype(np.int32)


def _surface_from_mask(mask: np.ndarray, spacing: tuple, field_sigma: float,
                       target_faces: int, smooth_iters: int) -> tuple[np.ndarray, np.ndarray] | None:
    """二值/概率掩膜 -> 高斯平滑场 -> Marching Cubes -> 抽稀 -> Taubin 平滑。"""
    if not np.asarray(mask).any():
        return None
    field = ndi.gaussian_filter(mask.astype(np.float32), sigma=float(field_sigma))
    verts, faces, _, _ = measure.marching_cubes(field, level=0.5, step_size=1)
    sx, sy, sz = [float(s) for s in spacing[:3]]
    verts_mm = np.asarray(verts, dtype=np.float32) * np.array([sx, sy, sz], dtype=np.float32)
    faces = np.asarray(faces, dtype=np.int32)
    verts_mm, faces = _decimate(verts_mm, faces, target_faces)
    if smooth_iters:
        verts_mm = _taubin_smooth(verts_mm, faces, iterations=int(smooth_iters))
    return verts_mm, faces


# ---------------- 组织掩膜（近似软脑膜表面） ----------------
def tissue_mask_from_t1(volume: np.ndarray, envelope: np.ndarray,
                        pct: float = 38.0) -> tuple[np.ndarray, float]:
    """全脑包络内自适应阈值 + 形态学清理，得到近似脑实质/软脑膜掩膜。

    以包络内平滑 T1 的 38% 分位作为 CSF/灰质界面的近似阈值；该阈值保留脑沟
    内的低信号 CSF 间隙（形成沟回起伏），同时去除颅骨、头皮与颈部组织。
    """
    v = np.asarray(volume, dtype=np.float32)
    env = np.asarray(envelope, dtype=bool)
    if not env.any():
        return np.zeros(v.shape, dtype=bool), 0.0
    # 平滑尺度约 1.1mm（0.8mm 数据时约 1.4 体素）
    sm = ndi.gaussian_filter(v, sigma=1.4)
    vals = sm[env]
    thr = float(np.percentile(vals, pct))
    par = (sm > thr) & env
    par = ndi.binary_opening(par, iterations=1)
    par = ndi.binary_closing(par, iterations=2)
    if par.any():
        lab, n = ndi.label(par)
        sizes = np.bincount(lab.ravel())
        sizes[0] = 0
        par = lab == int(np.argmax(sizes))
    par = ndi.binary_fill_holes(par)
    return par, thr


# ---------------- 坐标映射与打包 ----------------
def _to_three_mm(verts_mm: np.ndarray, spacing: tuple, shape: tuple) -> np.ndarray:
    """(R,A,S) 毫米坐标 -> three.js 坐标（右手系）：X=左+, Y=头+, Z=前+。"""
    sx, sy, sz = [float(s) for s in spacing[:3]]
    r, a, s = int(shape[0]), int(shape[1]), int(shape[2])
    cr = (r - 1) * 0.5 * sx
    ca = (a - 1) * 0.5 * sy
    cs = (s - 1) * 0.5 * sz
    v = np.asarray(verts_mm, dtype=np.float32)
    x = -(v[:, 0] - cr)
    y = (v[:, 2] - cs)
    z = (v[:, 1] - ca)
    return np.stack([x, y, z], axis=-1)


def _pack(verts_three: np.ndarray, faces: np.ndarray, scale: float, q: int = 32767) -> dict | None:
    if verts_three is None or len(verts_three) == 0 or faces is None or len(faces) == 0:
        return None
    arr = np.clip(np.rint(verts_three * float(scale) * q), -q, q).astype(np.int16)
    # skimage marching_cubes 在该坐标映射下为内法线，反转绕序使 three.js 正面朝外
    f = np.asarray(faces, dtype=np.int32).reshape(-1, 3)[:, ::-1]
    return {
        "v": arr.reshape(-1).tolist(),
        "f": f.reshape(-1).tolist(),
        "nv": int(len(verts_three)),
        "nf": int(len(f)),
    }


def _hipp_mesh(lab: np.ndarray, val: int, spacing: tuple, target_faces: int,
               crop_margin: int = 5, sigma: float = 0.8, smooth_iters: int = 2):
    m = lab == val
    if not m.any():
        return None
    idx = np.argwhere(m)
    lo = np.maximum(idx.min(0) - crop_margin, 0)
    hi = np.minimum(idx.max(0) + crop_margin + 1, np.array(m.shape))
    sub = m[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    surf = _surface_from_mask(sub, spacing, sigma, target_faces, smooth_iters)
    if surf is None:
        return None
    verts_mm, faces = surf
    off = lo.astype(np.float32) * np.array([float(s) for s in spacing[:3]], dtype=np.float32)
    verts_mm = verts_mm + off   # 映射回全脑物理坐标系（毫米）
    return verts_mm, faces


def export_brain_mesh(volume: np.ndarray, label: np.ndarray, out_path: str,
                      left_value: int = 17, right_value: int = 53,
                      spacing: tuple | None = None,
                      affine: np.ndarray | None = None,
                      brain_mask_path: str | None = None,
                      sig: str | None = None,
                      target_brain_faces: int = 100000,
                      target_hipp_faces: int = 10000,
                      include_head: bool = True) -> dict:
    """导出 v4 网格 JSON：真实 T1 近似脑组织表面（brain）+ 左右海马（hipp_left/right）+ 可选头皮。

    参数要求 volume/label 已处于同一 RAS 规范网格（与 sliceview.load_ras_* 一致）。
    """
    t_start = time.time()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    volume = np.asarray(volume, dtype=np.float32)
    shape3 = (int(volume.shape[0]), int(volume.shape[1]), int(volume.shape[2]))
    if spacing is None:
        spacing = (0.8, 0.8, 0.8)
    spacing = tuple(float(s) for s in spacing[:3])
    lab = _norm_labels(label, left_value, right_value)

    # ---- 1) 全脑包络（优先读取已有缓存 mask，便于追溯与加速） ----
    mask = None
    if brain_mask_path:
        mp = Path(brain_mask_path)
        if mp.exists():
            try:
                import nibabel as nib
                mask = np.asanyarray(nib.load(str(mp)).dataobj).astype(bool)
                if tuple(mask.shape[:3]) != shape3:
                    mask = None
            except Exception:
                mask = None
    method_name = "deepbet T1 全脑提取"
    approx = False
    if mask is None:
        mask, method_name, approx = extract_brain_envelope(volume, lab)
        if brain_mask_path:
            try:
                import nibabel as nib
                aff = affine if affine is not None else np.diag([spacing[0], spacing[1], spacing[2], 1.0])
                ni = nib.Nifti1Image(mask.astype(np.uint8), np.asarray(aff, dtype=float))
                nib.save(ni, str(brain_mask_path))
            except Exception:
                pass

    # ---- 2) 近似脑组织表面（T1 自适应阈值掩膜 + Marching Cubes） ----
    tissue, thr_used = tissue_mask_from_t1(volume, mask, pct=38.0)
    if not tissue.any():
        tissue = mask
        approx = True
    brain_surf = _surface_from_mask(tissue, spacing, field_sigma=0.75,
                                    target_faces=int(target_brain_faces), smooth_iters=2)

    # ---- 3) 左右海马 ----
    hipp_l = _hipp_mesh(lab, 1, spacing, target_hipp_faces)
    hipp_r = _hipp_mesh(lab, 2, spacing, target_hipp_faces)

    # ---- 4) 头皮参考层（2x 降采样） ----
    head_surf = None
    if include_head:
        try:
            ds = 2
            hm = _head_mask(volume, ds=ds)
            if hm.any():
                field = ndi.gaussian_filter(hm.astype(np.float32), sigma=0.9)
                v, f, _, _ = measure.marching_cubes(field, level=0.5, step_size=2)
                v = np.asarray(v, dtype=np.float32) * float(ds) * np.array(spacing, dtype=np.float32)
                f = np.asarray(f, dtype=np.int32)
                v, f = _decimate(v, f, 20000)
                v = _taubin_smooth(v, f, iterations=1)
                head_surf = (v, f)
        except Exception:
            head_surf = None

    # ---- 5) 统一坐标、全局归一化 ----
    parts_mm = {}
    if brain_surf is not None:
        parts_mm["brain"] = _to_three_mm(brain_surf[0], spacing, shape3)
    if hipp_l is not None:
        parts_mm["hipp_left"] = _to_three_mm(hipp_l[0], spacing, shape3)
    if hipp_r is not None:
        parts_mm["hipp_right"] = _to_three_mm(hipp_r[0], spacing, shape3)
    if head_surf is not None:
        parts_mm["head"] = _to_three_mm(head_surf[0], spacing, shape3)

    all_v = [p for p in parts_mm.values() if len(p)]
    max_abs = max((float(np.abs(p).max()) for p in all_v), default=1.0)
    max_abs = max(max_abs, 1e-3)
    scale = 1.0 / max_abs
    q = 32767
    parts = {}
    face_map = {"brain": brain_surf, "hipp_left": hipp_l, "hipp_right": hipp_r, "head": head_surf}
    for name, verts_three in parts_mm.items():
        f = face_map[name][1]
        p = _pack(verts_three, f, scale, q)
        if p:
            parts[name] = p

    sx, sy, sz = spacing
    cr, ca, cs = (shape3[0] - 1) * 0.5 * sx, (shape3[1] - 1) * 0.5 * sy, (shape3[2] - 1) * 0.5 * sz
    elapsed = round(time.time() - t_start, 2)
    data = {
        "v": MESH_VERSION,
        "algo": MESH_ALGO,
        "sig": sig,
        "parts": parts,
        "q": q,
        "space": {
            "unit": "normalized",
            "mm_per_unit": round(1.0 / scale, 4),
            "axes": {"X": "Left+", "Y": "Superior+", "Z": "Anterior+", "handed": "right"},
            "center_mm": [round(cr, 3), round(cs, 3), round(ca, 3)],
            "spacing_mm": [round(sx, 4), round(sy, 4), round(sz, 4)],
            "shape_ras": list(shape3),
        },
        "meta": {
            "brain_method": method_name,
            "brain_mask_voxels": int(mask.sum()),
            "tissue_mask_voxels": int(tissue.sum()),
            "tissue_threshold": round(float(thr_used), 2),
            "approx_surface": bool(approx),
            "surface_note": (
                "脑表面由受试者T1影像的全脑包络内自适应组织阈值掩膜经 Marching Cubes 重建，"
                "保留T1可分辨的脑沟/脑回起伏；属于近似脑组织表面（非FreeSurfer皮层重建），"
                "仅用于形态展示，形态量化指标仍由原始分割掩膜与体素间距计算。"
            ),
            "parts_faces": {k: int(v.get("nf", 0)) for k, v in parts.items()},
            "parts_vertices": {k: int(v.get("nv", 0)) for k, v in parts.items()},
            "gen_seconds": elapsed,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "cache_hint": "sig 匹配时直接复用本文件，不重复执行脑提取与网格生成",
        },
    }
    out_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return data
