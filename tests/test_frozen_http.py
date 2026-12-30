"""对已启动的打包版程序做真实 HTTP 端到端验证。"""
import json
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8765"
P2 = Path(r"D:\Grade two master\minipaper\Attention u-net\datasets\MDD\files\test\both\original\sub-718318_ACPC_130.jpg")
P3 = Path(r"D:\Grade two master\minipaper\3D RAB-UNet\data\cache\sub-719225.npz")

with httpx.Client(base_url=BASE, timeout=60.0) as c:
    print("health", c.get("/api/health").json(), flush=True)
    r = c.post("/api/login", data={"username": "admin", "password": "123456"})
    print("login", r.status_code, r.json(), flush=True)
    assert r.json()["ok"]

    ids = {}
    for p, kind in ((P2, "2D"), (P3, "3D")):
        with p.open("rb") as f:
            r = c.post("/api/upload", files={"file": (p.name, f, "application/octet-stream")},
                       data={"subject": p.stem[:12], "kind": kind})
        print("upload", kind, r.status_code, r.json(), flush=True)
        ids[kind] = r.json()["id"]

    r = c.post("/api/segment", data={"ids": json.dumps(list(ids.values())),
                                     "model_key": "2d_bea5", "threshold": "0.5"})
    print("segment", r.status_code, r.json(), flush=True)
    assert r.json()["ok"]

    final = {}
    for i in range(180):
        time.sleep(1)
        final = {k: c.get(f"/api/cases/{cid}").json() for k, cid in ids.items()}
        if i % 10 == 0:
            print("progress", {k: (v["status"], v["progress"]) for k, v in final.items()}, flush=True)
        if all(v["status"] in ("segmented", "error") for v in final.values()):
            break

    for k, v in final.items():
        print(k, "final:", v["status"], v.get("model_name"), v.get("error"), flush=True)
        print(k, "metrics:", json.dumps(v.get("metrics"), ensure_ascii=False)[:300], flush=True)
        n_files = 0
        for field in ("result_mask", "result_nifti", "overlay_png", "triplanar_png",
                      "render_png", "report_pdf", "report_html"):
            p = v.get(field)
            if p:
                rr = c.get("/api/file", params={"path": p})
                if rr.status_code == 200 and len(rr.content) > 0:
                    n_files += 1
        print(k, "downloadable files:", n_files, flush=True)
        assert v["status"] == "segmented", v.get("error")
        assert n_files >= 3
print("FROZEN E2E OK")
