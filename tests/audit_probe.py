# 技术核查用只读探针：测试已安装 v1.2 的真实 HTTP 行为与耗时（不修改系统源码/模型）
import io
import json
import os
import sys
import time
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
    r = op.open(B + path, timeout=timeout)
    data = r.read()
    return data, time.time() - t


def post(path, data, timeout=90, raw=False):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(B + path, data=body)
    t = time.time()
    try:
        r = op.open(req, timeout=timeout)
        b = r.read()
        return (b if raw else json.loads(b)), time.time() - t, r.status
    except urllib.error.HTTPError as e:
        b = e.read()
        return (b if raw else json.loads(b)), time.time() - t, e.code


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
h, dt = get("/api/health")
print("health:", json.loads(h), "ms", round(dt * 1000, 1))
models, _ = get("/api/models")
print("models:", json.dumps(json.loads(models), ensure_ascii=False))

cases = json.loads(get("/api/cases")[0])
print("cases:", [(c["id"], c["kind"], c["status"], c["name"], c["model_key"]) for c in cases])

# --- 切片耗时 ---
for ax in range(3):
    for idx in ([60, 100, 140, 180] if ax == 0 else [80, 100, 120]):
        try:
            _, dt = get(f"/api/cases/2/slice?axis={ax}&index={idx}")
            _, dt2 = get(f"/api/cases/2/slice?axis={ax}&index={idx}")
            print(f"slice axis={ax} idx={idx}: cold {dt*1000:.0f} ms, cached {dt2*1000:.0f} ms")
        except Exception as e:
            print("slice err", ax, idx, e)

# --- 3D 病例问答与数值一致性 ---
c2, _ = get("/api/cases/2")
c2 = json.loads(c2)
m = c2["metrics"]
lv = m["per_side"]["left"]["volume_ml"]
rv = m["per_side"]["right"]["volume_ml"]
tot = m["total_volume_ml"]
asy = m["asymmetry_index"]
ratio = m["left_right_ratio"]
print(f"METRICS2: left={lv} right={rv} total={tot} asym={asy} ratio={ratio} spacing={m['spacing_mm']}")
for q in ["这个患者两侧海马体萎缩程度如何？", "左右海马对称吗？哪一侧更小？", "这个分割结果可靠吗？",
          "结合抑郁障碍，给我的影像小结和随访建议", "为什么抑郁症会影响海马？"]:
    r, dt, st = post("/api/cases/2/chat", {"question": q, "history": "[]"})
    ans = r.get("answer", "")
    print(f"\nQ: {q} | {st} {dt*1000:.0f} ms | intent={r.get('intent')} | source={r.get('source')}")
    print(ans[:700].replace("\n", " / "))
    if q.startswith("这个患者两侧"):
        print("CHECK nums:", f"{lv:.2f}" in ans, f"{rv:.2f}" in ans, f"{asy*100:.1f}%" in ans or f"{asy:.4f}" in ans)

# 追问：历史上下文
r, dt, st = post("/api/cases/2/chat", {"question": "那右侧呢？",
                                        "history": json.dumps([{"role": "user", "content": "这个患者两侧海马体萎缩程度如何？"}], ensure_ascii=False)})
print("\nFOLLOWUP:", r.get("intent"), r.get("answer", "")[:160].replace("\n", " / "))

# --- 2D 病例问答 ---
c1 = json.loads(get("/api/cases/1")[0])
print("\nCASE1 metrics:", json.dumps(c1["metrics"], ensure_ascii=False))
for q in ["这个患者两侧海马体萎缩程度如何？", "左右海马对称吗？", "这个分割结果可靠吗？"]:
    r, dt, st = post("/api/cases/1/chat", {"question": q})
    print(f"2D Q: {q} | intent={r.get('intent')} | {dt*1000:.0f} ms\n  {r.get('answer','')[:420].replace(chr(10),' / ')}")

# --- 异常处理 ---
bad, dt, st = upload(__file__, "probe.txt", kind="auto")
print("\nbad upload txt:", st, bad)
resp, dt, st = get("/api/cases/999999")
print("missing case:", st)
r, dt, st = post("/api/cases/2/chat", {"question": ""})
print("empty question:", st, r)
r, dt, st = post("/api/segment", {"ids": "[999999]", "model_key": "2d_bilateral"})
print("segment missing id:", st, r)

# --- 外部 LLM 失败回退（临时配置后恢复） ---
saved, _, _ = post("/api/llm/config", {"enabled": "1", "base_url": "http://127.0.0.1:9/v1", "model": "audit-probe",
                                       "api_key": "sk-audit-probe-000000", "clear_key": "0"})
r, dt, st = post("/api/cases/2/chat", {"question": "这个患者两侧海马体萎缩程度如何？"}, timeout=120)
print("\nLLM fallback:", st, round(dt, 2), "s", r.get("mode"), r.get("intent"), "|", r.get("source", "")[:100])
pub = json.loads(get("/api/llm/config")[0])
print("llm config masked:", pub)
r, _, _ = post("/api/llm/test")
print("llm test unreachable:", r)
restored, _, _ = post("/api/llm/config", {"enabled": "0", "base_url": "https://api.deepseek.com/v1",
                                          "model": "deepseek-chat", "api_key": "", "clear_key": "1"})
print("llm restored:", restored)

# --- 报告/导出检查 ---
for key in ("report_html", "report_pdf", "mesh_json", "result_nifti"):
    p = c2.get(key)
    print("case2", key, bool(p and os.path.exists(p)), round(os.path.getsize(p)/1024/1024, 2) if p and os.path.exists(p) else None, "MB" if p else "")
html = open(c2["report_html"], encoding="utf-8").read()
import re
imgs = re.findall(r'src="([^"]+)"', html)
print("report html img refs:", imgs, "exist relative:", [os.path.exists(os.path.join(os.path.dirname(c2["report_html"]), x)) for x in imgs])

# --- 2D 新上传端到端分割计时（提交 2d_bea5，验证后台强制 2d_bilateral） ---
p2 = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_003_S_0908_54988_ACPC_071.jpg"
t0 = time.time()
up, st = upload(p2, "ADNI_003_S_0908_ACPC_071.jpg", subject="sub-DEMO", note="核查示例")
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
        time.sleep(0.5)
    print("2D done in", round(time.time() - t0, 2), "s status", last["status"] if last else None,
          "model_key", last["model_key"] if last else None, "model_name", last["model_name"] if last else None)
    if last and last["status"] == "segmented":
        arr = np.array(Image.open(last["result_mask"]).convert("L")) > 127
        lab = measure.label(arr)
        comps = sorted([int(p.area) for p in measure.regionprops(lab)], reverse=True)
        print("2D mask comps:", comps[:5], "fg", int(arr.sum()), "metrics", json.loads(get(f"/api/cases/{cid}")[0])["metrics"])

# 留一个未分割病例用于截图 UI
up2, st = upload(p2, "audit_demo_2d.jpg", kind="2D", subject="sub-DEMO", note="界面核查示例")
print("unsegmented demo:", st, up2)
