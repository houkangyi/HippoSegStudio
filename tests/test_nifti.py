"""测试原始 NIfTI 上传→分割→NIfTI 导出全流程。"""
import sys, json, time
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from fastapi.testclient import TestClient
from hipseg.web.app import app
import nibabel as nib
import numpy as np

c = TestClient(app)
c.post("/api/login", data={"username": "admin", "password": "123456"})
p = r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-719225.nii.gz"
with open(p, "rb") as f:
    r = c.post("/api/upload", files={"file": ("sub-719225.nii.gz", f, "application/gzip")},
               data={"subject": "sub-719225", "kind": "3D"})
cid = r.json()["id"]; print("uploaded", cid, r.json())
c.post("/api/segment", data={"ids": json.dumps([cid]), "model_key": "3d_rabunet", "threshold": 0.5})
for i in range(90):
    time.sleep(1)
    cc = c.get(f"/api/cases/{cid}").json()
    if i % 5 == 0: print("progress", cc["status"], cc["progress"], flush=True)
    if cc["status"] in ("segmented", "error"): break
print("final", cc["status"], cc.get("error"))
m = cc.get("metrics") or {}
if m.get("per_side"):
    print("L vol ml", m["per_side"]["left"]["volume_ml"], "R vol ml", m["per_side"]["right"]["volume_ml"])
if cc.get("result_nifti"):
    im = nib.load(cc["result_nifti"])
    vals, cnt = np.unique(np.asanyarray(im.dataobj), return_counts=True)
    print("output NIfTI", im.shape, dict(zip(vals.tolist(), cnt.tolist())))
assert cc["status"] == "segmented"
print("NIFTI E2E OK")
