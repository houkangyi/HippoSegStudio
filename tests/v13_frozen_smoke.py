# -*- coding: utf-8 -*-
"""打包版（dist/release7）冒烟测试：验证冻结环境下 deepbet 脑提取、网格缓存、切片与前端资源。"""
import os, sys, time
import requests

BASE = "http://127.0.0.1:8782"
RES = []
def rec(name, ok, detail=""):
    RES.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)[:200]) if detail != "" else ""), flush=True)

s = requests.Session()
ok = False
for _ in range(180):
    try:
        r = s.get(BASE + "/api/health", timeout=3)
        if r.status_code == 200:
            ok = True; break
    except Exception:
        pass
    time.sleep(1)
rec("冻结版启动并响应 /api/health", ok, s.get(BASE + "/api/health").text if ok else "timeout")
if not ok:
    sys.exit(2)
h = s.get(BASE + "/api/health").json()
rec("版本号 1.3.0", h.get("version") == "1.3.0", h)

html = s.get(BASE + "/static/viewer3d.html").text
rec("静态资源包含 v1.3 四窗口查看器", "三维脑影像交互视图" in html and "camera.up.set(0, 0, 1)" in html and "applyHippMaterials" in html)
appjs = s.get(BASE + "/static/app.js").text
rec("app.js 使用 iframe 嵌入 viewer3d", "viewer3d.html?case=" in appjs and "openViewer" in appjs)
idx = s.get(BASE + "/").text
rec("首页版本提示 v1.3", "v1.3" in idx)

rec("登录", s.post(BASE + "/api/login", data={"username": "admin", "password": "123456"}).json().get("ok"))
v = s.get(BASE + "/api/cases/2/viewer").json()
rec("冻结版 viewer 接口(RAS/方向/指标)", v.get("shape") == [208, 300, 320] and v["planes"]["axial"]["labels"]["left"] == "R"
    and abs((v.get("metrics") or {}).get("total_volume_ml", 0) - 8.7434) < 1e-3, v.get("shape"))
sl = s.get(BASE + "/api/cases/2/slice", params={"plane": "axial", "index": 169, "mode": "overlay"})
rec("冻结版 slice 接口(PNG)", sl.status_code == 200 and sl.headers.get("content-type") == "image/png" and len(sl.content) > 10000, len(sl.content))

for _f in ("mesh.json", "brain_mask.nii.gz"):
    _p = os.path.join(r"D://Grade two master//hipseg-system", "tests", "frozen_v13_data", "results", "2", _f)
    if os.path.exists(_p):
        os.remove(_p)
t0 = time.time()
r = s.get(BASE + "/api/cases/2/mesh", timeout=240)
dt = time.time() - t0
j = r.json() if r.status_code == 200 else {}
rec("冻结版网格缓存未命中：deepbet + MC 完整生成", r.status_code == 200 and r.headers.get("X-Mesh-Cache") == "miss"
    and j.get("v") == 4 and j.get("meta", {}).get("brain_method", "").startswith("deepbet")
    and j["parts"]["brain"] and j["parts"]["hipp_left"] and j["parts"]["hipp_right"],
    f"{dt:.1f}s gen={j.get('meta',{}).get('gen_seconds')}s brain_method={j.get('meta',{}).get('brain_method')}")
print("     meta:", {k: j.get("meta", {}).get(k) for k in ("brain_method", "tissue_threshold", "approx_surface", "gen_seconds")}, flush=True)
t0 = time.time()
r2 = s.get(BASE + "/api/cases/2/mesh", timeout=60)
dt2 = time.time() - t0
rec("冻结版网格缓存命中", r2.headers.get("X-Mesh-Cache") == "hit" and r2.content == r.content, f"{dt2*1000:.0f}ms")

c4 = s.get(BASE + "/api/cases/4").json()
rec("冻结版 2D 结果可访问(回归)", c4.get("status") == "segmented" and os.path.exists(c4.get("overlay_png") or ""), c4.get("status"))
# 说明：测试数据目录为 dev_data 的副本，DB 中旧记录的绝对路径仍指向原目录，/api/file 限制在数据根目录内，
# 因此这里改为验证本数据根目录下的 3D 静态产物文件可正常下载
p_tri = os.path.join(r"D://Grade two master//hipseg-system", "tests", "frozen_v13_data", "results", "2", "triplanar.png")
fr = s.get(BASE + "/api/file", params={"path": p_tri})
rec("冻结版静态产物文件可下载(三视图 PNG)", fr.status_code == 200 and len(fr.content) > 10000, len(fr.content))

print("\nSUMMARY:", sum(1 for _, ok in RES if ok), "/", len(RES), "passed")
sys.exit(0 if all(ok for _, ok in RES) else 2)
