# -*- mode: python ; coding: utf-8 -*-
"""HippoSeg Studio 安装器：将内置的程序包解压到用户选择目录并创建快捷方式。

支持静默安装（用于自动化验证）：
    installer.exe --silent --dir "D:\\HippoSegStudio" [--no-shortcut]
"""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

APP_NAME = "HippoSeg Studio"
APP_VERSION = "1.4.0"
EXE_NAME = "HippoSegStudio.exe"


def resource_path(name: str) -> Path:
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
    return Path(base) / name


def default_target() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return str(Path(local) / "HippoSegStudio")


def _ps(script: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def _ps_quote(path: str) -> str:
    return "'" + path.replace("'", "''") + "'"


def create_shortcuts(target_dir: str, exe_path: Path) -> None:
    desktop = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
    if not desktop.exists():
        desktop = Path(os.environ.get("PUBLIC", "")) / "Desktop"
    links = []
    if desktop.exists():
        links.append(desktop / "HippoSeg Studio.lnk")
    start = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    if start.exists():
        start.mkdir(parents=True, exist_ok=True)
        links.append(start / "HippoSeg Studio.lnk")
    for lnk in links:
        script = (
            f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(str(lnk))});"
            f"$s.TargetPath={_ps_quote(str(exe_path))};"
            f"$s.WorkingDirectory={_ps_quote(str(Path(exe_path).parent))};"
            f"$s.Description='HippoSeg Studio - 海马体分割与形态量化分析系统';"
            f"$s.Save()"
        )
        _ps(script)


def write_uninstaller(target_dir: str) -> None:
    """卸载方式说明 + 一键卸载脚本（延迟删除自身目录）。"""
    root = Path(target_dir)
    note = root / "卸载说明.txt"
    note.write_text(
        "卸载 HippoSeg Studio\n"
        "====================\n"
        "1. 双击本目录下的 uninstall.bat（会自动关闭程序并删除整个安装目录）。\n"
        "2. 或手动删除本目录，并删除桌面/开始菜单中的“HippoSeg Studio”快捷方式。\n"
        "注意：user_data 目录内是您的影像数据与报告，卸载前请自行备份。\n",
        encoding="utf-8",
    )
    bat = root / "uninstall.bat"
    bat.write_text(
        "@echo off\n"
        "echo Uninstalling HippoSeg Studio...\n"
        'taskkill /IM "HippoSegStudio.exe" /F >nul 2>&1\n'
        "ping -n 3 127.0.0.1 >nul\n"
        'start "" /min cmd /c "rmdir /S /Q \"%~dp0\""\n'
        "echo Uninstalled. You can close this window.\n",
        encoding="ascii",
    )


def install(target_dir: str, with_shortcut: bool = True, progress=None) -> str:
    payload = resource_path("payload.zip")
    if not payload.exists():
        raise FileNotFoundError("安装程序缺少 payload.zip，请重新下载完整安装包。")
    root = Path(target_dir).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload) as zf:
        infos = zf.infolist()
        total = len(infos)
        for i, info in enumerate(infos, 1):
            # 防止路径穿越
            dest = (root / info.filename).resolve()
            if root.resolve() not in dest.parents and dest != root.resolve():
                raise ValueError(f"非法路径: {info.filename}")
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
            if progress and i % 200 == 0:
                progress(i, total)
    exe = root / "HippoSegStudio" / EXE_NAME
    if not exe.exists():
        alt = list(root.rglob(EXE_NAME))
        if alt:
            exe = alt[0]
        else:
            raise FileNotFoundError(f"解压后未找到主程序 {EXE_NAME}")
    (root / "install_info.json").write_text(
        json.dumps({"name": APP_NAME, "version": APP_VERSION,
                    "install_dir": str(root), "exe": str(exe)},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "install_result.txt").write_text(str(exe), encoding="utf-8")
    write_uninstaller(str(root))
    if with_shortcut:
        create_shortcuts(str(root), exe)
    if progress:
        progress(total, total)
    return str(exe)


def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    win = tk.Tk()
    win.title(f"{APP_NAME} v{APP_VERSION} 安装")
    win.geometry("560x250+300+200")
    win.resizable(False, False)
    tk.Label(win, text=f"{APP_NAME} · 海马体分割与形态量化分析系统",
             font=("Microsoft YaHei", 14, "bold")).pack(pady=(22, 6))
    tk.Label(win, text="请选择安装目录（无需管理员权限）：",
             font=("Microsoft YaHei", 10)).pack(anchor="w", padx=36, pady=(12, 4))
    row = tk.Frame(win)
    row.pack(fill="x", padx=36)
    path_var = tk.StringVar(value=default_target())
    tk.Entry(row, textvariable=path_var, font=("Consolas", 10), width=48).pack(side="left", fill="x", expand=True)

    def browse():
        d = filedialog.askdirectory(title="选择安装目录")
        if d:
            path_var.set(d)

    tk.Button(row, text="浏览...", command=browse, width=8).pack(side="left", padx=6)
    status = tk.StringVar(value="准备安装")
    tk.Label(win, textvariable=status, font=("Microsoft YaHei", 9), fg="#555").pack(pady=10)

    def do_install():
        target = path_var.get().strip()
        if not target:
            messagebox.showerror("错误", "请选择安装目录")
            return
        btn_install.configure(state="disabled")
        btn_run.configure(state="disabled")

        def work():
            try:
                install(target, True, lambda i, n: win.after(0, lambda: status.set(f"正在解压文件 {i}/{n} ...")))
                win.after(0, lambda: finish(target))
            except Exception as e:
                win.after(0, lambda: (status.set("安装失败"),
                                      messagebox.showerror("安装失败", str(e)),
                                      btn_install.configure(state="normal"),
                                      btn_run.configure(state="normal")))

        import threading
        threading.Thread(target=work, daemon=True).start()

    def finish(target):
        status.set("安装完成")
        if messagebox.askyesno("安装完成", f"{APP_NAME} 已安装到：\n{target}\n\n是否立即启动？"):
            exe = Path(target) / "HippoSegStudio" / EXE_NAME
            if exe.exists():
                subprocess.Popen([str(exe)], cwd=str(exe.parent), shell=False)
        win.destroy()

    btn_frame = tk.Frame(win)
    btn_frame.pack(pady=8)
    btn_install = tk.Button(btn_frame, text="安装", command=do_install, width=12, height=2)
    btn_install.pack(side="left", padx=14)
    btn_run = tk.Button(btn_frame, text="取消", command=win.destroy, width=12, height=2)
    btn_run.pack(side="left", padx=14)
    win.mainloop()


def main() -> None:
    args = sys.argv[1:]
    if "--silent" in args:
        target = default_target()
        if "--dir" in args:
            target = args[args.index("--dir") + 1]
        exe = install(target, "--no-shortcut" not in args)
        print("INSTALLED_EXE=" + exe)
        if "--run" in args:
            subprocess.Popen([exe], cwd=str(Path(exe).parent), shell=False)
    else:
        run_gui()


if __name__ == "__main__":
    main()
