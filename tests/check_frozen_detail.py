import sys, io, json, time, urllib.request, urllib.parse, http.cookiejar
import numpy as np
from PIL import Image
from skimage import measure

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8773"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def post(path, data):
    body = urllib.parse.urlencode(data).encode()
    return op.open(urllib.request.Request(B + path, data=body), timeout=30).read()

def get(path):
    return op.open(B + path, timeout=60).read()

post("/api/login", {"username": "admin", "password": "123456"})
m = json.loads(get("/api/models"))
print("models:", [(x.get("key"), x.get("name")) for g in m for x in (m[g] if isinstance(g, list) else [])] if isinstance(m, dict) else m)

c1 = json.loads(get("/api/cases/1"))
print("case1:", c1.get("model_name"), c1.get("kind"), c1.get("status"))
mask = get("/api/file?path=" + urllib.parse.quote(c1["result_mask"]))
arr = np.array(Image.open(io.BytesIO(mask)).convert("L")) > 127
lab = measure.label(arr)
print("2D mask comps:", sorted([int(p.area) for p in measure.regionprops(lab)], reverse=True)[:5], "fg", int(arr.sum()))

ts = []
for i in range(3):
    t = time.time()
    r = get(f"/api/cases/2/slice?axis=0&index={60 + i * 20}")
    ts.append(round(time.time() - t, 3))
t = time.time()
get("/api/cases/2/slice?axis=0&index=60")
ts.append(round(time.time() - t, 3))
print("slice timings (3 cold + 1 cached):", ts)

mj = json.loads(get("/api/cases/2/mesh"))
parts = {}
for k, v in mj.items():
    if isinstance(v, dict) and "v" in v:
        parts[k] = (len(v["v"]), v.get("q"))
print("mesh v:", mj.get("v"), "parts:", parts)
c2 = json.loads(get("/api/cases/2"))
met = c2.get("metrics") or {}
print("3D metrics:", met.get("dimension"), "ratio", met.get("left_right_ratio"),
      "left_ml", (met.get("per_side") or {}).get("left", {}).get("volume_ml"),
      "right_ml", (met.get("per_side") or {}).get("right", {}).get("volume_ml"))
