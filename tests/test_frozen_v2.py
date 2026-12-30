"""冻结版端到端：2D双侧 + 3D mesh + viewer静态资源（仅用标准库）。"""
import sys, time, json, os, urllib.request, urllib.parse, http.cookiejar

_p = sys.argv[1] if len(sys.argv) > 1 else "8768"
BASE = _p if _p.startswith("http") else f"http://127.0.0.1:{_p}"
cj = http.cookiejar.CookieJar()
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def get(path, params=None):
    url = BASE + path
    if params: url += "?" + urllib.parse.urlencode(params)
    return OP.open(url, timeout=30).read()
def post_form(path, data):
    body = urllib.parse.urlencode(data).encode()
    return OP.open(urllib.request.Request(BASE+path, data=body), timeout=30).read()
def upload(api_path, file_path, filename, field, kind):
    boundary = "----hipseg" + str(int(time.time()*1000))
    with open(file_path,"rb") as f: content = f.read()
    parts = []
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"kind\"\r\n\r\n{kind}\r\n".encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode())
    parts.append(content); parts.append(f"\r\n--{boundary}--\r\n".encode())
    body = b"".join(parts)
    req = urllib.request.Request(BASE+api_path, data=body,
          headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.loads(OP.open(req, timeout=60).read())

post_form("/api/login", {"username":"admin","password":"123456"})
ok = True
def chk(name, cond, extra=""):
    global ok
    print(("OK  " if cond else "FAIL"), name, extra); ok = ok and bool(cond)

for p in ["/static/viewer3d.html", "/static/vendor/three.min.js", "/static/vendor/OrbitControls.js"]:
    try:
        n = len(get(p)); chk("static "+p.split('/')[-1], n > 1000, str(n))
    except Exception as e:
        chk("static "+p, False, str(e))

p2 = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\train\img\ADNI_007_S_0101_9602_ACPC_084.jpg"
r = upload("/api/upload", p2, "ADNI_007.jpg", "file", "auto"); cid2 = r["id"]; print("2D id", cid2)
post_form("/api/segment", {"ids":json.dumps([cid2]), "model_key":"2d_bea5"})
for _ in range(120):
    st = json.loads(get(f"/api/cases/{cid2}"))
    if st["status"] in ("segmented","error"): break
    time.sleep(1)
chk("2D segmented", st["status"]=="segmented", st["status"])
chk("2D forced bilateral", st.get("model_key")=="2d_bilateral", str(st.get("model_key")))

p3 = r"D:\Grade two master\minipaper\3D RAB-UNet\data\raw\sub-718211.nii.gz"
r = upload("/api/upload", p3, "sub-718211.nii.gz", "file", "auto"); cid3 = r["id"]; print("3D id", cid3)
post_form("/api/segment", {"ids":json.dumps([cid3]), "model_key":"3d_rabunet"})
for _ in range(300):
    st3 = json.loads(get(f"/api/cases/{cid3}"))
    if st3["status"] in ("segmented","error"): break
    time.sleep(1)
chk("3D segmented", st3["status"]=="segmented", st3["status"]+" "+str(st3.get("error"))[:60])
chk("3D mesh_json", bool(st3.get("mesh_json")), str(st3.get("mesh_json")))
if st3.get("mesh_json"):
    n = len(get("/api/file", {"path":st3["mesh_json"]}))
    chk("mesh served", n > 100000, str(n))
print("\nRESULT:", "ALL PASS" if ok else "SOME FAILED")
