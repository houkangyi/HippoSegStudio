# 从实际运行的 v1.2 安装版截取论文配图（无头 Chrome + CDP）
import base64
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cdp_ask_test import WS  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9225
BASE = "http://127.0.0.1:8777"
UDD = os.path.join(os.environ.get("TEMP", "."), "hipseg_audit_shots")
OUT = os.path.join(HERE, "audit_shots")
os.makedirs(OUT, exist_ok=True)


def main():
    if os.path.isdir(UDD):
        shutil.rmtree(UDD, ignore_errors=True)
    proc = subprocess.Popen([
        CHROME, "--headless=new", f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
        f"--user-data-dir={UDD}", "--window-size=1440,1100", "--no-first-run",
        "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--disable-gpu", BASE + "/",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        target = None
        for _ in range(50):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=2).read())
                for t in tabs:
                    if t.get("type") == "page" and "8777" in t.get("url", ""):
                        target = t
                        break
                if target:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if not target:
            raise RuntimeError("no chrome target")
        ws = WS("127.0.0.1", PORT, target["webSocketDebuggerUrl"].split(f"127.0.0.1:{PORT}", 1)[1])
        mid = [0]

        def cmd(method, params=None):
            mid[0] += 1
            cid = mid[0]
            ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == cid:
                    if "error" in msg:
                        raise RuntimeError(f"{method}: {msg['error']}")
                    return msg.get("result", {})

        def ev(expr):
            r = cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
            if "exceptionDetails" in r:
                raise RuntimeError("JS: " + json.dumps(r["exceptionDetails"], ensure_ascii=False)[:300])
            return r.get("result", {}).get("value")

        def shot(name, full=False, height=None):
            if height:
                cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": height,
                                                           "deviceScaleFactor": 1, "mobile": False})
                time.sleep(0.5)
            params = {"format": "png"}
            if full:
                lm = cmd("Page.getLayoutMetrics")
                cs = lm.get("cssContentSize") or lm.get("contentSize")
                params["captureBeyondViewport"] = True
                params["clip"] = {"x": 0, "y": 0, "width": cs["width"],
                                  "height": min(cs["height"], 2400), "scale": 1}
            data = cmd("Page.captureScreenshot", params)["data"]
            p = os.path.join(OUT, name)
            open(p, "wb").write(base64.b64decode(data))
            print("SHOT", p, os.path.getsize(p) // 1024, "KB")

        def click_nav(page):
            ev(f"document.querySelector('.nav-item[data-page=\"{page}\"]').click()")

        cmd("Page.enable")
        cmd("Runtime.enable")
        cmd("DOM.enable")
        time.sleep(1.5)
        print("title:", ev("document.title"))
        ev("document.getElementById('loginUser').value='admin';document.getElementById('loginPass').value='123456';doLogin();")
        time.sleep(2.0)
        print("app display:", ev("getComputedStyle(document.getElementById('app')).display"))

        # 1) 影像导入页：真实选择本地文件，触发预览
        img_path = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI\test\img\ADNI_003_S_0908_54988_ACPC_071.jpg"
        doc = cmd("DOM.getDocument", {"depth": 1})
        node = cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#fileInput"})
        cmd("DOM.setFileInputFiles", {"nodeId": node["nodeId"], "files": [img_path]})
        time.sleep(0.8)
        if not ev("selectedFile && selectedFile.name"):
            ev("document.getElementById('fileInput').dispatchEvent(new Event('change',{bubbles:true}))")
            time.sleep(0.8)
        print("selected file:", ev("selectedFile && selectedFile.name"))
        ev("document.getElementById('upSubject').value='sub-DEMO'; document.getElementById('upNote').value='MDD 基线（示例）';")
        time.sleep(0.4)
        shot("fig6_import.png", height=1000)

        # 2) 分割页：未分割列表（含 checkbox 与模型下拉框）
        click_nav("segment")
        time.sleep(1.2)
        print("unseg rows:", ev("document.querySelectorAll('#segBody .caseChk').length"))
        # 勾选第一行以展示勾选状态
        ev("(()=>{const c=document.querySelector('#segBody .caseChk'); if(c){c.click();}})()")
        time.sleep(0.5)
        shot("fig7_segment.png", height=900)

        # 3) 结果页 2D
        click_nav("result")
        time.sleep(1.2)
        ev("(()=>{const s=document.getElementById('resultCase'); s.value='1'; s.onchange();})()")
        time.sleep(1.0)
        shot("fig8a_result_2d.png", height=900)

        # 4) 结果页 3D（等待 WebGL 模型与三视图切片加载）
        ev("(()=>{const s=document.getElementById('resultCase'); s.value='2'; s.onchange();})()")
        time.sleep(8.0)
        print("3d result loaded, slice values:", ev("[0,1,2].map(a=>document.getElementById('sliceVal'+a)?.textContent)"))
        shot("fig8b_result_3d.png", height=1280)

        # 5) 量化分析页
        click_nav("analysis")
        time.sleep(1.2)
        ev("(()=>{const s=document.getElementById('analysisCase'); s.value='2'; s.onchange();})()")
        time.sleep(1.0)
        shot("fig9_analysis.png", height=1000)

        # 6) 抑郁智问页：选择三维病例并点击推荐问题
        click_nav("ask")
        time.sleep(1.5)
        ev("(()=>{const s=document.getElementById('askCase'); s.value='2'; s.onchange();})()")
        time.sleep(1.5)
        ev("(()=>{const cs=[...document.querySelectorAll('.suggest-chip')]; const c=cs.find(x=>x.textContent.includes('萎缩')); if(c)c.click();})()")
        time.sleep(2.0)
        print("ask msgs:", ev("document.querySelectorAll('#askMessages .msg').length"))
        print("ask answer head:", (ev("document.querySelector('#askMessages .msg:last-child .bubble')?.innerText") or "")[:120].replace("\n", " / "))
        shot("fig10a_ask.png", height=1250)

        # 7) 独立三维交互视图（整页）
        ev("location.href='/static/viewer3d.html?mesh='+encodeURIComponent('/api/cases/2/mesh')")
        time.sleep(7.0)
        print("viewer loading hidden:", ev("document.getElementById('loading')?.style.display"))
        shot("fig8c_viewer3d.png", height=760)

        # 8) 返回系统并截取 HTML 报告页面（报告示例；注意检查图片）
        ev("history.back()")
        time.sleep(1.5)
        # 打开 PDF 报告（浏览器 PDF 查看器）尝试截图
        pdf_url = BASE + "/api/file?path=" + urllib.request.quote(
            r"D:\Grade two master\hipseg-system\tests\install_test7\HippoSegStudio\user_data\results\2\report.pdf")
        ev(f"location.href={json.dumps(pdf_url)}")
        time.sleep(3.0)
        shot("fig10b_report_pdf.png", height=900)
    finally:
        proc.terminate()
        time.sleep(0.5)
        try:
            proc.kill()
        except Exception:
            pass


if __name__ == "__main__":
    main()
