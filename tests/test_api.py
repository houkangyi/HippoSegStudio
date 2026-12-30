"""端到端 API 测试（不启动浏览器，直接调 uvicorn TestClient）。"""
import sys, json, time
from pathlib import Path
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from fastapi.testclient import TestClient
from hipseg.web.app import app

c = TestClient(app)
print("health", c.get("/api/health").json())
r = c.post("/api/login", data={"username": "admin", "password": "123456"})
print("login", r.status_code, r.json())
assert r.json()["ok"]

# 上传 2D
p2 = r"D:\Grade two master\minipaper\Attention u-net\datasets\MDD\files\test\both\original\sub-718318_ACPC_130.jpg"
with open(p2, "rb") as f:
    r = c.post("/api/upload", files={"file": ("sub-718318_ACPC_130.jpg", f, "image/jpeg")},
               data={"subject": "sub-718318", "kind": "2D"})
print("upload2d", r.status_code, r.json())
cid2 = r.json()["id"]

# 上传 3D
p3 = r"D:\Grade two master\minipaper\3D RAB-UNet\data\cache\sub-719225.npz"
with open(p3, "rb") as f:
    r = c.post("/api/upload", files={"file": ("sub-719225.npz", f, "application/octet-stream")},
               data={"subject": "sub-719225", "kind": "3D"})
print("upload3d", r.status_code, r.json())
cid3 = r.json()["id"]

# 提交分割
r = c.post("/api/segment", data={"ids": json.dumps([cid2, cid3]),
                                 "model_key": "2d_bea5", "threshold": 0.5})
print("segment", r.status_code, r.json())

for i in range(90):
    time.sleep(1)
    s2 = c.get(f"/api/cases/{cid2}").json()
    s3 = c.get(f"/api/cases/{cid3}").json()
    if i % 5 == 0:
        print("progress", s2["status"], s2["progress"], "|", s3["status"], s3["progress"], flush=True)
    if s2["status"] in ("segmented", "error") and s3["status"] in ("segmented", "error"):
        break

print("2D final:", s2["status"], s2.get("model_name"), s2.get("error"))
print("2D metrics:", json.dumps(s2.get("metrics"), ensure_ascii=False)[:400])
print("3D final:", s3["status"], s3.get("model_name"), s3.get("error"))
print("3D metrics:", json.dumps(s3.get("metrics"), ensure_ascii=False)[:600])

for cid in (cid2, cid3):
    cc = c.get(f"/api/cases/{cid}").json()
    for k in ("overlay_png", "triplanar_png", "render_png", "rotation_gif", "report_pdf", "report_html", "result_nifti"):
        p = cc.get(k)
        if p:
            rr = c.get("/api/file", params={"path": p})
            print(f"file {cid} {k}", rr.status_code, len(rr.content))
assert s2["status"] == "segmented" and s3["status"] == "segmented"
print("E2E OK")
