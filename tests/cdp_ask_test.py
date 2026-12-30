# 用无头 Chrome + 原生 CDP（最小 WebSocket 客户端）验证“抑郁智问”前端
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.request

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9223
URL = "http://127.0.0.1:8771/"
UDD = os.path.join(os.environ.get("TEMP", "."), "hipseg_cdp_profile")


class WS:
    def __init__(self, host, port, path):
        self.s = socket.create_connection((host, port), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
               f"Origin: http://{host}:{port}\r\n\r\n")
        self.s.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise RuntimeError("WS handshake failed: " + head.decode(errors="ignore"))

    def send(self, text):
        data = text.encode("utf-8")
        mask = os.urandom(4)
        n = len(data)
        hdr = bytearray([0x81])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126); hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127); hdr += struct.pack(">Q", n)
        hdr += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.s.sendall(bytes(hdr) + masked)

    def _read_exact(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise RuntimeError("socket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        while True:
            b0, b1 = self._read_exact(2)
            op = b0 & 0x0F
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read_exact(8))[0]
            if b1 & 0x80:
                mask = self._read_exact(4)
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(self._read_exact(ln)))
            else:
                payload = self._read_exact(ln)
            if op == 0x9:  # ping -> pong
                self.send(payload.decode(errors="ignore"))
                continue
            if op == 0x8:
                raise RuntimeError("ws closed")
            if op == 0x1:
                return payload.decode("utf-8")
            # ignore binary/pong/continuation


def main():
    if os.path.isdir(UDD):
        shutil.rmtree(UDD, ignore_errors=True)
    proc = subprocess.Popen([
        CHROME, "--headless=new", f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
        f"--user-data-dir={UDD}", "--window-size=1440,1050", "--no-first-run",
        "--disable-gpu", "--hide-scrollbars", URL,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        target = None
        for _ in range(40):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=2).read())
                for t in tabs:
                    if t.get("type") == "page" and "8771" in t.get("url", ""):
                        target = t; break
                if target:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if not target:
            raise RuntimeError("no chrome page target")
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
            r = cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                         "awaitPromise": True})
            if "exceptionDetails" in r:
                raise RuntimeError("JS exception: " + json.dumps(r["exceptionDetails"], ensure_ascii=False)[:300])
            return r.get("result", {}).get("value")

        cmd("Page.enable")
        cmd("Runtime.enable")
        time.sleep(1.2)
        print("title:", ev("document.title"))
        ev("document.getElementById('loginPass').value='123456'; doLogin();")
        time.sleep(1.5)
        print("logged in, app display:", ev("getComputedStyle(document.getElementById('app')).display"))
        ev("document.querySelector('.nav-item[data-page=\"ask\"]').click();")
        time.sleep(1.8)
        print("nav items:", ev("document.querySelectorAll('.nav-item').length"))
        print("page active:", ev("document.getElementById('page-ask').classList.contains('active')"))
        print("mode badge:", ev("document.getElementById('askModeBadge').textContent"))
        print("case options:", ev("document.getElementById('askCase').options.length"))
        print("brief excerpt:", (ev("document.getElementById('askBrief').innerText") or "")[:160].replace("\n", " | "))
        print("suggest chips:", ev("document.querySelectorAll('.suggest-chip').length"))
        # 切换到三维病例（选项里找 3D 的 option）
        ev("""(() => { const sel = document.getElementById('askCase');
            const opt = [...sel.options].find(o => o.textContent.includes('3D'));
            if (opt) { sel.value = opt.value; sel.onchange(); return opt.textContent; } return 'no3d'; })()""")
        time.sleep(1.2)
        print("after 3D select brief:", (ev("document.getElementById('askBrief').innerText") or "")[:200].replace("\n", " | "))
        # 点击推荐问题“这个患者两侧海马体萎缩程度如何？”
        ev("""(() => { const chips = [...document.querySelectorAll('.suggest-chip')];
            const c = chips.find(x => x.textContent.includes('萎缩')); if (c) c.click(); })()""")
        time.sleep(1.5)
        print("messages count:", ev("document.querySelectorAll('#askMessages .msg').length"))
        print("last answer:", (ev("(document.querySelector('#askMessages .msg:last-child .bubble')||{}).innerText") or "")[:260].replace("\n", " | "))
        print("last meta:", ev("(document.querySelector('#askMessages .msg:last-child .meta')||{}).textContent"))
        # 自定义输入并回车
        ev("""(() => { const inp = document.getElementById('askInput'); inp.value = '左右海马对称吗？';
            inp.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true})); })()""")
        time.sleep(1.5)
        print("messages after 2nd:", ev("document.querySelectorAll('#askMessages .msg').length"))
        print("2nd answer:", (ev("(document.querySelector('#askMessages .msg:last-child .bubble')||{}).innerText") or "")[:200].replace("\n", " | "))
        # LLM 设置面板
        print("llm controls:", ev("""(() => { const ids=['llmEnabled','llmBase','llmModel','llmKey','llmTestMsg'];
            return ids.map(i => !!document.getElementById(i)).join(','); })()"""))
        print("llm fields disabled(local):", ev("document.getElementById('llmBase').disabled"))
        ev("document.getElementById('llmEnabled').value='1'; updateLlmFieldsState();")
        print("llm fields disabled(external):", ev("document.getElementById('llmBase').disabled"))
        ev("document.getElementById('llmEnabled').value='0'; updateLlmFieldsState();")
        # 滚动到聊天区并截图
        time.sleep(0.3)
        shot = cmd("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        out = r"D:\Grade two master\hipseg-system\tests\ask_page.png"
        open(out, "wb").write(base64.b64decode(shot["data"]))
        print("SCREENSHOT", out)
    finally:
        proc.terminate()
        time.sleep(0.5)
        try:
            proc.kill()
        except Exception:
            pass


if __name__ == "__main__":
    main()
