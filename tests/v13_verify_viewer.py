# -*- coding: utf-8 -*-
"""v1.3 查看器交互与性能自动化验证（CDP + 无头 Chrome）"""
import os, sys, time, json, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13_cdp import CDP

BASE = "http://127.0.0.1:8781"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "v13_shots")
os.makedirs(OUT, exist_ok=True)
CASE = sys.argv[1] if len(sys.argv) > 1 else "2"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9341
results = []

def rec(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


SLICE_READY = """(()=>{const v=window.__hipsegViewer; if(!v) return false;
  return ['axial','coronal','sagittal'].every(p=>{const w=v.views[p]; return w.baseImg && w.maskImg && w.curIdx===v.state.idx[p] && w.transform && w.busy===false;});})()"""
def shoot(name, wait=0.5):
    try: c.wait_for(SLICE_READY, timeout=40)
    except Exception: pass
    time.sleep(wait)
    c.shot(os.path.join(OUT, name))

def mouse_click(c, x, y):
    c.cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
    time.sleep(0.06)
    c.cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})

c = CDP(BASE, port=PORT, width=1500, height=940)
try:
    url = BASE + "/static/viewer3d.html?case=" + CASE + "&mesh=" + urllib.parse.quote(f"/api/cases/{CASE}/mesh")
    t0 = time.time()
    c.goto(url, 1.2)
    ok = c.wait_for("!!(window.__hipsegViewer && window.__hipsegViewer.ready)", timeout=180)
    t_ready = time.time() - t0
    rec("查看器就绪(含网格加载)", ok, f"{t_ready:.1f}s (本机高负载/软件渲染下波动)")
    c.wait_for(SLICE_READY, timeout=60)
    time.sleep(0.6)
    errs = c.ev("window.__errors")
    rec("页面无 JS 错误", len(errs) == 0, errs)

    st = c.ev("""(()=>{const v=window.__hipsegViewer,s=v.state;
      return {shape:s.shape, idx:s.idx, mode:s.mode, brainOp:s.brainOpacity, maskOp:s.maskOpacity,
              show:{brain:s.showBrain,left:s.showLeft,right:s.showRight,head:s.showHead,mask:s.showMask,cross:s.showCross},
              focus:s.focus, sideFocus:s.sideFocus,
              verts:Object.fromEntries(Object.entries(v.meshes).map(([k,m])=>[k, m? m.geometry.attributes.position.count:0])),
              faces:Object.fromEntries(Object.entries(v.meshes).map(([k,m])=>[k, m? (m.geometry.index? m.geometry.index.count/3:0):0])),
              matOp:{brain:v.mats.brain.opacity, head:v.mats.head.opacity, leftBrain:v.meshes.brain.visible, headVis:v.meshes.head.visible},
              badge:document.getElementById('meshBadge').textContent,
              stats:document.getElementById('meshStats').innerText,
              note:document.getElementById('meshNote').textContent,
              metrics:{L:document.getElementById('volLeft').innerText,R:document.getElementById('volRight').innerText,
                tot:document.getElementById('volTotal').textContent, ratio:document.getElementById('ratioLR').textContent,
                asym:document.getElementById('asymIdx').textContent, sp:document.getElementById('spacingTxt').textContent,
                voxL:document.getElementById('voxLeft').textContent, voxR:document.getElementById('voxRight').textContent,
                areaL:document.getElementById('areaLeft').textContent, areaR:document.getElementById('areaRight').textContent}};})()""")
    print("STATE:", json.dumps(st, ensure_ascii=False))
    rec("默认模式为半透明且默认隐藏头皮外壳", st["mode"] == "semi" and st["show"]["head"] is False and abs(st["brainOp"] - 0.42) < 0.001)
    rec("三视图焦点层为海马峰值层", st["idx"] == {"sagittal": st["focus"][0], "coronal": st["focus"][1], "axial": st["focus"][2]}, st["idx"])
    rec("指标面板数值正确", st["metrics"]["L"].startswith("4.339") and st["metrics"]["R"].startswith("4.404")
        and st["metrics"]["tot"].startswith("8.7434") and st["metrics"]["asym"].startswith("0.0074"), st["metrics"])
    rec("面数符合预算(脑≤100k, 海马≤10k)", st["faces"]["brain"] <= 100000 and st["faces"]["hipp_left"] <= 10000
        and st["faces"]["hipp_right"] <= 10000, st["faces"])
    rec("头皮外壳默认不可见", st["matOp"]["headVis"] is False)
    shoot("v13_viewer_semi.png")

    # --- 模式切换 ---
    c.ev("document.querySelector('#modeSeg button[data-mode=\"full\"]').click()"); time.sleep(0.5)
    m = c.ev("(()=>{const v=window.__hipsegViewer,s=v.state;return {mode:s.mode,op:v.mats.brain.opacity,tr:v.mats.brain.transparent,dw:v.mats.brain.depthWrite,opaqueSync:document.getElementById('brainAlphaVal').textContent}})()")
    rec("完整大脑模式(opaque)", m["mode"] == "full" and m["op"] == 1.0 and m["tr"] is False and m["dw"] is True, m)
    shoot("v13_viewer_full.png")

    cam_before = c.ev("(()=>{const v=window.__hipsegViewer;return [v.camera.position.x-v.viewCenter.x,v.camera.position.y-v.viewCenter.y,v.camera.position.z-v.viewCenter.z]})()")
    c.ev("document.querySelector('#modeSeg button[data-mode=\"hipp\"]').click()"); time.sleep(0.5)
    h = c.ev("(()=>{const v=window.__hipsegViewer,s=v.state;const p=v.camera.position;const d=new THREE.Vector3().subVectors(p,v.controls.target).normalize();return {mode:s.mode,showBrain:s.showBrain,brainVis:v.meshes.brain.visible,leftVis:v.meshes.hipp_left.visible,rightVis:v.meshes.hipp_right.visible,dir:[d.x,d.y,d.z].map(x=>+x.toFixed(3)),dist:+p.distanceTo(v.controls.target).toFixed(3),radius:+v.viewRadius.toFixed(3)}})()")
    import math
    def norm(v):
        n = math.sqrt(sum(x*x for x in v)); return [x/n for x in v]
    cam_b = norm(cam_before)
    d_ok = sum(a*b for a, b in zip(cam_b, h["dir"])) > 0.98
    rec("双侧海马独立模式", h["mode"] == "hipp" and h["brainVis"] is False and h["leftVis"] and h["rightVis"], h)
    rec("海马模式保持当前观察方向并拉近", d_ok and h["dist"] < 3.4, {"cos": round(sum(a*b for a, b in zip(cam_b, h["dir"])), 4), "dist": h["dist"]})
    shoot("v13_viewer_hipp.png")

    c.ev("document.querySelector('#modeSeg button[data-mode=\"semi\"]').click()"); time.sleep(0.5)
    s2 = c.ev("(()=>{const v=window.__hipsegViewer,s=v.state;return {mode:s.mode,op:s.brainOpacity,brainVis:v.meshes.brain.visible,matOp:v.mats.brain.opacity}})()")
    rec("切回半透明模式", s2["mode"] == "semi" and abs(s2["op"] - 0.42) < 0.001 and s2["brainVis"], s2)

    # --- 透明度滑块 ---
    c.ev("(()=>{const el=document.getElementById('brainAlpha'); el.value=70; el.dispatchEvent(new Event('input',{bubbles:true}));})()"); time.sleep(0.4)
    sl = c.ev("(()=>{const v=window.__hipsegViewer;return {op:v.mats.brain.opacity,tr:v.mats.brain.transparent,txt:document.getElementById('brainAlphaVal').textContent,mode:v.state.mode,on:[...document.querySelectorAll('#modeSeg button.on')].length}})()")
    rec("大脑透明度滑块→材质 opacity 更新并进入自定义模式", abs(sl["op"] - 0.70) < 0.002 and sl["tr"] is True and sl["txt"] == "70%" and sl["mode"] == "custom" and sl["on"] == 0, sl)
    shoot("v13_viewer_op70.png")
    c.ev("(()=>{const el=document.getElementById('brainAlpha'); el.value=42; el.dispatchEvent(new Event('input',{bubbles:true}));})()"); time.sleep(0.3)

    # --- 掩膜透明度 ---
    c.ev("(()=>{const el=document.getElementById('maskAlpha'); el.value=20; el.dispatchEvent(new Event('input',{bubbles:true}));})()"); time.sleep(0.3)
    mk = c.ev("(()=>{const v=window.__hipsegViewer;return {op:v.state.maskOpacity,txt:document.getElementById('maskAlphaVal').textContent}})()")
    rec("掩膜透明度滑块更新状态", abs(mk["op"] - 0.20) < 0.002 and mk["txt"] == "20%", mk)
    c.ev("(()=>{const el=document.getElementById('maskAlpha'); el.value=55; el.dispatchEvent(new Event('input',{bubbles:true}));})()"); time.sleep(0.2)

    # --- 显隐复选框 ---
    c.ev("(()=>{const el=document.getElementById('ckLeft'); el.checked=false; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    c.ev("(()=>{const el=document.getElementById('ckRight'); el.checked=false; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    ch = c.ev("(()=>{const v=window.__hipsegViewer;return {L:v.meshes.hipp_left.visible,R:v.meshes.hipp_right.visible}})()")
    rec("左右海马可独立隐藏", ch["L"] is False and ch["R"] is False, ch)
    c.ev("(()=>{const el=document.getElementById('ckLeft'); el.checked=true; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    c.ev("(()=>{const el=document.getElementById('ckRight'); el.checked=true; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.3)
    ch2 = c.ev("(()=>{const v=window.__hipsegViewer;return {L:v.meshes.hipp_left.visible,R:v.meshes.hipp_right.visible}})()")
    rec("左右海马可独立恢复显示", ch2["L"] and ch2["R"], ch2)
    c.ev("(()=>{const el=document.getElementById('ckHead'); el.checked=true; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.4)
    hd = c.ev("(()=>{const v=window.__hipsegViewer;return {vis:v.meshes.head.visible,op:v.mats.head.opacity}})()")
    rec("头皮外壳开关可用", hd["vis"] is True and hd["op"] < 0.2, hd)
    c.ev("(()=>{const el=document.getElementById('ckHead'); el.checked=false; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    c.ev("(()=>{const el=document.getElementById('ckOverlay'); el.checked=false; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    ov = c.ev("window.__hipsegViewer.state.showMask")
    c.ev("(()=>{const el=document.getElementById('ckOverlay'); el.checked=true; el.dispatchEvent(new Event('change',{bubbles:true}));})()"); time.sleep(0.2)
    rec("掩膜叠加开关可用", ov is False and c.ev("window.__hipsegViewer.state.showMask") is True)

    # --- 标准视角 ---
    expect = {"anterior": [0, 0, 1], "posterior": [0, 0, -1], "left": [1, 0, 0], "right": [-1, 0, 0], "superior": [0, 1, 0]}
    vok = True
    for name, exp in expect.items():
        c.ev(f"document.querySelector('#viewBtns button[data-view=\"{name}\"]').click()"); time.sleep(0.35)
        d = c.ev("(()=>{const v=window.__hipsegViewer;const p=v.camera.position,t=v.controls.target;const x=p.x-t.x,y=p.y-t.y,z=p.z-t.z;const n=Math.hypot(x,y,z);return [x/n,y/n,z/n].map(a=>+a.toFixed(2))})()")
        good = all(abs(a - b) < 0.02 for a, b in zip(d, exp))
        vok = vok and good
        print("  view", name, d, "OK" if good else "BAD")
    rec("前/后/左/右/俯视标准视角方向正确", vok)
    shoot("v13_viewer_superior.png")
    c.ev("document.querySelector('#viewBtns button[data-view=\"reset\"]').click()"); time.sleep(0.4)
    d = c.ev("(()=>{const v=window.__hipsegViewer;const p=v.camera.position,t=v.controls.target;const x=p.x-t.x,y=p.y-t.y,z=p.z-t.z;const n=Math.hypot(x,y,z);return [x/n,y/n,z/n].map(a=>+a.toFixed(2))})()")
    rec("复位到默认斜位视角", d[0] > 0.3 and d[1] > 0.15 and d[2] > 0.7, d)

    # --- 自动旋转 ---
    c.ev("document.getElementById('rotBtn').click()"); time.sleep(0.6)
    rot = c.ev("(()=>{const b=document.getElementById('rotBtn');return {on:b.classList.contains('on'),txt:b.textContent,auto:window.__hipsegViewer.controls.autoRotate}})()")
    pos1 = c.ev("[window.__hipsegViewer.camera.position.x,window.__hipsegViewer.camera.position.z]")
    time.sleep(0.8)
    pos2 = c.ev("[window.__hipsegViewer.camera.position.x,window.__hipsegViewer.camera.position.z]")
    moved = abs(pos1[0]-pos2[0]) + abs(pos1[1]-pos2[1]) > 0.01
    rec("自动旋转按钮生效并持续旋转", rot["on"] and rot["auto"] and moved, {"btn": rot, "delta": [round(pos2[0]-pos1[0],3), round(pos2[1]-pos1[1],3)]})
    c.ev("document.getElementById('rotBtn').click()"); time.sleep(0.3)
    rot2 = c.ev("window.__hipsegViewer.state.autoRotate")
    rec("自动旋转可停止", rot2 is False)

    # --- 三视图点击联动 ---
    c.ev("document.querySelector('#viewBtns button[data-view=\"reset\"]').click()"); time.sleep(0.3)
    idx0 = c.ev("JSON.parse(JSON.stringify(window.__hipsegViewer.state.idx))")
    rect = c.ev("(()=>{const r=document.getElementById('cvAxial').getBoundingClientRect();return {x:r.left,y:r.top,w:r.width,h:r.height}})()")
    mouse_click(c, rect["x"] + rect["w"] * 0.42, rect["y"] + rect["h"] * 0.38)
    time.sleep(1.2)
    idx1 = c.ev("JSON.parse(JSON.stringify(window.__hipsegViewer.state.idx))")
    coord = c.ev("document.getElementById('coordTxt').textContent")
    rec("点击轴状位图像更新矢状/冠状层面并联动其他视图", idx1["sagittal"] != idx0["sagittal"] and idx1["coronal"] != idx0["coronal"] and idx1["axial"] == idx0["axial"],
        {"before": idx0, "after": idx1, "coord": coord})
    shoot("v13_viewer_crosshair.png", 0.8)
    # 滚轮切换轴向层
    r2 = c.ev("(()=>{const r=document.getElementById('cvSagittal').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2}})()")
    c.cmd("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": r2["x"], "y": r2["y"], "deltaX": 0, "deltaY": 120})
    time.sleep(0.8)
    idx2 = c.ev("JSON.parse(JSON.stringify(window.__hipsegViewer.state.idx))")
    rec("切片滚轮切换层面", idx2["sagittal"] != idx1["sagittal"], {"before": idx1["sagittal"], "after": idx2["sagittal"]})

    # --- 点击指标卡联动 ---
    c.ev("document.getElementById('mLeft').click()"); time.sleep(1.2)
    sf = c.ev("(()=>{const s=window.__hipsegViewer.state;return {sel:s.selected,idx:s.idx,sideFocus:s.sideFocus,cls:document.getElementById('mLeft').className,tag:document.getElementById('selTagTxt').textContent,emissive:window.__hipsegViewer.mats.hipp_left.emissive.getHexString(),rOp:window.__hipsegViewer.mats.hipp_right.opacity}})()")
    rec("点击左海马指标卡高亮结构并联动三视图", sf["sel"] == "left" and sf["idx"] == {"sagittal": sf["sideFocus"]["left"][0], "coronal": sf["sideFocus"]["left"][1], "axial": sf["sideFocus"]["left"][2]}
        and "active" in sf["cls"] and "左海马" in sf["tag"] and sf["rOp"] == 0.3, sf)
    shoot("v13_viewer_left_selected.png", 0.8)
    c.ev("document.getElementById('mRight').click()"); time.sleep(1.0)
    sr = c.ev("(()=>{const s=window.__hipsegViewer.state;return {sel:s.selected,cls:document.getElementById('mRight').className,tag:document.getElementById('selTagTxt').textContent,idx:s.idx}})()")
    rec("切换至右海马高亮", sr["sel"] == "right" and "active" in sr["cls"] and "右海马" in sr["tag"] and sr["idx"]["sagittal"] == c.ev("window.__hipsegViewer.state.sideFocus.right[0]"), sr)
    c.ev("document.getElementById('mRight').click()"); time.sleep(0.3)
    rec("再次点击取消高亮", c.ev("window.__hipsegViewer.state.selected") is None)

    # --- 三维视口点击拾取（投影左海马中心到屏幕坐标后派发鼠标事件）---
    c.ev("window.__hipsegViewer.setMode('semi')"); time.sleep(0.5)
    c.ev("document.querySelector('#viewBtns button[data-view=\"anterior\"]').click()"); time.sleep(0.5)
    # 将视野拉近并在海马位置取投影：直接对海马网格中心投影，观察射线是否命中左右海马
    proj = c.ev("""(()=>{const v=window.__hipsegViewer; const out={};
      const rc=new THREE.Raycaster(); const cv=v.views? null:null;
      const canvas=document.querySelector('#stage canvas'); const rect=canvas.getBoundingClientRect();
      for(const side of ['left','right']){
        const m=v.meshes['hipp_'+side]; if(!m) continue;
        m.geometry.computeBoundingSphere(); const c=m.geometry.boundingSphere.center.clone().project(v.camera);
        out[side]={x:rect.left+(c.x*0.5+0.5)*rect.width, y:rect.top+(-c.y*0.5+0.5)*rect.height, world:m.geometry.boundingSphere.center.toArray().map(a=>+a.toFixed(3))};
      } return out;})()""")
    print("projected:", proj)
    hit_side = None
    for side in ("left", "right"):
        p = proj.get(side)
        if not p: continue
        mouse_click(c, p["x"], p["y"])
        time.sleep(1.0)
        sel = c.ev("window.__hipsegViewer.state.selected")
        print("  click 3D at", side, "->", sel)
        if sel == side:
            hit_side = side; break
    # 若因遮挡未命中对应侧，只要命中了任一侧即证明 raycast 生效
    rec("三维视口点击海马体触发高亮(raycast)", hit_side is not None, {"hit": hit_side, "projected": {k:[round(v["x"]),round(v["y"])] for k,v in proj.items()}})
    c.ev("window.__hipsegViewer.selectSide(null)")

    # --- 渲染性能（无头软件渲染参考值）---
    c.ev("""(()=>{window.__perf={n:0,t0:performance.now(),done:false};
      function tick(){ window.__perf.n++; if(performance.now()-window.__perf.t0 < 2500) requestAnimationFrame(tick); else window.__perf.done=true; }
      requestAnimationFrame(tick); return true;})()""")
    try:
        c.wait_for("window.__perf && window.__perf.done", timeout=20)
    except Exception as e:
        print("perf wait:", e)
    perf = c.ev("""(()=>{const p=window.__perf||{n:0,t0:performance.now()}; const dt=(performance.now()-p.t0)/Math.max(1,p.n);
      return {frames:p.n, frame_ms:+dt.toFixed(1), fps:+(1000/dt).toFixed(1), gl: document.querySelector('#stage canvas')? 'ok':'none'};})()""")
    print("PERF:", perf)
    rec("渲染循环持续刷新", perf["fps"] > 5, perf)

    # 交互中采集任何异步错误
    time.sleep(0.5)
    errs = c.ev("window.__errors")
    rec("整个交互过程无 JS 异常", len(errs) == 0, errs)

finally:
    c.close()

print("\nSUMMARY:", sum(1 for r in results if r["ok"]), "/", len(results), "passed")
with open(os.path.join(HERE, "v13_verify_viewer.json"), "w", encoding="utf-8") as f:
    json.dump({"results": results, "state": st}, f, ensure_ascii=False, indent=1)
sys.exit(0 if all(r["ok"] for r in results) else 2)
