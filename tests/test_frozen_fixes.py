"""对修复版冻结程序做 HTTP 端到端验证。"""
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np
from PIL import Image
from skimage import measure

BASE = "http://127.0.0.1:" + (sys.argv[1] if len(sys.argv) > 1 else "8766")
P2 = Path(r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_002_S_0295_13722_ACPC_073.jpg")
P3 = Path(r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-718211.nii.gz")

with httpx.Client(base_url=BASE, timeout=90.0) as c:
    print("health", c.get("/api/health").json(), flush=True)
    print("models", c.get("/api/models").json()["2D"][0], flush=True)
    c.post("/api/login", data={"username": "admin", "password": "123456"})
    ids = {}
    for p, kind in ((P2, "2D"), (P3, "3D")):
        with p.open("rb") as f:
            r = c.post("/api/upload", files={"file": (p.name, f, "application/octet-stream")},
                       data={"subject": p.stem[:12], "kind": kind})
        ids[kind] = r.json()["id"]
        print("upload", kind, r.status_code, ids[kind], flush=True)
    r = c.post("/api/segment", data={"ids": json.dumps(list(ids.values())),
                                     "model_key": "2d_bilateral"})
    print("segment", r.status_code, r.json(), flush=True)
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
    p = cc2["result_mask"]
    rr = c.get("/api/file", params={"path": p})
    # 前端保存的掩膜是 0/255 PNG
    mask = np.array(Image.open(__import__("io").BytesIO(rr.content))) > 127
    comp = sorted([int(x.area) for x in measure.regionprops(measure.label(mask)) if x.area > 20], reverse=True)
    print("2D components", comp, flush=True)
    assert len(comp) >= 2

    cid = ids["3D"]
    info = c.get(f"/api/cases/{cid}/viewer").json()
    fr = c.get(f"/api/cases/{cid}/view", params={"angle": 6})
    sl = c.get(f"/api/cases/{cid}/slice", params={"axis": 1, "index": info["shape"][1] // 2})
    print("viewer", info["count"], "frame", fr.status_code, "slice", sl.status_code, flush=True)
    assert info["count"] >= 24 and fr.status_code == 200 and sl.status_code == 200
print("FROZEN FIXES OK")
