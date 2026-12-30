# 轻量 CDP 封装（复用 cdp_ask_test.WS）
import base64, json, os, shutil, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cdp_ask_test import WS

CHROME = r"C:/Program Files/Google/Chrome/Application/chrome.exe"

class CDP:
    def __init__(self, base, port=9333, width=1500, height=940, udd=None):
        self.base=base; self.port=port; self.width=width; self.height=height
        self.udd=udd or os.path.join(os.environ.get("TEMP","."), f"hipseg_v13_{port}")
        if os.path.isdir(self.udd): shutil.rmtree(self.udd, ignore_errors=True)
        self.proc=subprocess.Popen([
            CHROME, "--headless=new", f"--remote-debugging-port={port}", "--remote-allow-origins=*",
            f"--user-data-dir={self.udd}", f"--window-size={width},{height}", "--no-first-run",
            "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-gpu", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target=None
        for _ in range(60):
            try:
                tabs=json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2).read())
                for t in tabs:
                    if t.get("type")=="page":
                        target=t; break
                if target: break
            except Exception: pass
            time.sleep(0.4)
        if not target: raise RuntimeError("no chrome target")
        self.ws=WS("127.0.0.1", port, target["webSocketDebuggerUrl"].split(f"127.0.0.1:{port}",1)[1])
        self.mid=[0]
        self.cmd("Page.enable"); self.cmd("Runtime.enable"); self.cmd("DOM.enable")
        self.cmd("Emulation.setDeviceMetricsOverride", {"width":width,"height":height,"deviceScaleFactor":1,"mobile":False})
        self.cmd("Page.addScriptToEvaluateOnNewDocument", {"source":
            "window.__errors=[];window.addEventListener('error',e=>window.__errors.push(String(e.message||e.error)));"
            "window.addEventListener('unhandledrejection',e=>window.__errors.push('rej:'+String(e.reason)));"})
    def cmd(self, method, params=None):
        self.mid[0]+=1; cid=self.mid[0]
        self.ws.send(json.dumps({"id":cid,"method":method,"params":params or {}}))
        while True:
            msg=json.loads(self.ws.recv())
            if msg.get("id")==cid:
                if "error" in msg: raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result",{})
    def ev(self, expr, awaitPromise=True):
        r=self.cmd("Runtime.evaluate", {"expression":expr,"returnByValue":True,"awaitPromise":awaitPromise})
        if "exceptionDetails" in r:
            raise RuntimeError("JS: "+json.dumps(r["exceptionDetails"],ensure_ascii=False)[:500])
        return r.get("result",{}).get("value")
    def goto(self, url, wait=2.0):
        self.cmd("Page.navigate", {"url":url}); time.sleep(wait)
    def shot(self, path, full=False, clip=None):
        params={"format":"png"}
        if full:
            lm=self.cmd("Page.getLayoutMetrics"); cs=lm.get("cssContentSize") or lm.get("contentSize")
            params["captureBeyondViewport"]=True
            params["clip"]={"x":0,"y":0,"width":cs["width"],"height":min(cs["height"],3000),"scale":1}
        if clip:
            params["captureBeyondViewport"]=True; params["clip"]=clip
        data=self.cmd("Page.captureScreenshot", params)["data"]
        open(path,"wb").write(base64.b64decode(data))
        print("SHOT", path, os.path.getsize(path)//1024, "KB")
    def wait_for(self, expr, timeout=40, interval=0.5):
        t0=time.time()
        while time.time()-t0<timeout:
            try:
                if self.ev(expr): return True
            except Exception: pass
            time.sleep(interval)
        return False
    def close(self):
        try: self.proc.terminate()
        except Exception: pass
        time.sleep(0.4)
        try: self.proc.kill()
        except Exception: pass
