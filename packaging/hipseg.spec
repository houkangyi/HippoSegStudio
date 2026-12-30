# -*- mode: python ; coding: utf-8 -*-
"""HippoSeg Studio 主程序打包配置（onedir，便于安装器打包/更新）。"""
from pathlib import Path

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "hipseg" / "web" / "static"), "hipseg/web/static"),
    (str(ROOT / "hipseg" / "models"), "hipseg/models"),
    (str(ROOT / "hipseg" / "weights"), "weights"),
]

hiddenimports = [
    "hipseg", "hipseg.config", "hipseg.main",
    "hipseg.core", "hipseg.core.database", "hipseg.core.jobs",
    "hipseg.core.morphology", "hipseg.core.report", "hipseg.core.visualization",
    "hipseg.core.infer2d", "hipseg.core.infer3d", "hipseg.core.mesh3d", "hipseg.core.brain_llm",
    "hipseg.core.sliceview",
    "hipseg.web", "hipseg.web.app",
    "hipseg.models.bea_unet_v5", "hipseg.models.bea_unet_final", "hipseg.models.model_zoo",
    "hipseg.models.networks3d", "hipseg.models.blocks",
    "hipseg.models.inference3d", "hipseg.models.attn_unet_1ch",
    # 推理封装以顶层模块方式导入模型文件
    "bea_unet_v5", "bea_unet_final", "model_zoo", "networks3d", "blocks", "inference3d", "attn_unet_1ch",
    # Web / 数值 / 可视化
    "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
    "fastapi", "starlette", "pydantic", "email_validator", "multipart",
    "numpy", "scipy.ndimage", "scipy.spatial", "skimage.io",
    "monai", "monai.networks", "monai.networks.nets",
    "skimage.measure", "skimage.morphology", "skimage.draw", "skimage.filters",
    "matplotlib.backends.backend_agg", "PIL.Image", "nibabel.nifti1",
    # v1.3 三维建模：deepbet 脑提取 + 网格抽稀
    "deepbet", "deepbet.bet", "deepbet.utils", "fill_voids", "cc3d",
    "fast_simplification", "scipy.sparse", "skimage.transform",
    "pandas", "tqdm",
]

excludes = [
    # 注意：torch._jit_internal 会 import torch.distributed.rpc，
    # 因此不能排除 torch.* 任何子模块，否则冻结环境启动失败。
    "torch_directml", "pytest", "jupyter", "notebook", "IPython",
    "PyQt5", "PySide6", "cv2",
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="HippoSegStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="HippoSegStudio")
