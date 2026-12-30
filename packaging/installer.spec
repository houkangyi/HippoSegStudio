# -*- mode: python ; coding: utf-8 -*-
"""安装器：单文件 exe，内嵌主程序压缩包。"""
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "packaging" / "installer.py")],
    pathex=[str(ROOT / "packaging")],
    binaries=[],
    datas=[(str(ROOT / "packaging" / "payload.zip"), ".")],
    hiddenimports=["tkinter", "tkinter.filedialog", "tkinter.messagebox", "zipfile", "json"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="HippoSegStudio_Setup",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    uac_admin=False,
)
