# -*- coding: utf-8 -*-
"""结果页截图：3D 病例（内嵌四窗口查看器）与 2D 病例（回归）"""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13_cdp import CDP

BASE = "http://127.0.0.1:8781"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "v13_shots")
os.makedirs(OUT, exist_ok=True)
cid = sys.argv[1] if len(sys.argv) > 1 else "2"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9371

SLICE_JS = """(()=>{const f=document.getElementById('meshFrame'); if(!f||!f.contentWindow) return false;
  const w=f.contentWindow; const v=w.__hipsegViewer; if(!v||!v.ready) return false;
  return ['axial','coronal','sagittal'].every(p=>{const q=v.views[p]; return q.baseImg && q.maskImg && q.curIdx===v.state.idx[p] && q.transform && !q.busy;});})()"""

c = CDP(BASE, port=PORT, width=1500, height=1080)
try:
    c.goto(BASE + "/", 2.2)
    c.ev("document.getElementById('loginUser').value='admin';document.getElementById('loginPass').value='123456';doLogin();")
    time.sleep(2.0)
    print("app display:", c.ev("getComputedStyle(document.getElementById('app')).display"))
    c.ev("document.querySelector('.nav-item[data-page=\"result\"]').click()")
    time.sleep(1.5)
    c.ev(f"(()=>{{const s=document.getElementById('resultCase'); s.value='{cid}'; s.onchange();}})()")
    # 等待结果区真正切换到目标病例（3D 呈现 meshFrame，2D 呈现二维叠加图卡片）
    c.wait_for(f"""(()=>{{const rc=document.getElementById('resultContent'); const f=document.getElementById('meshFrame');
      if (f && (f.getAttribute('src')||'').includes('case={cid}')) return true;
      if (!f && rc && rc.innerHTML.includes('二维分割叠加图')) return true; return false;}})()""", timeout=40)
    is3d = c.ev("(()=>{const f=document.getElementById('meshFrame'); return !!(f && (f.getAttribute('src')||'').includes('case='+'%s'));})()" % cid)
    if is3d:
        ok = c.wait_for(SLICE_JS, timeout=180)
        print("iframe ready+slices:", ok)
        time.sleep(0.8)
        print("frame state:", c.ev("""(()=>{const w=document.getElementById('meshFrame').contentWindow; const v=w.__hipsegViewer; return v?{shape:v.state.shape,idx:v.state.idx,mode:v.state.mode,brainOp:v.state.brainOpacity,errors:w.__errors}:null;})()"""))
        c.shot(os.path.join(OUT, f"v13_result_3d_case{cid}.png"))
        # 全页截图（包含完整 iframe 与后续卡片）
        c.ev("window.scrollTo(0,0)")
        lm = c.cmd("Page.getLayoutMetrics")
        cs = lm.get("cssContentSize") or lm.get("contentSize")
        print("page content size:", cs)
        c.shot(os.path.join(OUT, f"v13_result_3d_case{cid}_full.png"), full=True)
        # 点击 iframe 内左侧海马指标卡高亮
        c.ev("document.getElementById('meshFrame').contentWindow.document.getElementById('mLeft').click()")
        c.wait_for(SLICE_JS, timeout=60)
        time.sleep(0.8)
        print("after select:", c.ev("document.getElementById('meshFrame').contentWindow.__hipsegViewer.state.selected"))
        # 滚动到查看器区域再截视口
        c.ev("document.getElementById('meshFrame').scrollIntoView({block:'start'})")
        time.sleep(0.6)
        c.shot(os.path.join(OUT, f"v13_result_3d_case{cid}_left.png"))
    else:
        time.sleep(1.0)
        print("2D layout:", c.ev("({hasOverlay: !!document.querySelector('#resultBody img, .overlay-img'), title: (document.querySelector('#resultBody h3')||{}).textContent})"))
        c.shot(os.path.join(OUT, f"v13_result_2d_case{cid}.png"), full=True)
finally:
    c.close()
