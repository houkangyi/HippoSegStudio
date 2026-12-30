# ====================== Web 服务后端 ======================
import hashlib
import io
import json
import os
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path

import numpy as np
import nibabel as nib
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import config
from ..core import database as db
from ..core import jobs
from ..core.infer3d import load_full_volume
from ..core import visualization as viz
from ..core import sliceview as sv
from ..core.mesh3d import export_brain_mesh, MESH_VERSION, MESH_ALGO
from ..core import brain_llm as brain

app = FastAPI(title=config.APP_NAME, version=config.APP_VERSION)

STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

_sessions: set = set()

# 三维切片/网格缓存：避免每次拖动滑块都重新解压整份 NIfTI
_cache_lock = threading.RLock()
_vol_cache: OrderedDict = OrderedDict()      # key -> (vol, lab, spacing, affine)
_vol_cache_max = 3
_png_cache: OrderedDict = OrderedDict()      # (cid, plane, idx, mode, mt) -> bytes
_png_cache_max = 420
_mesh_lock = threading.Lock()
_win_cache: dict = {}                         # cid -> (mt, window)


def _file_mt(p):
    try:
        st = os.stat(p)
        return (st.st_mtime_ns, st.st_size)
    except Exception:
        return None


def _load_case_arrays(cid: int):
    """按病例缓存 RAS 规范空间下的 (volume, label, spacing, affine)。"""
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "病例不存在")
    vp = c.get("file_path")
    lp = c.get("result_nifti") if c.get("result_nifti") and Path(c["result_nifti"]).exists() else c.get("result_mask")
    mt_v, mt_l = _file_mt(vp), _file_mt(lp)
    key = (cid, mt_v, mt_l)
    with _cache_lock:
        hit = _vol_cache.get(key)
        if hit is not None:
            _vol_cache.move_to_end(key)
            return hit
    vol, affine, spacing = sv.load_ras_volume(vp)
    if lp and str(lp).lower().endswith((".nii", ".nii.gz")):
        lab = sv.load_ras_label(str(lp), vol.shape, affine)
    elif lp and str(lp).lower().endswith(".npy"):
        raw = np.load(str(lp))
        if raw.shape[:3] == vol.shape[:3]:
            lab = sv.norm_labels(raw)
        else:
            lab = np.zeros(vol.shape[:3], dtype=np.uint8)
    else:
        lab = np.zeros(vol.shape[:3], dtype=np.uint8)
    out = (vol, lab, spacing, affine)
    with _cache_lock:
        _vol_cache[key] = out
        _vol_cache.move_to_end(key)
        while len(_vol_cache) > _vol_cache_max:
            _vol_cache.popitem(last=False)
    return out


def _window_for(cid: int, vol: np.ndarray) -> tuple[float, float]:
    key = (cid, _file_mt(db.get_case(cid).get("file_path")))
    with _cache_lock:
        hit = _win_cache.get(key)
        if hit is not None:
            return hit
    win = sv.window_range(vol)
    with _cache_lock:
        _win_cache[key] = win
    return win


def _authorized(request: Request) -> bool:
    token = request.cookies.get("hipseg_token")
    return token in _sessions


@app.on_event("startup")
def on_startup():
    jobs.start_worker()


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


# ---------------- 认证 ----------------
@app.post("/api/login")
def login(username: str = Form(...), password: str = Form(...)):
    s = config.load_settings()
    if username == s.get("username") and password == s.get("password"):
        token = uuid.uuid4().hex
        _sessions.add(token)
        resp = JSONResponse({"ok": True})
        resp.set_cookie("hipseg_token", token, httponly=True, max_age=7 * 24 * 3600)
        return resp
    raise HTTPException(401, "用户名或密码错误")


@app.post("/api/logout")
def logout(request: Request):
    token = request.cookies.get("hipseg_token")
    if token:
        _sessions.discard(token)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("hipseg_token")
    return resp


@app.get("/api/session")
def session(request: Request):
    return {"authorized": _authorized(request)}


@app.post("/api/password")
def change_password(request: Request, old: str = Form(...), new: str = Form(...)):
    if not _authorized(request):
        raise HTTPException(401, "未登录")
    s = config.load_settings()
    if old != s.get("password"):
        raise HTTPException(400, "原密码错误")
    s["password"] = new
    config.save_settings(s)
    return {"ok": True}


# ---------------- 数据管理 ----------------
@app.post("/api/upload")
async def upload(request: Request, file: UploadFile = File(...), subject: str = Form(""),
                 note: str = Form(""), kind: str = Form("auto")):
    if not _authorized(request):
        raise HTTPException(401, "未登录")
    name = file.filename or "untitled"
    lower = name.lower()
    if kind == "auto":
        if lower.endswith((".nii", ".nii.gz", ".npz")):
            kind = "3D"
        elif lower.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")):
            kind = "2D"
        else:
            raise HTTPException(400, "不支持的文件格式（支持 PNG/JPG/TIFF/NIfTI/NPZ）")
    save_name = f"{uuid.uuid4().hex[:8]}_{name}"
    path = config.UPLOAD_DIR / save_name
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    cid = db.add_case(name, kind, str(path), subject=subject, note=note)
    return {"ok": True, "id": cid, "kind": kind, "name": name}


@app.get("/api/cases")
def cases(status: str | None = None, kind: str | None = None):
    return db.list_cases(status, kind)


@app.get("/api/stats")
def get_stats():
    return db.stats()


@app.get("/api/cases/{cid}")
def get_case(cid: int):
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "病例不存在")
    if c.get("metrics_json"):
        try:
            c["metrics"] = json.loads(c["metrics_json"])
        except Exception:
            c["metrics"] = None
    return c


@app.put("/api/cases/{cid}")
def edit_case(cid: int, name: str | None = Form(None), subject: str | None = Form(None),
              note: str | None = Form(None)):
    fields = {k: v for k, v in (("name", name), ("subject", subject), ("note", note)) if v is not None}
    db.update_case(cid, **fields)
    return {"ok": True}


@app.delete("/api/cases/{cid}")
def remove_case(cid: int):
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "病例不存在")
    # 清理文件
    for key in ("file_path", "result_mask", "result_prob", "result_nifti", "overlay_png",
                "triplanar_png", "render_png", "rotation_gif", "report_html", "report_pdf", "mesh_json"):
        p = c.get(key)
        if p and Path(p).exists():
            try:
                Path(p).unlink()
            except Exception:
                pass
    db.delete_case(cid)
    return {"ok": True}


@app.get("/api/cases/{cid}/image")
def case_image(cid: int):
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404)
    return FileResponse(c["file_path"])


@app.get("/api/cases/{cid}/slice")
def case_slice(cid: int, plane: str | None = None, index: int = 0, mode: str = "overlay",
               axis: int | None = None):
    """三维病例任意解剖平面切片（RAS 统一方向 + 放射学显示 + 左红右蓝掩膜）。

    参数：
      plane : axial | coronal | sagittal
      index : 该平面序号（axial 为 S 轴序号，coronal 为 A 轴，sagittal 为 R 轴）
      mode  : gray（灰阶 MRI）| mask（透明底彩色掩膜 RGBA）| overlay（叠加图，默认）
      axis  : 兼容旧参数：0/1/2 -> sagittal/coronal/axial（仅当未给 plane 时生效）
    """
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404)
    if c["kind"] != "3D":
        raise HTTPException(400, "仅三维数据支持切片浏览")
    if plane is None:
        plane = {0: "sagittal", 1: "coronal", 2: "axial"}.get(int(axis) % 3 if axis is not None else 2, "axial")
    plane = str(plane).lower()
    if plane not in sv.PLANES:
        raise HTTPException(400, f"未知平面: {plane}")
    if mode not in ("gray", "mask", "overlay"):
        raise HTTPException(400, f"未知切片模式: {mode}")
    try:
        volume, label, spacing, _aff = _load_case_arrays(cid)
        n = sv.plane_len(volume.shape, plane)
        idx = int(max(0, min(n - 1, int(index))))
        lp = c.get("result_nifti") if c.get("result_nifti") and Path(c["result_nifti"]).exists() else c.get("result_mask")
        key = (cid, plane, idx, mode, _file_mt(lp))
        with _cache_lock:
            png = _png_cache.get(key)
            if png is not None:
                _png_cache.move_to_end(key)
                return Response(content=png, media_type="image/png",
                                headers={"Cache-Control": "public, max-age=3600"})
        vol2 = sv.plane_slice(volume, plane, idx)
        if mode == "gray":
            img = sv.gray_image(vol2, _window_for(cid, volume))
        else:
            lab2 = sv.plane_slice(label, plane, idx)
            if mode == "mask":
                img = sv.mask_rgba(lab2)
            else:
                img = sv.overlay_image(vol2, lab2, _window_for(cid, volume), alpha=0.55)
        png = sv.png_bytes(img)
        with _cache_lock:
            _png_cache[key] = png
            _png_cache.move_to_end(key)
            while len(_png_cache) > _png_cache_max:
                _png_cache.popitem(last=False)
        return Response(content=png, media_type="image/png",
                        headers={"Cache-Control": "public, max-age=3600"})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"切片生成失败: {e}")


def _metrics_summary(c: dict) -> dict | None:
    m = None
    if c.get("metrics_json"):
        try:
            m = json.loads(c["metrics_json"])
        except Exception:
            m = None
    if not isinstance(m, dict) or m.get("dimension") != "3D":
        return None
    ps = m.get("per_side") or {}
    out = {
        "spacing_mm": m.get("spacing_mm"),
        "total_volume_mm3": m.get("total_volume_mm3"),
        "total_volume_ml": m.get("total_volume_ml"),
        "asymmetry_index": m.get("asymmetry_index"),
        "left_right_ratio": m.get("left_right_ratio"),
    }
    for side in ("left", "right"):
        d = ps.get(side) or {}
        out[side] = {
            "voxel_count": d.get("voxel_count"),
            "volume_mm3": d.get("volume_mm3"),
            "volume_ml": d.get("volume_ml"),
            "surface_area_mm2": d.get("surface_area_mm2"),
            "extent_x_mm": d.get("extent_x_mm"),
            "extent_y_mm": d.get("extent_y_mm"),
            "extent_z_mm": d.get("extent_z_mm"),
        }
    return out


@app.get("/api/cases/{cid}/viewer")
def viewer_info(cid: int):
    """三维查看器初始化信息：RAS 形状、海马质心焦点、间距、各平面方向与量化指标。"""
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404)
    try:
        volume, label, spacing, _aff = _load_case_arrays(cid)
        shape = [int(s) for s in volume.shape[:3]]
        focus = sv.label_focus(label, tuple(shape))
        planes = {}
        for p in sv.PLANES:
            h, w = sv.plane_shape(tuple(shape), p)
            planes[p] = {
                "n": sv.plane_len(tuple(shape), p),
                "height": h, "width": w,
                "labels": sv.PLANE_LABELS[p],
                "cn": sv.PLANE_CN[p],
            }
        return {
            "shape": shape,
            "focus": focus,
            "side_focus": sv.side_focus(label, tuple(shape)),
            "spacing": [round(float(s), 4) for s in spacing],
            "planes": planes,
            "metrics": _metrics_summary(c),
            "model_name": c.get("model_name"),
            "mesh_version": MESH_VERSION,
            "mesh_algo": MESH_ALGO,
        }
    except HTTPException:
        raise
    except Exception:
        return {"shape": [256, 256, 256], "focus": [128, 128, 128], "planes": {}, "metrics": None}


def _mesh_sig(c: dict) -> str:
    vp = c.get("file_path")
    lp = c.get("result_nifti") if c.get("result_nifti") and Path(c["result_nifti"]).exists() else c.get("result_mask")
    raw = f"{MESH_VERSION}|{MESH_ALGO}|{_file_mt(vp)}|{_file_mt(lp)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _mesh_cache_ok(path: Path, sig: str) -> bool:
    try:
        if not path.exists() or path.stat().st_size < 5000:
            return False
        txt = path.read_text(encoding="utf-8", errors="ignore")[:600]
        return ('"v":4' in txt or f'"v":{MESH_VERSION}' in txt) and f'"sig":"{sig}"' in txt
    except Exception:
        return False


@app.get("/api/cases/{cid}/mesh")
def case_mesh(cid: int):
    """返回三维网格 JSON（真实 T1 近似脑组织表面 + 左右海马 + 可选头皮）；带磁盘缓存。

    缓存键 sig 由网格算法版本与影像/标签文件 mtime+size 组成；命中时不再执行
    脑提取与 Marching Cubes。响应头 X-Mesh-Cache: hit|miss，X-Mesh-Time-Ms 为本次耗时。
    """
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404)
    if c["kind"] != "3D":
        raise HTTPException(400, "仅三维数据支持网格查看")
    rid = config.RESULT_DIR / str(cid)
    rid.mkdir(parents=True, exist_ok=True)
    mp = rid / "mesh.json"
    sig = _mesh_sig(c)
    t0 = time.time()
    with _mesh_lock:
        if _mesh_cache_ok(mp, sig):
            return FileResponse(str(mp), media_type="application/json", headers={
                "Cache-Control": "no-cache",
                "X-Mesh-Cache": "hit",
                "X-Mesh-Version": str(MESH_VERSION),
                "X-Mesh-Time-Ms": str(int((time.time() - t0) * 1000)),
            })
        try:
            vol, lab, spacing, aff = _load_case_arrays(cid)
            mask_path = rid / "brain_mask.nii.gz"
            export_brain_mesh(
                vol, lab, str(mp),
                spacing=spacing, affine=aff,
                brain_mask_path=str(mask_path), sig=sig,
            )
            try:
                db.update_case(cid, mesh_json=str(mp))
            except Exception:
                pass
            return FileResponse(str(mp), media_type="application/json", headers={
                "Cache-Control": "no-cache",
                "X-Mesh-Cache": "miss",
                "X-Mesh-Version": str(MESH_VERSION),
                "X-Mesh-Time-Ms": str(int((time.time() - t0) * 1000)),
            })
        except Exception as e:
            raise HTTPException(500, f"三维网格生成失败: {e}")


@app.get("/api/cases/{cid}/view")
def viewer_frame(cid: int, angle: int = 0):
    """返回指定方位角的三维脑+海马渲染帧。"""
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404)
    d = config.RESULT_DIR / str(cid) / "viewer"
    files = sorted(d.glob("view_*.png")) if d.exists() else []
    if not files:
        raise HTTPException(404, "尚无三维视图")
    p = files[angle % len(files)]
    return FileResponse(str(p))


@app.get("/api/file")
def serve_file(path: str):
    """安全提供结果文件（限制在系统数据目录内）。"""
    p = Path(path).resolve()
    root = config.DATA_ROOT.resolve()
    if root not in p.parents and p != root:
        raise HTTPException(403, "禁止访问")
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p))


# ---------------- 分割 ----------------
@app.post("/api/segment")
def segment(ids: str = Form(...), model_key: str = Form(...), threshold: float | None = Form(None)):
    """前端以 JSON 字符串提交 ids，例如 ids='[1,2,3]'。"""
    try:
        parsed = json.loads(ids)
    except Exception:
        parsed = [ids]
    if not isinstance(parsed, list):
        parsed = [parsed]
    valid = [int(i) for i in parsed]
    try:
        threshold = float(threshold) if threshold is not None else None
    except (TypeError, ValueError):
        threshold = None
    jobs.start_worker()          # 确保 worker 已启动（兼容未触发 startup 的场景）
    jobs.enqueue(valid, model_key, threshold)
    return {"ok": True, "queued": len(valid)}


@app.get("/api/models")
def models():
    return {
        "2D": [
            {"key": "2d_auto", "name": "自动匹配训练域（推荐：MDD/MDD2→BEA-UNet，ADNI→双侧模型）"},
            {"key": "2d_bea_final", "name": "BEA-UNet 最终版（MDD2 固定 ROI，论文主模型）"},
            {"key": "2d_bea5", "name": "BEA-UNet v5（MDD 数据集，256×256）"},
            {"key": "2d_bilateral", "name": "Attention U-Net 双侧模型（ADNI 数据）"},
        ],
        "3D": [
            {"key": "3d_rabunet", "name": "3D RAB-UNet（本文方法，推荐）"},
            {"key": "3d_unet", "name": "3D U-Net（基础方案）"},
        ],
    }


@app.get("/api/health")
def health():
    return {"ok": True, "app": config.APP_NAME, "version": config.APP_VERSION}


# ---------------- 抑郁脑影像智能问答（定制领域模型） ----------------
@app.get("/api/cases/{cid}/brief")
def case_brief(cid: int):
    """返回该病例的问答初始卡片（结构化摘要 + 推荐问题 + 当前推理模式）。"""
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "病例不存在")
    try:
        return brain.case_brief(c)
    except Exception as e:
        raise HTTPException(500, f"病例摘要生成失败: {e}")


@app.post("/api/cases/{cid}/chat")
def case_chat(cid: int, question: str = Form(...), history: str = Form("[]")):
    """基于本病例分割指标回答自然语言问题。"""
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "病例不存在")
    q = (question or "").strip()
    if not q:
        raise HTTPException(400, "请输入问题")
    if len(q) > 800:
        q = q[:800]
    hist = []
    try:
        parsed = json.loads(history or "[]")
        if isinstance(parsed, list):
            hist = [h for h in parsed[-8:] if isinstance(h, dict)]
    except Exception:
        hist = []
    try:
        return brain.answer(c, q, hist)
    except Exception as e:
        raise HTTPException(500, f"问答生成失败: {e}")


@app.get("/api/llm/config")
def llm_config_get():
    return brain.public_llm_config()


@app.post("/api/llm/config")
def llm_config_set(enabled: str = Form("0"), base_url: str = Form(""), model: str = Form(""),
                   api_key: str = Form(""), clear_key: str = Form("0")):
    brain.save_llm_config(enabled=str(enabled).lower() in ("1", "true", "on", "yes"),
                          base_url=base_url, model=model, api_key=api_key,
                          clear_key=str(clear_key).lower() in ("1", "true", "on", "yes"))
    return {"ok": True, **brain.public_llm_config()}


@app.post("/api/llm/test")
def llm_test():
    return brain.test_llm()
