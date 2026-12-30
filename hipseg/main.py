# ====================== 程序入口 ======================
"""启动本地 Web 服务并自动打开浏览器。"""
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from . import config
from .web import app


def main():
    settings = config.load_settings()
    port = int(settings.get("port", 8765))
    url = f"http://127.0.0.1:{port}/"

    def open_browser():
        time.sleep(1.5)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()
    print(f"\n{'=' * 60}")
    print(f"  {config.APP_NAME} v{config.APP_VERSION}")
    print(f"  服务已启动: {url}")
    print(f"  数据目录: {config.DATA_ROOT}")
    print(f"  关闭此窗口即退出系统")
    print(f"{'=' * 60}\n")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
