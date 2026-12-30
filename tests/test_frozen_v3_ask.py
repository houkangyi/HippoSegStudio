# 验证冻结/安装版的“抑郁智问”API 与静态页面
import io
import json
import sys
import urllib.parse
import urllib.request
import http.cookiejar

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8776"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(path):
    return op.open(B + path, timeout=60).read()


def post(path, data):
    body = urllib.parse.urlencode(data).encode()
    return op.open(urllib.request.Request(B + path, data=body), timeout=90).read()


ok = True


def chk(name, cond, extra=""):
    global ok
    print(("OK  " if cond else "FAIL"), name, extra)
    ok = ok and bool(cond)


post("/api/login", {"username": "admin", "password": "123456"})
h = json.loads(get("/api/health"))
print("health:", h)
chk("version 1.2.0", str(h.get("version", "")).startswith("1.2"), str(h.get("version")))

idx = get("/").decode("utf-8", errors="ignore")
chk("index nav ask", "data-page=\"ask\"" in idx and "抑郁脑影像智能问答" in idx)
appjs = get("/static/app.js").decode("utf-8", errors="ignore")
chk("app.js ask funcs", all(k in appjs for k in ("loadAskCase", "askSend", "loadLlmConfig", "saveLlmConfig")))
css = get("/static/style.css").decode("utf-8", errors="ignore")
chk("style chat classes", ".chat-box" in css and ".msg .bubble" in css)

cases = json.loads(get("/api/cases"))
seg = [c for c in cases if c["status"] == "segmented"]
chk("has segmented cases", len(seg) > 0, f"n={len(seg)}")

seen_kinds = set()
for c in seg[:6]:
    if c["kind"] in seen_kinds:
        continue
    seen_kinds.add(c["kind"])
    cid = c["id"]
    b = json.loads(get(f"/api/cases/{cid}/brief"))
    chk(f"brief {c['kind']} #{cid}", "brief" in b and len(b.get("suggestions", [])) >= 4 and b.get("mode") in ("local", "external_llm"))
    r = json.loads(post(f"/api/cases/{cid}/chat", {"question": "这个患者两侧海马体萎缩程度如何？", "history": "[]"}))
    chk(f"chat {c['kind']} #{cid}", r.get("ok") and r.get("answer") and r.get("intent") in ("atrophy",), f"intent={r.get('intent')} src={r.get('source','')[:24]}")
    ans = r.get("answer", "")
    if c["kind"] == "3D":
        chk(f"3D answer cites mL/z", ("mL" in ans) and ("z" in ans or "z=" in ans))
    else:
        chk(f"2D answer caveats", ("二维" in ans) and ("体积" in ans or "三维" in ans))
    r2 = json.loads(post(f"/api/cases/{cid}/chat", {"question": "左右海马对称吗？哪一侧更小？", "history": "[]"}))
    chk(f"asymmetry {c['kind']} #{cid}", r2.get("ok") and ("对称" in r2.get("answer", "")))
    r3 = json.loads(post(f"/api/cases/{cid}/chat", {"question": "这个分割结果可靠吗？", "history": "[]"}))
    chk(f"quality {c['kind']} #{cid}", r3.get("ok") and ("可信" in r3.get("answer", "") or "模型" in r3.get("answer", "")))
    if len(seen_kinds) >= 2:
        break

cfg = json.loads(get("/api/llm/config"))
chk("llm config get", "enabled" in cfg and "has_key" in cfg and "api_key" not in cfg)
saved = json.loads(post("/api/llm/config", {"enabled": "0", "base_url": "https://api.deepseek.com/v1",
                                            "model": "deepseek-chat", "api_key": "", "clear_key": "0"}))
chk("llm config save", saved.get("ok") and saved.get("enabled") is False)

print("RESULT:", "ALL PASS" if ok else "HAS FAIL")
