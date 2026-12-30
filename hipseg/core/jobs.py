# ====================== 分割任务队列 ======================
"""后台线程执行分割，前端轮询进度。单 worker 队列避免同时占用大量内存。"""
import os
import queue
import threading
import traceback
from pathlib import Path

import numpy as np
import nibabel as nib
from PIL import Image

from .. import config
from . import database as db
from .infer2d import Segmenter2D, pick_2d_model, VALID_2D_MODELS
from .infer3d import Segmenter3D, load_volume, load_full_volume, save_prediction_nifti
from . import sliceview as sv
from .morphology import analyze_2d, analyze_3d
from . import visualization as viz
from . import report as rpt

_q: queue.Queue = queue.Queue()
_engine_cache: dict = {}
_engine_lock = threading.Lock()
_worker_started = threading.Event()


def _engine(kind: str, model_key: str):
    key = (kind, model_key)
    with _engine_lock:
        if key not in _engine_cache:
            _engine_cache[key] = Segmenter2D(model_key) if kind == "2D" else Segmenter3D(model_key)
        return _engine_cache[key]


def enqueue(case_ids: list, model_key: str, threshold: float | None = None):
    for cid in case_ids:
        _q.put((int(cid), model_key, threshold))


def start_worker():
    if _worker_started.is_set():
        return None
    _worker_started.set()
    t = threading.Thread(target=_worker, daemon=True, name="hipseg-worker")
    t.start()
    return t


def _worker():
    while True:
        cid, model_key, threshold = _q.get()
        try:
            _process(cid, model_key, threshold)
        except Exception as e:
            traceback.print_exc()
            db.update_case(cid, status="error", error=str(e), progress=0)
        finally:
            _q.task_done()


def _process(cid: int, model_key: str, threshold: float | None):
    case = db.get_case(cid)
    if not case:
        return
    kind = case["kind"]
    # 按病例模态纠正模型：2D 支持按数据域选择模型（默认 2d_auto 按图像特征自动匹配）；3D 默认 3D RAB-UNet
    if kind == "2D":
        key = str(model_key or "")
        if key not in VALID_2D_MODELS:
            key = "2d_auto"
        if key == "2d_auto":
            key = pick_2d_model(case["file_path"])
        model_key = key
    elif kind == "3D" and not str(model_key).startswith("3d"):
        model_key = "3d_rabunet"
    if threshold is not None:
        try:
            threshold = float(threshold)
        except (TypeError, ValueError):
            threshold = None
    db.update_case(cid, status="segmenting", progress=10, model_key=model_key, error=None)
    rid = config.RESULT_DIR / str(cid)
    rid.mkdir(parents=True, exist_ok=True)
    figures = {}

    if kind == "2D":
        engine = _engine("2D", model_key)
        db.update_case(cid, progress=35)
        with Image.open(case["file_path"]) as im:
            pil = im.convert("RGB")
        mask, prob = engine.predict(pil, threshold=threshold)
        db.update_case(cid, progress=65)

        mask_p = rid / "mask.png"
        prob_p = rid / "prob.npy"
        Image.fromarray(mask * 255).save(mask_p)
        np.save(prob_p, prob)

        ov_p = rid / "overlay.png"
        viz.overlay_2d(pil, mask, prob, out_path=str(ov_p))
        figures["二维分割叠加图"] = str(ov_p)

        metrics = analyze_2d(mask, prob)
        db.update_case(cid, progress=85,
                       result_mask=str(mask_p), result_prob=str(prob_p),
                       overlay_png=str(ov_p), metrics_json="")

    else:
        engine = _engine("3D", model_key)
        db.update_case(cid, progress=25)
        volume, meta = load_volume(case["file_path"])
        db.update_case(cid, progress=45)
        lab = engine.predict(volume, already_normalized=meta.get("normalized", True))
        db.update_case(cid, progress=70)

        mask_p = rid / "label.npy"
        np.save(mask_p, lab)
        nii_p = rid / "segmentation.nii.gz"
        try:
            save_prediction_nifti(lab, meta, str(nii_p))
        except Exception:
            nii_p = None

        # 三维交互网格改为首次查看时按需生成并缓存（避免阻塞分割队列）；
        # 静态三视图直接用原始 T1 全脑 + 分割标签按 RAS 方向重新生成
        tri_p = rid / "triplanar.png"
        try:
            vol_full, aff_full, spacing_full = sv.load_ras_volume(case["file_path"])
            if nii_p and Path(nii_p).exists():
                lab_full = sv.load_ras_label(str(nii_p), vol_full.shape, aff_full)
            else:
                # 降级：将 ROI 预测（1/2）放回全脑坐标
                lab_full = np.zeros(vol_full.shape[:3], dtype=np.uint8)
                off = tuple(int(v) for v in meta.get("roi_offset", (0, 0, 0)))
                z0, z1 = off[0], off[0] + lab.shape[0]
                y0, y1 = off[1], off[1] + lab.shape[1]
                x0, x1 = off[2], off[2] + lab.shape[2]
                lab_full[z0:z1, y0:y1, x0:x1] = lab.astype(np.uint8)
            viz.triplanar_3d(vol_full, lab_full, str(tri_p))
            figures["三维分割三视图"] = str(tri_p)
        except Exception:
            traceback.print_exc()
            tri_p = None

        spacing = meta.get("spacing", (0.8, 0.8, 0.8))
        metrics = analyze_3d(lab, spacing)
        db.update_case(cid, progress=85,
                       result_mask=str(mask_p), result_nifti=str(nii_p) if nii_p else None,
                       triplanar_png=str(tri_p) if tri_p else None,
                       metrics_json="")

    # 报告
    db.update_case(cid, progress=92)
    case2 = dict(case)
    case2["model_name"] = engine.model_name
    html_p = rid / "report.html"
    pdf_p = rid / "report.pdf"
    try:
        rpt.build_html_report(case2, metrics, figures, str(html_p))
        rpt.build_pdf_report(case2, metrics, figures, str(pdf_p))
    except Exception as e:
        print("report error:", e)

    db.update_case(cid, status="segmented", progress=100,
                   model_name=engine.model_name,
                   metrics_json=json_dumps(metrics),
                   report_html=str(html_p), report_pdf=str(pdf_p) if pdf_p.exists() else None)


def json_dumps(obj):
    import json
    return json.dumps(obj, ensure_ascii=False)
