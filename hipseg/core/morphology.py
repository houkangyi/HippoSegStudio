# ====================== 形态量化分析 ======================
"""二维/三维海马体形态指标计算。

三维：体积(mm³/mL)、体素数、表面积(mm²)、三轴长径(mm)、质心、左右体积不对称指数；
      若提供金标准掩膜，另计算 Dice / IoU / Sens / Prec / HD95 / ASSD。
二维：面积(mm² 或 px)、周长、长轴/短轴、圆形度、质心、包围盒；含金标准时给 Dice/IoU。
"""
import numpy as np
from scipy import ndimage as ndi

from .. import config


# ---------------- 2D ----------------
def analyze_2d(mask: np.ndarray, prob: np.ndarray | None = None,
               spacing_xy: tuple | None = None, gt: np.ndarray | None = None) -> dict:
    m = mask.astype(bool)
    n = int(m.sum())
    res = {"voxel_count": n, "dimension": "2D"}
    if n == 0:
        res.update(area_px=0, area_mm2=0, perimeter_px=0, major_axis_px=0,
                   minor_axis_px=0, circularity=0, centroid_px=[0, 0], bbox_px=[0, 0, 0, 0])
        return res

    ys, xs = np.nonzero(m)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    w, h = bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1

    # 周长： morphological gradient（边界像素数）
    er = ndi.binary_erosion(m, np.ones((3, 3)))
    perimeter = int((m & ~er).sum())

    # 长/短轴：最小外接矩形近似（PCA 协方差特征值）
    pts = np.stack([xs, ys], axis=1).astype(float)
    cov = np.cov(pts.T) if n > 1 else np.zeros((2, 2))
    eig = np.sort(np.linalg.eigvalsh(cov))[::-1]
    major = float(2 * np.sqrt(max(eig[0], 0)) * 2.0)   # ~95% 区间
    minor = float(2 * np.sqrt(max(eig[1], 0)) * 2.0)
    circularity = float(4 * np.pi * n / (perimeter ** 2)) if perimeter > 0 else 0.0

    res.update(
        area_px=n,
        area_mm2=round(float(n * spacing_xy[0] * spacing_xy[1]), 4) if spacing_xy else None,
        perimeter_px=perimeter,
        major_axis_px=round(major, 3), minor_axis_px=round(minor, 3),
        circularity=round(min(1.0, circularity), 4),
        centroid_px=[round(float(xs.mean()), 2), round(float(ys.mean()), 2)],
        bbox_px=bbox,
    )
    if prob is not None:
        res["mean_probability"] = round(float(prob[m].mean()), 4) if n else 0.0
    if gt is not None:
        g = gt.astype(bool)
        inter = (m & g).sum(); union = (m | g).sum()
        res["dice"] = round(float(2 * inter / max(1, m.sum() + g.sum())), 4)
        res["iou"] = round(float(inter / max(1, union)), 4)
    return res


# ---------------- 3D ----------------
def _surface_area(mask: np.ndarray, spacing: tuple) -> float:
    """基于边界面的表面积近似：统计每个前景体素暴露的面。"""
    m = mask.astype(bool)
    if not m.any():
        return 0.0
    sx, sy, sz = spacing
    area = 0.0
    for ax, face_area in enumerate((sy * sz, sx * sz, sx * sy)):
        padded = np.pad(m, [(0, 0)] * ax + [(1, 1)] + [(0, 0)] * (2 - ax), constant_values=True)
        sl0 = [slice(None)] * 3; sl1 = [slice(None)] * 3
        sl0[ax] = slice(0, -2); sl1[ax] = slice(2, None)
        exposed = m & (~padded[tuple(sl0)] | ~padded[tuple(sl1)])
        area += int(exposed.sum()) * face_area
    return float(area)


def _extents(mask: np.ndarray, spacing: tuple) -> dict:
    m = mask.astype(bool)
    if not m.any():
        return {"extent_x_mm": 0, "extent_y_mm": 0, "extent_z_mm": 0}
    idx = np.argwhere(m)
    size = idx.max(0) - idx.min(0) + 1
    return {
        "extent_x_mm": round(float(size[0] * spacing[0]), 3),
        "extent_y_mm": round(float(size[1] * spacing[1]), 3),
        "extent_z_mm": round(float(size[2] * spacing[2]), 3),
    }


def _distance_metrics(pred: np.ndarray, gt: np.ndarray, spacing: tuple):
    """HD95 / ASSD（mm）。基于边界体素到另一边界的最近欧氏距离。"""
    from scipy.ndimage import distance_transform_edt
    p, g = pred.astype(bool), gt.astype(bool)
    if not p.any() or not g.any():
        return None, None
    pb = p ^ ndi.binary_erosion(p, np.ones((3, 3, 3)))
    gb = g ^ ndi.binary_erosion(g, np.ones((3, 3, 3)))
    dp = distance_transform_edt(~gb, sampling=spacing)
    dg = distance_transform_edt(~pb, sampling=spacing)
    d_p2g = dp[pb]; d_g2p = dg[gb]
    if len(d_p2g) == 0 or len(d_g2p) == 0:
        return None, None
    hd95 = float(np.percentile(np.concatenate([d_p2g, d_g2p]), 95))
    assd = float((d_p2g.mean() + d_g2p.mean()) / 2)
    return round(hd95, 3), round(assd, 3)


def analyze_3d(label: np.ndarray, spacing: tuple, gt: np.ndarray | None = None) -> dict:
    sx, sy, sz = spacing
    voxel_mm3 = sx * sy * sz
    out = {"dimension": "3D", "spacing_mm": [round(float(x), 4) for x in spacing]}
    per_side = {}
    volumes = {}
    for cid, name in ((config.LEFT, "left"), (config.RIGHT, "right")):
        m = label == cid
        n = int(m.sum())
        vol = n * voxel_mm3
        info = {
            "voxel_count": n,
            "volume_mm3": round(vol, 2),
            "volume_ml": round(vol / 1000.0, 4),
            "surface_area_mm2": round(_surface_area(m, spacing), 2),
            **_extents(m, spacing),
        }
        if n:
            c = ndi.center_of_mass(m)
            info["centroid_voxel"] = [round(float(v), 2) for v in c]
            info["centroid_mm"] = [round(float(v) * s, 2) for v, s in zip(c, spacing)]
        per_side[name] = info
        volumes[name] = vol
        if gt is not None:
            g = gt == cid
            inter = int((m & g).sum())
            info["dice"] = round(float(2 * inter / max(1, n + int(g.sum()))), 4)
            info["iou"] = round(float(inter / max(1, int((m | g).sum()))), 4)
            if n and g.any():
                sens = inter / max(1, int(g.sum()))
                prec = inter / max(1, n)
                info["sensitivity"] = round(float(sens), 4)
                info["precision"] = round(float(prec), 4)
                hd95, assd = _distance_metrics(m, g, spacing)
                info["hd95_mm"] = hd95
                info["assd_mm"] = assd
    total = volumes["left"] + volumes["right"]
    out["per_side"] = per_side
    out["total_volume_mm3"] = round(total, 2)
    out["total_volume_ml"] = round(total / 1000.0, 4)
    if total > 0:
        out["asymmetry_index"] = round(abs(volumes["left"] - volumes["right"]) / total, 4)
        out["left_right_ratio"] = round(volumes["left"] / max(1e-6, volumes["right"]), 4)
    else:
        out["asymmetry_index"] = None
        out["left_right_ratio"] = None
    return out
