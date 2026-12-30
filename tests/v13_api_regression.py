# -*- coding: utf-8 -*-
"""v1.3 API 回归与缓存/性能实测脚本（针对 dev 服务器）"""
import io, json, os, sys, time
import requests
from PIL import Image

BASE = "http://127.0.0.1:8781"
HERE = os.path.dirname(os.path.abspath(__file__))
RES = []
def rec(name, ok, detail=""):
    RES.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})
    print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)[:220]) if detail != "" else ""))

s = requests.Session()
def login():
    r = s.post(BASE + "/api/login", data={"username": "admin", "password": "123456"})
    return r

r = login()
rec("登录接口", r.status_code == 200 and r.json().get("ok"))

# ---------- /api/health ----------
h = s.get(BASE + "/api/health").json()
rec("health 版本 1.3.0", h.get("version") == "1.3.0", h)

# ---------- viewer ----------
v = s.get(BASE + "/api/cases/2/viewer").json()
shape = v.get("shape")
rec("viewer: RAS 形状与平面尺寸", shape == [208, 300, 320] and v["planes"]["axial"]["n"] == 320
    and v["planes"]["coronal"]["n"] == 300 and v["planes"]["sagittal"]["n"] == 208
    and v["planes"]["axial"]["height"] == 300 and v["planes"]["axial"]["width"] == 208,
    {"shape": shape, "ax": v["planes"]["axial"]})
rec("viewer: 方向标签与放射学约定", v["planes"]["axial"]["labels"] == {"top": "A", "bottom": "P", "left": "R", "right": "L"}
    and v["planes"]["coronal"]["labels"] == {"top": "S", "bottom": "I", "left": "R", "right": "L"}
    and v["planes"]["sagittal"]["labels"] == {"top": "S", "bottom": "I", "left": "A", "right": "P"},
    v["planes"]["sagittal"]["labels"])
m = v.get("metrics") or {}
rec("viewer: 量化指标来自原始掩膜", abs(m["left"]["volume_ml"] - 4.3392) < 1e-3 and abs(m["right"]["volume_ml"] - 4.4042) < 1e-3
    and abs(m["total_volume_ml"] - 8.7434) < 1e-3 and abs(m["asymmetry_index"] - 0.0074) < 1e-3
    and m["left"]["voxel_count"] == 8475 and m["right"]["voxel_count"] == 8602, m.get("total_volume_ml"))
rec("viewer: 网格版本与算法字段", v.get("mesh_version") == 4 and v.get("mesh_algo") == "t1-deepbet-iso-v4", [v.get("mesh_version"), v.get("mesh_algo")])
rec("viewer: 焦点层与分侧峰值层", v["focus"] == [132, 141, 169] and "left" in v.get("side_focus", {}), v.get("side_focus"))

# ---------- slice ----------
def get_slice(cid, **params):
    return s.get(f"{BASE}/api/cases/{cid}/slice", params=params)

t0 = time.time()
r = get_slice(2, plane="axial", index=169, mode="overlay")
dt_first = (time.time() - t0) * 1000
rec("slice: overlay 200 PNG", r.status_code == 200 and r.headers["content-type"] == "image/png", f"{len(r.content)}B {dt_first:.0f}ms")
im = Image.open(io.BytesIO(r.content))
rec("slice: axial overlay 尺寸 (W=208,H=300)", im.size == (208, 300), im.size)

# 缓存命中耗时（同一张）
t0 = time.time()
r2 = get_slice(2, plane="axial", index=169, mode="overlay")
dt_hit = (time.time() - t0) * 1000
rec("slice: 相同切片命中缓存且内容一致", r2.content == r.content and dt_hit < max(dt_first * 2, 200), f"{dt_hit:.0f}ms")

r = get_slice(2, plane="axial", index=169, mode="gray")
im = Image.open(io.BytesIO(r.content))
rec("slice: gray 为单通道图且尺寸一致", r.status_code == 200 and im.size == (208, 300) and im.mode in ("L", "I;16"), im.mode)
r = get_slice(2, plane="axial", index=169, mode="mask")
im = Image.open(io.BytesIO(r.content))
rec("slice: mask 为透明底 RGBA", r.status_code == 200 and im.mode == "RGBA" and im.size == (208, 300), im.mode)
# 掩膜颜色：左红右蓝（在焦点层统计非透明像素平均色）
import numpy as np
arr = np.array(im)
alpha = arr[..., 3] > 40
if alpha.any():
    px = arr[alpha][:, :3].astype(float)
    red = px[(px[:, 0] > px[:, 2] + 40)]
    blue = px[(px[:, 2] > px[:, 0] + 40)]
    # 画面左侧应为蓝色(右海马)，画面右侧应为红色(左海马)
    xs = np.where(alpha)[1]
    xr = xs[(arr[alpha][:, 0].astype(int) > arr[alpha][:, 2].astype(int) + 40)].mean()
    xb = xs[(arr[alpha][:, 2].astype(int) > arr[alpha][:, 0].astype(int) + 40)].mean()
    rec("slice: 轴状位画面左蓝(右海马)右红(左海马)", len(red) > 50 and len(blue) > 50 and xb < xr,
        {"red_x": round(float(xr), 1), "blue_x": round(float(xb), 1), "n_red": len(red), "n_blue": len(blue)})
else:
    rec("slice: 轴状位掩膜非空", False)

for plane, idx, size in (("coronal", 141, (208, 320)), ("sagittal", 132, (300, 320))):
    r = get_slice(2, plane=plane, index=idx, mode="overlay")
    im = Image.open(io.BytesIO(r.content))
    rec(f"slice: {plane} overlay 尺寸 (W={size[0]},H={size[1]})", r.status_code == 200 and im.size == size, im.size)

# 旧 axis= 参数兼容：0/1/2 -> sagittal/coronal/axial，内容应与新接口一致
for axis, plane, idx in ((2, "axial", 169), (1, "coronal", 141), (0, "sagittal", 132)):
    ra = get_slice(2, axis=axis, index=idx, mode="overlay")
    rn = get_slice(2, plane=plane, index=idx, mode="overlay")
    rec(f"slice: 旧参数 axis={axis} -> {plane} 字节一致", ra.status_code == 200 and ra.content == rn.content)
# 越界 index 自动夹取
rneg = get_slice(2, plane="axial", index=-5, mode="gray"); r0 = get_slice(2, plane="axial", index=0, mode="gray")
rbig = get_slice(2, plane="axial", index=99999, mode="gray"); rmax = get_slice(2, plane="axial", index=319, mode="gray")
rec("slice: index 越界自动夹取", rneg.content == r0.content and rbig.content == rmax.content)
# 异常
rec("slice: 非法 plane -> 400", get_slice(2, plane="oblique", index=0).status_code == 400)
rec("slice: 非法 mode -> 400", get_slice(2, plane="axial", index=0, mode="rgb").status_code == 400)
rec("slice: 2D 病例切片 -> 400", get_slice(1, plane="axial", index=0).status_code == 400)
rec("slice: 不存在病例 -> 404", get_slice(9999, plane="axial", index=0).status_code == 404)

# ---------- mesh 缓存：命中 ----------
t0 = time.time()
r = s.get(BASE + "/api/cases/2/mesh")
dt_hit = (time.time() - t0) * 1000
j = r.json()
rec("mesh: 缓存命中响应头与耗时", r.status_code == 200 and r.headers.get("X-Mesh-Cache") == "hit"
    and r.headers.get("X-Mesh-Version") == "4" and dt_hit < 2000, f"{dt_hit:.0f}ms size={len(r.content)/1048576:.2f}MB")
rec("mesh: 版本/算法/sig 字段", j.get("v") == 4 and j.get("algo") == "t1-deepbet-iso-v4" and len(j.get("sig", "")) == 16, j.get("sig"))
parts = j["parts"]
nf = {k: len(v["f"]) // 3 for k, v in parts.items()}
nv = {k: len(v["v"]) // 3 for k, v in parts.items()}
rec("mesh: 部件面数预算与文件体积", nf["brain"] == 99998 and nf["hipp_left"] == 9504 and nf["hipp_right"] == 9404
    and len(r.content) < 4.2 * 1048576, {"faces": nf, "verts": nv, "MB": round(len(r.content) / 1048576, 2)})
meta = j.get("meta", {})
rec("mesh: 元数据声明近似表面与量化解耦", meta.get("approx_surface") is False and "FreeSurfer" in meta.get("surface_note", "")
    and "原始分割掩膜" in meta.get("surface_note", ""), {k: meta.get(k) for k in ("brain_method", "tissue_threshold", "gen_seconds", "approx_surface")})
# 空间范围：大脑/海马应在同一坐标空间，且海马位于大脑包围盒内
import numpy as np
def bounds(part):
    a = np.array(part["v"], dtype=np.float32).reshape(-1, 3) / j["q"]
    return a.min(0), a.max(0)
bb_min, bb_max = bounds(parts["brain"])
ok_space = True
info = {}
for side in ("hipp_left", "hipp_right"):
    hmin, hmax = bounds(parts[side])
    inside = bool((hmin >= bb_min - 0.05).all() and (hmax <= bb_max + 0.05).all())
    info[side] = {"min": [round(float(x), 3) for x in hmin], "max": [round(float(x), 3) for x in hmax], "inside_brain": inside}
    ok_space = ok_space and inside
# 左右海马 X 坐标符号：左(+X) 右(-X)（右手系 X=左）
lmin, lmax = bounds(parts["hipp_left"]); rmin, rmax = bounds(parts["hipp_right"])
xsign_ok = (lmin[0] + lmax[0]) > 0 and (rmin[0] + rmax[0]) < 0
rec("mesh: 左右海马位于大脑包围盒内（同一物理坐标系）", ok_space, {"brain": [[round(float(x), 3) for x in bb_min], [round(float(x), 3) for x in bb_max]], **info})
rec("mesh: 左右海马 X 轴符号符合 X=左(+)/右(-)", xsign_ok, {"left_cx": round(float(lmin[0] + lmax[0]), 3), "right_cx": round(float(rmin[0] + rmax[0]), 3)})
rec("mesh: 2D 病例 -> 400 / 不存在 -> 404",
    s.get(BASE + "/api/cases/1/mesh").status_code == 400 and s.get(BASE + "/api/cases/9999/mesh").status_code == 404)

# ---------- 3D 病例 6 缓存未命中重生成实测 ----------
rid = os.path.join(HERE, "dev_data", "results", "6")
mp = os.path.join(rid, "mesh.json"); bmp = os.path.join(rid, "brain_mask.nii.gz")
if os.path.exists(mp): os.remove(mp)
if os.path.exists(bmp): os.remove(bmp)
t0 = time.time()
r = s.get(BASE + "/api/cases/6/mesh", timeout=180)
dt_miss = time.time() - t0
j6 = r.json()
rec("mesh: 缓存未命中时重新生成并写缓存", r.status_code == 200 and r.headers.get("X-Mesh-Cache") == "miss"
    and j6.get("v") == 4, f"{dt_miss:.1f}s size={len(r.content)/1048576:.2f}MB gen={j6.get('meta',{}).get('gen_seconds')}s")
rec("mesh: 生成后 brain_mask.nii.gz 已落盘", os.path.exists(bmp) and os.path.getsize(bmp) > 10000, os.path.getsize(bmp) if os.path.exists(bmp) else 0)
t0 = time.time()
r2 = s.get(BASE + "/api/cases/6/mesh")
dt_hit2 = time.time() - t0
rec("mesh: 二次请求命中缓存且字节一致", r2.headers.get("X-Mesh-Cache") == "hit" and r2.content == r.content, f"{dt_hit2*1000:.0f}ms")

# ---------- 病例 6 的静态三视图与报告文件 ----------
d6 = os.path.join(rid)
fl = sorted(os.listdir(d6))
c6 = s.get(BASE + "/api/cases/6").json()
m6 = c6.get("metrics") or {}
rec("case6: 静态三视图/分割结果/报告产物齐全", all(x in fl for x in ("triplanar.png", "segmentation.nii.gz", "report.html", "report.pdf")), fl)
rec("case6: 新上传病例 3D 分割指标与原始病例一致", c6.get("status") == "segmented" and abs((m6.get("total_volume_ml") or 0) - 8.7434) < 1e-3
    and abs((m6.get("asymmetry_index") or 0) - 0.0074) < 1e-3, {"total": m6.get("total_volume_ml"), "asym": m6.get("asymmetry_index")})

# ---------- 2D 回归：对 case4 (audit_demo_2d.jpg) 运行 2D 分割 ----------
mods = s.get(BASE + "/api/models").json()
rec("models: 2D/3D 模型列表可用", mods["2D"][0]["key"] == "2d_bilateral" and len(mods["3D"]) >= 2, mods["2D"][0])
r = s.post(BASE + "/api/segment", data={"ids": "[4]", "model_key": "2d_bilateral"})
rec("2D: /api/segment 入队", r.status_code == 200 and r.json().get("queued") == 1, r.text[:120])
t0 = time.time(); c4 = None
while time.time() - t0 < 180:
    c4 = s.get(BASE + "/api/cases/4").json()
    if c4.get("status") in ("segmented", "failed"):
        break
    time.sleep(1.0)
dt2d = time.time() - t0
rec("2D: 分割完成且产出掩膜/叠加图/指标", c4["status"] == "segmented" and c4.get("result_mask") and os.path.exists(c4["result_mask"] or "")
    and c4.get("overlay_png") and os.path.exists(c4["overlay_png"] or "") and c4.get("metrics"),
    f"{dt2d:.1f}s status={c4['status']} metrics_keys={list((c4.get('metrics') or {}).keys())[:8]}")
if c4.get("metrics"):
    mm = c4["metrics"]
    print("    2D metrics:", json.dumps({k: mm.get(k) for k in ("dimension", "left_area_mm2", "right_area_mm2", "left_volume_ml", "right_volume_ml", "asymmetry_index") if k in mm}, ensure_ascii=False))

print("\nSUMMARY:", sum(1 for x in RES if x["ok"]), "/", len(RES), "passed")
with open(os.path.join(HERE, "v13_api_regression.json"), "w", encoding="utf-8") as f:
    json.dump(RES, f, ensure_ascii=False, indent=1)
sys.exit(0 if all(x["ok"] for x in RES) else 2)
