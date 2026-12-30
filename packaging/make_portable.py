# -*- mode: python ; coding: utf-8 -*-
"""生成免安装便携版压缩包（排除运行产生的 user_data）。"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "dist" / "release8" / "HippoSegStudio"
OUT = ROOT / "dist" / "HippoSegStudio_Portable.zip"

skip = {"user_data", "__pycache__"}
n = 0
with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for p in sorted(SRC.rglob("*")):
        rel = p.relative_to(SRC)
        if any(part in skip for part in rel.parts):
            continue
        arc = "HippoSegStudio/" + rel.as_posix()
        if p.is_dir():
            zf.writestr(arc + "/", b"")
        else:
            zf.write(p, arc)
            n += 1
print(f"PORTABLE={OUT} files={n} size_mb={OUT.stat().st_size/1024/1024:.1f}")
