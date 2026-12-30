"""回归：双侧2D强制模型 + 3D mesh曲面 + 静态资源 + 量化字段。"""
import sys, os, time, json
sys.path.insert(0, r"D:\Grade two master\hipseg-system")

from fastapi.testclient import TestClient
from hipseg.web.app import app

client = TestClient(app)
BASE = ""
# 登录以取得会话 cookie
client.post("/api/login", data={"username": "admin", "password": "123456"})

def chk(name, cond, extra=""):
    print(("OK  " if cond else "FAIL"), name, extra)
    return cond

ok = True
# 登录
r = client.get("/api/health"); ok &= chk("health", r.status_code == 200, r.text[:60])

# 静态资源
for p in ["/static/viewer3d.html", "/static/vendor/three.min.js", "/static/vendor/OrbitControls.js"]:
    r = client.get(p); ok &= chk("static " + p, r.status_code == 200, str(len(r.content)))

# 模型列表：2D 只有双侧
r = client.get("/api/models"); models = r.json()
ok &= chk("models 2D only bilateral", len(models["2D"]) == 1 and models["2D"][0]["key"] == "2d_bilateral", str(models["2D"]))

# 上传 2D ADNI 图并分割（应强制双侧、有两个连通域）
p2 = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\train\img\ADNI_007_S_0101_9602_ACPC_084.jpg"
with open(p2, "rb") as f:
    r = client.post("/api/upload", files={"file": ("ADNI_007.jpg", f, "image/jpeg")},
                    data={"subject": "sub2d", "kind": "auto"})
cid2 = r.json()["id"]; print("uploaded 2D id", cid2, r.json()["kind"])
# 故意提交错误的模型键，验证后端纠正
r = client.post("/api/segment", data={"ids": json.dumps([cid2]), "model_key": "2d_bea5"})
ok &= chk("segment queued", r.json().get("queued") == 1, r.text[:80])
for _ in range(120):
    st = client.get(f"/api/cases/{cid2}").json()
    if st["status"] in ("segmented", "error"): break
    time.sleep(1)
ok &= chk("2D segmented", st["status"] == "segmented", st["status"] + " " + str(st.get("error"))[:80])
ok &= chk("2D model forced bilateral", st.get("model_key") == "2d_bilateral", str(st.get("model_key")))
from PIL import Image
import numpy as np
from skimage import measure
mask = np.array(Image.open(st["result_mask"])) > 127
comps = sorted([int(x.area) for x in measure.regionprops(measure.label(mask)) if x.area > 10], reverse=True)
ok &= chk("2D bilateral components>=2", len(comps) >= 2, str(comps[:4]))

# 上传 3D NIfTI 并分割（应生成 mesh_json，标签 17/53）
p3 = r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-718211.nii.gz"
with open(p3, "rb") as f:
    r = client.post("/api/upload", files={"file": ("sub-718211.nii.gz", f, "application/gzip")},
                    data={"subject": "sub3d", "kind": "auto"})
cid3 = r.json()["id"]; print("uploaded 3D id", cid3, r.json()["kind"])
r = client.post("/api/segment", data={"ids": json.dumps([cid3]), "model_key": "3d_rabunet"})
for _ in range(300):
    st3 = client.get(f"/api/cases/{cid3}").json()
    if st3["status"] in ("segmented", "error"): break
    time.sleep(1)
ok &= chk("3D segmented", st3["status"] == "segmented", st3["status"] + " " + str(st3.get("error"))[:80])
ok &= chk("3D mesh_json set", bool(st3.get("mesh_json")), str(st3.get("mesh_json")))
if st3.get("mesh_json"):
    ok &= chk("mesh file exists", os.path.exists(st3["mesh_json"]))
    d = json.load(open(st3["mesh_json"], encoding="utf-8"))
    ok &= chk("mesh has brain+hipp", all(k in d["parts"] for k in ("brain","hipp_left","hipp_right")), str(list(d["parts"].keys())))
    r = client.get("/api/file", params={"path": st3["mesh_json"]})
    ok &= chk("mesh served via API", r.status_code == 200, str(len(r.content)))
r = client.get(f"/api/cases/{cid3}/viewer"); ok &= chk("viewer info", r.status_code == 200, r.text[:80])

# 量化字段存在
ms = st3.get("metrics") or {}
ok &= chk("metrics 3D present", ms.get("dimension") == "3D", str(list(ms.keys())[:6]))
print("\nRESULT:", "ALL PASS" if ok else "SOME FAILED")
