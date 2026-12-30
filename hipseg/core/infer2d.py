# ====================== 二维海马体分割推理 ======================
"""双侧海马 2D 分割：左海马由原 Attention U-Net 预测，右海马由右侧专用
微调网络预测（若右侧权重不存在则退化为水平镜像）。

预处理与原工程完全一致：
  灰度 -> 转置 (W,H) -> 双线性 256×256 -> min-max 归一化 -> 模型 -> 转回 (H,W)
后处理：每侧只保留最大连通域 + 闭运算 + 填孔，彻底清除零散碎点。
"""
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from scipy import ndimage as ndi

from .. import config

_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
if str(_MODELS_DIR) not in sys.path:
    sys.path.insert(0, str(_MODELS_DIR))

from bea_unet_v5 import build_v5                    # noqa: E402
from bea_unet_final import build_final             # noqa: E402
from model_zoo import build_model as build_zoo      # noqa: E402
from attn_unet_1ch import build_attnunet_1ch        # noqa: E402

# 2D 模型键（v1.4）：按训练数据域区分，避免跨域误用
#   2d_bea_final  BEA-UNet 论文最终版（MDD2 固定 ROI、160×160、2.5D 3 通道）
#   2d_bea5       BEA-UNet v5（旧 MDD 数据集、256×256、2.5D 3 通道）
#   2d_bilateral  Attention U-Net 左右专用双侧模型（ADNI 数据、256×256、单通道）
VALID_2D_MODELS = ("2d_bea_final", "2d_bea5", "2d_bilateral")


def pick_2d_model(path: str) -> str:
    """根据图像特征匹配训练数据域（系统默认“自动选择”）：
    - 经过 0.5%~99.5% 亮度拉伸的灰度 MDD 切片整体明亮（均值 90~175），ADNI 切片整体偏暗（均值 10~55）；
    - 小视野 134×131 固定 ROI 的 MDD2 切片 → BEA-UNet 最终版；较大视野（208×204~274）的 MDD 切片 → BEA-UNet v5；
    - 其余（ADNI ACPC 切片等偏暗图像）→ Attention U-Net 双侧模型。
    """
    try:
        with Image.open(path) as im:
            w, h = im.size
            g = np.asarray(im.convert("L"), dtype=np.float32)
        mean = float(g.mean())
    except Exception:
        return "2d_bilateral"
    if mean >= 70.0:
        return "2d_bea_final" if min(w, h) <= 160 else "2d_bea5"
    return "2d_bilateral"


def _load_state_dict(ckpt):
    if isinstance(ckpt, dict):
        if "ema" in ckpt and isinstance(ckpt["ema"], dict):
            return ckpt["ema"]
        if "model" in ckpt and isinstance(ckpt["model"], dict):
            return ckpt["model"]
    return ckpt


def _clean_mask(prob: np.ndarray, thr: float = 0.5, min_area: int = 6) -> np.ndarray:
    """只保留最大连通域（海马在单层上是一整块），并做填孔/闭运算。"""
    m = prob >= thr
    if not m.any():
        return np.zeros(m.shape, dtype=np.uint8)
    lab, n = ndi.label(m)
    if n > 1:
        sizes = np.bincount(lab.ravel())
        sizes[0] = 0
        best = int(np.argmax(sizes))
        if sizes[best] < min_area:
            return np.zeros(m.shape, dtype=np.uint8)
        m = lab == best
    elif int(m.sum()) < min_area:
        return np.zeros(m.shape, dtype=np.uint8)
    # 轻度闭运算平滑边界，再填孔
    try:
        m = ndi.binary_closing(m, structure=np.ones((3, 3), dtype=bool))
        m = ndi.binary_fill_holes(m)
    except Exception:
        pass
    return m.astype(np.uint8)


class Segmenter2D:
    def __init__(self, model_key: str = "2d_bilateral", device: str | None = None):
        self.model_key = model_key
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model = None
        self.right_model = None
        self.model_name = ""
        self._load()

    def _load_attn1ch(self, path: Path):
        model = build_attnunet_1ch()
        ck = torch.load(str(path), map_location="cpu", weights_only=True)
        sd = _load_state_dict(ck)
        model.load_state_dict(sd, strict=True)
        model.to(self.device).eval()
        return model

    def _load(self):
        path = config.WEIGHTS.get(self.model_key)
        if path is None or not Path(path).exists():
            raise FileNotFoundError(f"找不到 2D 权重: {self.model_key} -> {path}")
        ckpt = torch.load(str(path), map_location="cpu", weights_only=True)
        sd = _load_state_dict(ckpt)

        if self.model_key == "2d_bilateral":
            self.model = self._load_attn1ch(path)
            rp = config.WEIGHTS.get("2d_right")
            if rp is not None and Path(rp).exists():
                try:
                    self.right_model = self._load_attn1ch(Path(rp))
                    self.model_name = "双侧海马 Attention U-Net（左右专用模型）"
                except Exception:
                    self.right_model = None
                    self.model_name = "双侧海马 Attention U-Net（镜像集成）"
            else:
                self.model_name = "双侧海马 Attention U-Net（镜像集成）"
        elif self.model_key == "2d_bea5":
            model = build_v5(in_channels=3, num_classes=2, dist_gate_idx=(3,))
            model.load_state_dict(sd, strict=False)
            if hasattr(model, "remove_training_only_heads"):
                model.remove_training_only_heads()
            model.to(self.device).eval()
            self.model = model
            self.model_name = "BEA-UNet v5（MDD 数据集，2.5D）"
        elif self.model_key == "2d_bea_final":
            model = build_final(in_channels=3, num_classes=2, gate_dist_idx=(3,),
                                with_out_dist=True, with_dpc=True)
            own = model.state_dict()
            missing = [k for k in own if own[k].is_floating_point() and k not in sd]
            if missing:
                raise RuntimeError(f"2d_bea_final 权重缺少参数: {missing[:3]}")
            model.load_state_dict(sd, strict=False)
            model.to(self.device).eval()
            if hasattr(model, "drop_gate_dist"):
                model.drop_gate_dist()          # 推理移除门控距离头，DPC/OutDist 保留
            self.model = model
            self.model_name = "BEA-UNet 最终版（MDD2 固定 ROI，2.5D）"
        else:
            model = build_zoo("attnunet", in_channels=3)
            model.load_state_dict(sd, strict=False)
            model.to(self.device).eval()
            self.model = model
            self.model_name = "Attention U-Net (2.5D, 基础方案)"

    # ---------- 预处理 ----------
    @staticmethod
    def _resize(arr: np.ndarray, mode: str, size: int | None = None) -> np.ndarray:
        sz = int(size or config.IMG_SIZE)
        t = torch.from_numpy(arr.astype(np.float32))[None, None]
        t = F.interpolate(t, size=(sz, sz), mode=mode,
                          align_corners=False if mode == "bilinear" else None)
        return t[0, 0].numpy()

    @classmethod
    def normalize_slice(cls, pil_img: Image.Image, size: int | None = None) -> np.ndarray:
        gray = np.array(pil_img.convert("L"), dtype=np.float32).T
        a = np.clip(cls._resize(gray, "bilinear", size), 0, 255)
        lo, hi = np.percentile(a, (0.5, 99.5))
        return np.clip((a - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)

    @classmethod
    def build_25d(cls, slices: list) -> np.ndarray:
        if not slices:
            raise ValueError("没有可用切片")
        if len(slices) == 1:
            c = cls.normalize_slice(slices[0])
            return np.stack([c, c, c], axis=0)
        if len(slices) == 2:
            a, b = cls.normalize_slice(slices[0]), cls.normalize_slice(slices[1])
            return np.stack([a, a, b], axis=0)
        a, b, c = slices[-3], slices[-2], slices[-1]
        return np.stack([cls.normalize_slice(a), cls.normalize_slice(b), cls.normalize_slice(c)], axis=0)

    # ---------- 2048 单侧概率 ----------
    def _attn_input(self, pil_img: Image.Image) -> np.ndarray:
        gray = np.array(pil_img.convert("L"), dtype=np.float32).T   # (W,H)
        a = np.clip(self._resize(gray, "bilinear"), 0, 255)
        lo, hi = float(a.min()), float(a.max())
        return ((a - lo) / max(hi - lo, 1e-6)).astype(np.float32)

    def _to_orig_prob(self, prob_wh: np.ndarray, pil_img: Image.Image) -> np.ndarray:
        """(W,H) 网格概率 -> 原图尺寸 (H,W) 概率。"""
        w, h = pil_img.size
        p = np.clip(prob_wh.T, 0.0, 1.0)
        im = Image.fromarray((p * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
        return np.array(im).astype(np.float32) / 255.0

    # ---------- 双侧海马推理 ----------
    @torch.no_grad()
    def _predict_bilateral(self, pil_img: Image.Image):
        a = self._attn_input(pil_img)
        x = torch.from_numpy(a[None, None]).to(self.device)
        p_left = torch.softmax(self.model(x), dim=1)[0, 1].cpu().numpy()   # (W,H)

        if self.right_model is not None:
            p_right = torch.softmax(self.right_model(x), dim=1)[0, 1].cpu().numpy()  # (W,H)
        else:
            # 退化：水平翻转图像推理，再把掩膜翻回来
            x_flip = torch.from_numpy(a[::-1, :][None, None].copy()).to(self.device)
            p_right = torch.softmax(self.model(x_flip), dim=1)[0, 1].cpu().numpy()[::-1, :]

        prob_l = self._to_orig_prob(p_left, pil_img)    # (H,W)
        prob_r = self._to_orig_prob(p_right, pil_img)   # (H,W)
        mask_l = _clean_mask(prob_l)
        mask_r = _clean_mask(prob_r)
        # 避免两侧掩膜在边缘重叠（极少数情况）：按各自概率取胜者
        both = (mask_l > 0) & (mask_r > 0)
        if both.any():
            mask_l[both & (prob_r > prob_l)] = 0
            mask_r[both & (prob_l >= prob_r)] = 0
        # 一侧只剩极小的碎片（相对于另一侧不足 12%）时视为噪声丢弃
        al, ar = int(mask_l.sum()), int(mask_r.sum())
        if al and ar:
            small, big = min(al, ar), max(al, ar)
            if small < max(12, int(0.12 * big)):
                if al < ar:
                    mask_l[:] = 0
                else:
                    mask_r[:] = 0
        prob = np.maximum(prob_l, prob_r).astype(np.float32)
        mask = ((mask_l | mask_r) > 0).astype(np.uint8)
        return mask, prob

    # ---------- BEA-UNet 最终版（MDD2，160×160，2.5D） ----------
    @classmethod
    def _final_input(cls, pil_img: Image.Image) -> np.ndarray:
        gray = np.array(pil_img.convert("L"), dtype=np.float32).T
        a = np.clip(cls._resize(gray, "bilinear", 160), 0, 255)
        lo, hi = np.percentile(a, (0.5, 99.5))
        return np.clip((a - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)

    @torch.no_grad()
    def _predict_final(self, pil_img: Image.Image, neighbor_prev=None, neighbor_next=None,
                       threshold: float | None = None):
        seq = [n for n in (neighbor_prev, pil_img, neighbor_next) if n is not None]
        if len(seq) >= 3:
            a, b, c = self._final_input(seq[-3]), self._final_input(seq[-2]), self._final_input(seq[-1])
            inp = np.stack([a, b, c], axis=0)
        elif len(seq) == 2:
            a, b = self._final_input(seq[0]), self._final_input(seq[1])
            inp = np.stack([a, a, b], axis=0)
        else:
            c = self._final_input(seq[0])
            inp = np.stack([c, c, c], axis=0)
        x = torch.from_numpy(inp)[None].to(self.device)
        prob = torch.softmax(self.model(x), dim=1)[0, 1].cpu().numpy()
        prob = self._to_orig_prob(prob, pil_img)
        thr = config.SEG_THRESHOLD if threshold is None else float(threshold)
        return (prob >= thr).astype(np.uint8), prob

    # ---------- 推理 ----------
    @torch.no_grad()
    def predict(self, pil_img: Image.Image, neighbor_prev=None, neighbor_next=None,
                threshold: float | None = None) -> np.ndarray:
        if self.model_key == "2d_bilateral":
            return self._predict_bilateral(pil_img)
        if self.model_key == "2d_bea_final":
            return self._predict_final(pil_img, neighbor_prev, neighbor_next, threshold)
        thr = config.SEG_THRESHOLD if threshold is None else float(threshold)
        cur = pil_img
        seq = [n for n in (neighbor_prev, cur, neighbor_next) if n is not None]
        inp = self.build_25d(seq) if len(seq) == 3 else self.build_25d([cur])
        x = torch.from_numpy(inp)[None].to(self.device)
        prob = torch.softmax(self.model(x), dim=1)[0, 1].cpu().numpy()
        prob = self._to_orig_prob(prob, pil_img)
        return (prob >= thr).astype(np.uint8), prob


def segment_2d(image_path: str, model_key: str = "2d_bilateral", threshold: float | None = None,
               neighbors: tuple | None = None, engine=None):
    """对外函数：返回 (mask uint8[H,W], prob float32[H,W], model_name)。"""
    seg = engine or Segmenter2D(model_key)
    with Image.open(image_path) as im:
        cur = im.convert("RGB")
    prev_im = next_im = None
    if neighbors:
        p, n = neighbors
        if p:
            with Image.open(p) as im:
                prev_im = im.convert("RGB")
        if n:
            with Image.open(n) as im:
                next_im = im.convert("RGB")
    mask, prob = seg.predict(cur, prev_im, next_im, threshold)
    return mask, prob, seg.model_name
