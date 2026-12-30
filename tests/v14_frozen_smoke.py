# -*- coding: utf-8 -*-
"""v1.4 冻结版/安装版冒烟：上传 MDD2 / MDD / ADNI 三个 2D 切片，2d_auto 分割并核对模型与指标耗时。"""
import os, sys, time, json, glob, io
import requests
import numpy as np
from PIL import Image

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8782"
AU = r"D:\Grade two master\minipaper\Attention u-net"

s = requests.Session()
r = s.post(BASE + "/api/login", data={"username": "admin", "password": "123456"}, timeout=20)
print("login", r.status_code)
h = s.get(BASE + "/api/health", timeout=10).json()
print("health", h)

_od = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "original")
_ld = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "label")
mdd2 = None
for _f in sorted(glob.glob(os.path.join(_od, "sub-718216_ACPC_*.jpg"))):
    _lp = os.path.join(_ld, "sub-718216_B_" + _f[-7:-4] + ".jpg")
    if os.path.exists(_lp) and (np.array(Image.open(_lp).convert("L")) > 127).sum() > 150:
        mdd2 = _f
        break

files = [
    ("mdd2", mdd2, os.path.join(_ld, "sub-718216_B_" + mdd2[-7:-4] + ".jpg"), "2d_bea_final"),
    ("mdd", os.path.join(AU, "datasets", "MDD", "files", "test", "both", "original", "sub-718318_ACPC_148.jpg"),
     os.path.join(AU, "datasets", "MDD", "files", "test", "both", "label", "sub-718318_B_148.jpg"), "2d_bea5"),
    ("adni", os.path.join(AU, "data", "ADNI", "test", "img", "ADNI_002_S_0295_13722_ACPC_073.jpg"), None, "2d_bilateral"),
]

ids = {}
for tag, p, lab, expect in files:
    with open(p, "rb") as f:
        j = s.post(BASE + "/api/upload", files={"file": (os.path.basename(p), f, "image/jpeg")},
                   data={"subject": "v14_" + tag, "note": "v1.4 smoke", "kind": "2D"}, timeout=30).json()
    ids[tag] = (j["id"], expect, lab)
    print("upload", tag, j["id"], j["name"])

t0 = time.time()
q = s.post(BASE + "/api/segment", data={"ids": json.dumps([v[0] for v in ids.values()]), "model_key": "2d_auto"}, timeout=30)
print("segment", q.status_code, q.text)
deadline = time.time() + 240
while time.time() < deadline:
    cs = {c["id"]: c for c in s.get(BASE + "/api/cases", timeout=20).json()}
    if all(cs[i]["status"] in ("segmented", "error") for i, _, _ in ids.values()):
        break
    time.sleep(2)
dt = time.time() - t0
print(f"all done in {dt:.1f}s")

ok = True
for tag, (cid, expect, lab) in ids.items():
    c = s.get(f"{BASE}/api/cases/{cid}", timeout=20).json()
    area = int((c.get("metrics") or {}).get("area_px") or 0)
    good = c.get("status") == "segmented" and c.get("model_key") == expect and area > 0
    dice = None
    if lab and c.get("result_mask"):
        rr = s.get(BASE + "/api/file", params={"path": c["result_mask"]}, timeout=20)
        if rr.status_code == 200:
            m = np.array(Image.open(io.BytesIO(rr.content)).convert("L")) > 127
            g = np.array(Image.open(lab).convert("L")) > 127
            inter = int((m & g).sum()); den = int(m.sum() + g.sum())
            dice = round(2 * inter / den, 4) if den else 1.0
    good = good and (dice is None or dice > 0.75)
    print(f"[{tag}] status={c.get('status')} model_key={c.get('model_key')} expect={expect} area={area} dice={dice} -> {'PASS' if good else 'FAIL'}")
    ok = ok and good
print("SMOKE", "PASS" if ok and h.get("version") == "1.4.0" else "FAIL")
