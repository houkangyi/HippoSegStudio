"""复现用户截图中的 sub-718211.nii.gz 分割失败。"""
import json
import sys
import time

sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from fastapi.testclient import TestClient
from hipseg.web.app import app
import nibabel as nib
import numpy as np

P = r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-718211.nii.gz"
im = nib.load(P)
a = np.asanyarray(im.dataobj)
print("input", im.shape, im.header.get_zooms()[:3], a.min(), a.max(), flush=True)

c = TestClient(app)
c.post("/api/login", data={"username": "admin", "password": "123456"})
with open(P, "rb") as f:
    r = c.post("/api/upload", files={"file": ("sub-718211.nii.gz", f, "application/gzip")},
               data={"subject": "sub-718211", "kind": "3D"})
cid = r.json()["id"]
print("uploaded", cid, r.json(), flush=True)
c.post("/api/segment", data={"ids": json.dumps([cid]), "model_key": "2d_bea5"})
for i in range(150):
    time.sleep(1)
    cc = c.get(f"/api/cases/{cid}").json()
    if i % 10 == 0:
        print("progress", cc["status"], cc["progress"], flush=True)
    if cc["status"] in ("segmented", "error"):
        break
print("final", cc["status"], cc.get("error"), flush=True)
if cc.get("metrics"):
    print("metrics", json.dumps(cc["metrics"], ensure_ascii=False)[:400], flush=True)
