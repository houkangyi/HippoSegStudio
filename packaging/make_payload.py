# -*- mode: python ; coding: utf-8 -*-
"""将 onedir 主程序压缩为安装器内嵌的 payload.zip。"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "dist" / "release8" / "HippoSegStudio"
OUT = ROOT / "packaging" / "payload.zip"

if not SRC.exists():
    raise SystemExit(f"找不到主程序目录: {SRC}")

skip_names = {"user_data", "__pycache__"}
n = 0
with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for p in sorted(SRC.rglob("*")):
        rel = p.relative_to(SRC)
        if any(part in skip_names for part in rel.parts):
            continue
        arc = "HippoSegStudio/" + rel.as_posix()
        if p.is_dir():
            zf.writestr(arc + "/", b"")
        else:
            zf.write(p, arc)
            n += 1
print(f"PAYLOAD={OUT} files={n} size_mb={OUT.stat().st_size/1024/1024:.1f}")
