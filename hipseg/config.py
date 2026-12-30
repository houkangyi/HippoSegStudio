# ====================== 系统全局配置 ======================
"""路径与默认参数。打包后所有数据写入用户目录，保证 exe 免管理员权限运行。"""
import os
import sys
import json
from pathlib import Path

APP_NAME = "HippoSeg Studio"
APP_VERSION = "1.4.0"


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _bundle_dir() -> Path:
    """PyInstaller 解压后的资源目录（权重等只读资源）。"""
    return Path(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


BUNDLE_DIR = _bundle_dir()

if os.environ.get("HIPSEG_DATA_ROOT"):
    # 便于测试/多数据目录部署：显式指定数据根目录
    DATA_ROOT = Path(os.environ["HIPSEG_DATA_ROOT"])
elif _is_frozen():
    # 安装后：数据放在 exe 同级目录下的 user_data，便于备份/迁移
    DATA_ROOT = Path(os.path.dirname(sys.executable)) / "user_data"
else:
    DATA_ROOT = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) / "hipseg" / "data"

UPLOAD_DIR = DATA_ROOT / "uploads"
RESULT_DIR = DATA_ROOT / "results"
CACHE_DIR = DATA_ROOT / "cache"
DB_PATH = DATA_ROOT / "hipseg.db"
REPORT_DIR = DATA_ROOT / "reports"

for _d in (UPLOAD_DIR, RESULT_DIR, CACHE_DIR, REPORT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# 权重目录：打包前在源码树 hipseg/weights；打包后由 spec 放进 _MEIPASS/weights
WEIGHTS_DIR = BUNDLE_DIR / "weights"
if not WEIGHTS_DIR.exists():
    WEIGHTS_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "weights"

WEIGHTS = {
    "2d_bilateral": WEIGHTS_DIR / "attnunet_2d_bilateral.pth",  # ADNI 左侧海马网络（ADNI4/Left 训练）
    "2d_right": WEIGHTS_DIR / "attnunet_2d_right.pth",         # ADNI 右侧海马专用网络（微调）
    "2d_bea5": WEIGHTS_DIR / "bea5_mdd_f1.pth",        # BEA-UNet v5（旧 MDD 数据集，256）
    "2d_bea_final": WEIGHTS_DIR / "bea_final_mdd2.pth",  # BEA-UNet 最终版（MDD2 固定 ROI，160，2.5D）
    "2d_attnunet": WEIGHTS_DIR / "attnunet_2d_fallback.pth",  # 基础 Attention U-Net（降级）
    "3d_rabunet": WEIGHTS_DIR / "rabunet3d_f1.pth",   # 3D RAB-UNet（本文方法，推荐）
    "3d_unet": WEIGHTS_DIR / "unet3d_fallback.pth",   # 基础 3D U-Net（降级）
    "brain_deepbet": WEIGHTS_DIR / "deepbet_model.pt",       # 3D 脑提取（deepbet）
    "brain_deepbet_bbox": WEIGHTS_DIR / "deepbet_bbox.pt",   # 3D 脑提取定位模型
}

# 2D 预处理
IMG_SIZE = 256
SEG_THRESHOLD = 0.5

# 3D 预处理固定 ROI（与原训练完全一致，见 3D RAB-UNet/src/data/preprocess.py）
ROI = (slice(39, 167), slice(66, 194), slice(95, 223))
ROI_SHAPE = (128, 128, 128)
LEFT_RAW, RIGHT_RAW = 17, 53
BG, LEFT, RIGHT = 0, 1, 2
PATCH_3D = 64
STRIDE_3D = 32

# 登录（本地单机工具，简洁认证；用户可在 settings.json 修改密码）
DEFAULT_USER = "admin"
DEFAULT_PASSWORD = "123456"


def settings_path() -> Path:
    return DATA_ROOT / "settings.json"


def load_settings() -> dict:
    default = {"username": DEFAULT_USER, "password": DEFAULT_PASSWORD, "port": 8765}
    if settings_path().exists():
        try:
            default.update(json.loads(settings_path().read_text(encoding="utf-8")))
        except Exception:
            pass
    return default


def save_settings(data: dict):
    settings_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
