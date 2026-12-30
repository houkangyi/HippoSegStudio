# -*- coding: utf-8 -*-
"""v1.4 端到端验证：上传 MDD2 / MDD / ADNI 切片，按 2d_auto 分割并核对模型与结果。"""
import os, sys, time, json
import requests
import numpy as np
from PIL import Image

BASE = "http://127.0.0.1:8783"
AU = r"D:\Grade two master\minipaper\Attention u-net"
ROOT = r"D:\Grade two master\hipseg-system"

s = requests.Session()
r = s.post(BASE + "/api/login", data={"username": "admin", "password": "123456"}, timeout=20)
print("login", r.status_code, r.text[:80])

# 选测试文件
import glob
_od = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "original")
_ld = os.path.join(AU, "data", "MDD2", "fold1", "files", "test", "both", "label")
mdd2 = None
for _f in sorted(glob.glob(os.path.join(_od, "sub-718216_ACPC_*.jpg"))):
    _lp = os.path.join(_ld, "sub-718216_B_" + _f[-7:-4] + ".jpg")
    if os.path.exists(_lp) and (np.array(Image.open(_lp).convert("L")) > 127).sum() > 150:
        mdd2 = _f; break
mdd = os.path.join(AU, "datasets", "MDD", "files", "test", "both", "original", "sub-718318_ACPC_148.jpg")
adni = os.path.join(AU, "data", "ADNI", "test", "img", "ADNI_002_S_0295_13722_ACPC_073.jpg")
files = [("mdd2", mdd2), ("mdd", mdd), ("adni", adni)]

ids = {}
for tag, p in files:
    with open(p, "rb") as f:
        r = s.post(BASE + "/api/upload", files={"file": (os.path.basename(p), f, "image/jpeg")},
                   data={"subject": tag, "note": "v1.4 test", "kind": "2D"}, timeout=30)
    j = r.json()
    ids[tag] = j["id"]
    print("upload", tag, os.path.basename(p), j)

# 手动上传的 148 对 ADNI 文件做一次 2d_auto 分割
q = s.post(BASE + "/api/segment", data={"ids": json.dumps(list(ids.values())), "model_key": "2d_auto"}, timeout=30)
print("segment", q.status_code, q.text)

deadline = time.time() + 180
while time.time() < deadline:
    cs = s.get(BASE + "/api/cases", timeout=20).json()
    st = {c["id"]: c["status"] for c in cs if c["id"] in ids.values()}
    if all(v in ("segmented", "error") for v in st.values()):
        break
    time.sleep(1.5)
print("status", st)
for tag, cid in ids.items():
    c = s.get(f"{BASE}/api/cases/{cid}", timeout=20).json()
    print(f"[{tag}] id={cid} status={c.get('status')} model_key={c.get('model_key')} model={c.get('model_name')} "
          f"metrics={json.dumps(c.get('metrics') or {}, ensure_ascii=False)[:240]}")
    rr = s.get(f"{BASE}/api/cases/{cid}/image", timeout=20)
    print("   image endpoint", rr.status_code, rr.headers.get("content-type"))
print("IDS=" + json.dumps(ids))
