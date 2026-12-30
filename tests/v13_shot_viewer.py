import os, sys, time, json, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13_cdp import CDP
BASE="http://127.0.0.1:8781"
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)), "v13_shots")
os.makedirs(OUT, exist_ok=True)

c=CDP(BASE, port=9333, width=1500, height=940)
try:
    url=BASE+"/static/viewer3d.html?case=2&mesh="+urllib.parse.quote('/api/cases/2/mesh')
    c.goto(url, 2.0)
    ok=c.wait_for("!!(window.__hipsegViewer && window.__hipsegViewer.ready)", timeout=40)
    print("ready:", ok)
    time.sleep(1.2)
    print("errors:", c.ev("window.__errors"))
    st=c.ev("""(()=>{const v=window.__hipsegViewer; if(!v) return null; const s=v.state; return {
       shape:s.shape, idx:s.idx, mode:s.mode, brainOp:s.brainOpacity,
       meshes:Object.fromEntries(Object.entries(v.meshes).map(([k,m])=>[k, m? m.geometry.attributes.position.count : 0])),
       cam:[v.camera.position.x,v.camera.position.y,v.camera.position.z].map(x=>+x.toFixed(2)),
       center:[v.viewCenter.x,v.viewCenter.y,v.viewCenter.z].map(x=>+x.toFixed(2)),
       radius:+v.viewRadius.toFixed(3)
    };})()""")
    print("default:", json.dumps(st, ensure_ascii=False))
    c.shot(os.path.join(OUT,"v13_viewer_semi.png"))

    # 完整大脑
    c.ev("document.querySelector('#modeSeg button[data-mode=\"full\"]').click()")
    time.sleep(0.8)
    print("full:", c.ev("(()=>{const s=window.__hipsegViewer.state; return {mode:s.mode, op:s.brainOpacity, showBrain:s.showBrain}})()"))
    c.shot(os.path.join(OUT,"v13_viewer_full.png"))

    # 双侧海马独立模式
    c.ev("document.querySelector('#modeSeg button[data-mode=\"hipp\"]').click()")
    time.sleep(0.9)
    print("hipp:", c.ev("(()=>{const s=window.__hipsegViewer.state; return {mode:s.mode, showBrain:s.showBrain, cam:[window.__hipsegViewer.camera.position.x,window.__hipsegViewer.camera.position.y,window.__hipsegViewer.camera.position.z].map(x=>+x.toFixed(2))}})()"))
    c.shot(os.path.join(OUT,"v13_viewer_hipp.png"))

    # 回到半透明，点击左海马指标卡高亮
    c.ev("document.querySelector('#modeSeg button[data-mode=\"semi\"]').click()")
    time.sleep(0.6)
    c.ev("document.getElementById('mLeft').click()")
    time.sleep(0.8)
    print("selected:", c.ev("(()=>{const s=window.__hipsegViewer.state; return {sel:s.selected, op:s.brainOpacity, active:document.getElementById('mLeft').className, tag:document.getElementById('selTagTxt').textContent}})()"))
    c.shot(os.path.join(OUT,"v13_viewer_left_selected.png"))

    # 前视、左视测试
    for vname in ("anterior","left","superior"):
        c.ev(f"document.querySelector('#viewBtns button[data-view=\"{vname}\"]').click()")
        time.sleep(0.4)
        print("view", vname, c.ev("(()=>{const v=window.__hipsegViewer; return [v.camera.position.x-v.viewCenter.x, v.camera.position.y-v.viewCenter.y, v.camera.position.z-v.viewCenter.z].map(x=>+x.toFixed(2))})()"))
    c.ev("document.querySelector('#viewBtns button[data-view=\"reset\"]').click()")
    time.sleep(0.4)
finally:
    c.close()
