"""回归：双侧 2D、NIfTI 3D、交互视图接口。"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from skimage import measure

sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from fastapi.testclient import TestClient
from hipseg.web.app import app

P2 = Path(r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_002_S_0295_13722_ACPC_073.jpg")
P3 = Path(r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-718211.nii.gz")

c = TestClient(app)
c.post("/api/login", data={"username": "admin", "password": "123456"})
ids = {}
for p, kind in ((P2, "2D"), (P3, "3D")):
    with p.open("rb") as f:
        r = c.post("/api/upload", files={"file": (p.name, f, "application/octet-stream")},
                   data={"subject": p.stem[:12], "kind": kind})
    print("upload", kind, r.status_code, r.json())
    ids[kind] = r.json()["id"]

r = c.post("/api/segment", data={"ids": json.dumps(list(ids.values())), "model_key": "2d_bilateral"})
print("segment", r.status_code, r.json())
final = {}
for i in range(240):
    time.sleep(1)
    final = {k: c.get(f"/api/cases/{cid}").json() for k, cid in ids.items()}
    if i % 15 == 0:
        print("progress", {k: (v["status"], v["progress"]) for k, v in final.items()}, flush=True)
    if all(v["status"] in ("segmented", "error") for v in final.values()):
        break

for k, v in final.items():
    print(k, "final", v["status"], v.get("model_name"), v.get("error"), flush=True)
    assert v["status"] == "segmented", v.get("error")

cc2 = final["2D"]
mask = np.array(Image.open(cc2["result_mask"])) > 127
comp = sorted([int(r.area) for r in measure.regionprops(measure.label(mask)) if r.area > 20], reverse=True)
print("2D components", comp, "model", cc2["model_name"])
assert len(comp) >= 2, comp

cid3 = ids["3D"]
info = c.get(f"/api/cases/{cid3}/viewer").json()
print("viewer info", info, flush=True)
assert info["count"] >= 24
frame = c.get(f"/api/cases/{cid3}/view", params={"angle": 6})
sl = c.get(f"/api/cases/{cid3}/slice", params={"axis": 1, "index": info["shape"][1] // 2})
print("frame", frame.status_code, len(frame.content), "slice", sl.status_code, len(sl.content))
assert frame.status_code == 200 and sl.status_code == 200
print("FIXES E2E OK")
