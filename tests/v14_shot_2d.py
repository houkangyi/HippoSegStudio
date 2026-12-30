# -*- coding: utf-8 -*-
"""v1.4 结果页截图：对 MDD2 / MDD / ADNI 三个自动路由的 2D 病例逐个截图。"""
import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13_cdp import CDP

BASE = "http://127.0.0.1:8783"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "v14_shots")
os.makedirs(OUT, exist_ok=True)
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9391
ids = [int(x) for x in (sys.argv[2:] or ["1", "2", "3"])]

c = CDP(BASE, port=PORT, width=1440, height=1000)
try:
    c.goto(BASE + "/", 2.0)
    c.ev("document.getElementById('loginUser').value='admin';document.getElementById('loginPass').value='123456';doLogin();")
    time.sleep(2.0)
    c.ev("document.querySelector('.nav-item[data-page=\"result\"]').click()")
    time.sleep(1.5)
    for cid in ids:
        c.ev(f"(()=>{{const s=document.getElementById('resultCase'); s.value='{cid}'; s.onchange();}})()")
        c.wait_for(f"""(()=>{{const rc=document.getElementById('resultContent'); const f=document.getElementById('meshFrame');
          if (f && (f.getAttribute('src')||'').includes('case={cid}')) return true;
          const im=document.querySelector('#resultContent img'); const txt=rc?rc.innerText:'';
          return !f && txt.includes('二维分割叠加图') && !!im && im.complete && im.naturalWidth>0;}})()""", timeout=40)
        time.sleep(0.8)
        info = c.ev("""(()=>{const rc=document.getElementById('resultContent');
            const txt=rc?rc.innerText.replace(/\\s+/g,' ').slice(0,400):''; const im=document.querySelector('#resultContent img');
            return {txt:txt, img: im?{w:im.naturalWidth,h:im.naturalHeight,src:im.src.split('/').slice(-2).join('/')}:null};})()""")
        print(cid, json.dumps(info, ensure_ascii=False)[:500])
        c.ev("window.scrollTo(0,0)")
        c.shot(os.path.join(OUT, f"v14_result_2d_case{cid}.png"), full=True)
    print("errors", c.ev("window.__errors"))
finally:
    c.close()
