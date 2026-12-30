# 技术核查探针（续）：异常处理、LLM 回退、2D 新上传端到端计时
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar

import numpy as np
from PIL import Image
from skimage import measure

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8777"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(path, timeout=90):
    t = time.time()
    try:
        r = op.open(B + path, timeout=timeout)
        return r.read(), time.time() - t, r.status
    except urllib.error.HTTPError as e:
        return e.read(), time.time() - t, e.code


def post(path, data, timeout=90):
    body = urllib.parse.urlencode(data).encode()
    t = time.time()
    try:
        r = op.open(urllib.request.Request(B + path, data=body), timeout=timeout)
        return json.loads(r.read()), time.time() - t, r.status
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            body = json.loads(raw)
        except Exception:
            body = raw.decode("utf-8", "ignore")[:160]
        return body, time.time() - t, e.code


def upload(file_path, filename, kind="auto", subject="", note=""):
    boundary = "----hipseg" + str(int(time.time() * 1000))
    content = open(file_path, "rb").read()
    parts = []
    for k, v in (("subject", subject), ("note", note), ("kind", kind)):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                  "Content-Type: application/octet-stream\r\n\r\n").encode())
    parts.append(content)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    body = b"".join(parts)
    req = urllib.request.Request(B + "/api/upload", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        return json.loads(op.open(req, timeout=60).read()), 200
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code


print("login:", post("/api/login", {"username": "admin", "password": "123456"})[0])

bad, st = upload(__file__, "probe.txt", kind="auto")
print("bad upload txt:", st, bad)
r, dt, st = get("/api/cases/999999")
print("missing case:", st)
r, dt, st = post("/api/cases/2/chat", {"question": ""})
print("empty question:", st, r)
r, dt, st = post("/api/segment", {"ids": "[999999]", "model_key": "2d_bilateral"})
print("segment missing id:", st, r)
r, dt, st = post("/api/segment", {"ids": "not-json", "model_key": "2d_bilateral"})
print("segment bad ids:", st, r)
r, dt, st = get("/api/cases/999999")


# LLM 外部失败回退（临时配置后恢复）
saved, _, _ = post("/api/llm/config", {"enabled": "1", "base_url": "http://127.0.0.1:9/v1", "model": "audit-probe",
                                       "api_key": "sk-audit-probe-000000", "clear_key": "0"})
print("llm temp config:", saved)
r, dt, st = post("/api/cases/2/chat", {"question": "这个患者两侧海马体萎缩程度如何？"}, timeout=120)
print("LLM fallback:", st, round(dt, 2), "s", r.get("mode"), r.get("intent"), "|", r.get("source", "")[:120])
print("fallback text head:", r.get("answer", "")[:120].replace("\n", " / "))
pub = json.loads(get("/api/llm/config")[0])
print("llm config masked:", pub)
r, dt, st = post("/api/llm/test", {})
print("llm test unreachable:", round(dt, 2), r)
restored, _, _ = post("/api/llm/config", {"enabled": "0", "base_url": "https://api.deepseek.com/v1",
                                          "model": "deepseek-chat", "api_key": "", "clear_key": "1"})
print("llm restored:", restored)

# 报告/导出检查
c2 = json.loads(get("/api/cases/2")[0])
for key in ("report_html", "report_pdf", "mesh_json", "result_nifti"):
    p = c2.get(key)
    print("case2", key, bool(p and os.path.exists(p)),
          round(os.path.getsize(p) / 1024 / 1024, 2) if p and os.path.exists(p) else None, "MB" if p else "")
html = open(c2["report_html"], encoding="utf-8").read()
imgs = re.findall(r'src="([^"]+)"', html)
print("report html img refs:", imgs,
      "exist relative:", [os.path.exists(os.path.join(os.path.dirname(c2["report_html"]), x)) for x in imgs])

# 2D 新上传端到端分割计时（提交 2d_bea5，验证后台强制 2d_bilateral）
p2 = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_003_S_0908_54988_ACPC_071.jpg"
t0 = time.time()
up, st = upload(p2, "ADNI_003_S_0908_54988_ACPC_071.jpg", subject="sub-DEMO", note="核查示例")
print("\n2D upload:", st, up)
cid = up.get("id")
if cid:
    r, _, st = post("/api/segment", {"ids": json.dumps([cid]), "model_key": "2d_bea5"})
    print("2D enqueue:", r)
    last = None
    while time.time() - t0 < 90:
        cc = json.loads(get(f"/api/cases/{cid}")[0])
        if cc["status"] in ("segmented", "error"):
            last = cc
            break
        time.sleep(0.3)
    print("2D done in", round(time.time() - t0, 2), "s status", last["status"] if last else None,
          "model_key", last["model_key"] if last else None, "model_name", last["model_name"] if last else None)
    if last and last["status"] == "segmented":
        arr = np.array(Image.open(last["result_mask"]).convert("L")) > 127
        lab = measure.label(arr)
        comps = sorted([int(p.area) for p in measure.regionprops(lab)], reverse=True)
        print("2D mask comps:", comps[:5], "fg", int(arr.sum()), "metrics", last["metrics"])

# 3D 病例文件大小
print("mesh json MB:", round(os.path.getsize(c2["mesh_json"]) / 1024 / 1024, 2))
print("report pdf MB:", round(os.path.getsize(c2["report_pdf"]) / 1024 / 1024, 2))

# 留一个未分割病例用于截图 UI
up2, st = upload(p2, "audit_demo_2d.jpg", kind="2D", subject="sub-DEMO", note="界面核查示例")
print("unsegmented demo:", st, up2)
