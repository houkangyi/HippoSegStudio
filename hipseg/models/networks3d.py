# ====================== 三维分割网络 ======================
"""统一骨架 + 可开关模块，保证对比实验的拓扑完全一致。

网络结构（输入 1 x D x H x W，要求三边均能被 16 整除）：

  编码器                     解码器
  e1: blk(1  ->16 )  @1/1     d1: blk(16+16 ->16)  @1/1   -> head -> nclass
  e2: blk(16 ->32 )  @1/2     d2: blk(32+32 ->32)  @1/2
  e3: blk(32 ->64 )  @1/4     d3: blk(64+64 ->64)  @1/4
  e4: blk(64 ->128)  @1/8     d4: blk(128+128->128)@1/8
  bott: blk(128->256)@1/16    （DM 插在 bott 之后）

四个 3D 模型只由开关区分，其余（通道数、下采样次数、上采样方式、输出头）全同：
  unet3d     : block=conv
  resunet3d  : block=res
  attnunet3d : block=conv + 注意力门（Oktay）
  rabunet3d  : block=res + RAB（编码器 2~4 级）+ DM（bottleneck）
"""

import torch
import torch.nn as nn

try:
    from .blocks import (ConvBlock3d, ResBlock3d, RAB3d, DilationModule3d, AttentionGate3d)
except ImportError:  # 作为独立模块加载时（系统推理封装）
    from blocks import (ConvBlock3d, ResBlock3d, RAB3d, DilationModule3d, AttentionGate3d)


class UNet3D(nn.Module):
    def __init__(self, cin: int = 1, nclass: int = 3,
                 ch=(16, 32, 64, 128), bottleneck: int = 256,
                 block: str = "res", use_gate: bool = False,
                 use_rab: bool = False, rab_levels=(2, 3, 4),
                 use_dm: bool = False):
        super().__init__()
        C = list(ch) + [bottleneck]
        blk = ResBlock3d if block == "res" else ConvBlock3d
        self.cfg = dict(cin=cin, nclass=nclass, ch=tuple(ch), bottleneck=bottleneck,
                        block=block, use_gate=use_gate, use_rab=use_rab,
                        rab_levels=tuple(rab_levels), use_dm=use_dm)

        self.e1 = blk(cin, C[0])
        self.e2 = blk(C[0], C[1])
        self.e3 = blk(C[1], C[2])
        self.e4 = blk(C[2], C[3])
        self.bott = blk(C[3], C[4])
        self.pool = nn.MaxPool3d(2)

        # RAB 插在编码器第 2~4 级（1-based），第 1 级保留原始低层特征
        self.rab_levels = tuple(rab_levels) if use_rab else ()
        if use_rab:
            self.rab = nn.ModuleDict({str(l): RAB3d(C[l - 1], C[l - 1]) for l in self.rab_levels})

        self.dm = DilationModule3d(C[4]) if use_dm else nn.Identity()

        # 注意力门只加在 4 条跳跃连接上（与 RAB 插入位置不同，属结构差异）
        if use_gate:
            self.g1 = AttentionGate3d(C[0], C[1])
            self.g2 = AttentionGate3d(C[1], C[2])
            self.g3 = AttentionGate3d(C[2], C[3])
            self.g4 = AttentionGate3d(C[3], C[4])

        self.up = nn.Upsample(scale_factor=2, mode="trilinear", align_corners=False)
        self.d4 = blk(C[4] + C[3], C[3])
        self.d3 = blk(C[3] + C[2], C[2])
        self.d2 = blk(C[2] + C[1], C[1])
        self.d1 = blk(C[1] + C[0], C[0])
        self.head = nn.Conv3d(C[0], nclass, 1)

    def _rab(self, level: int, x):
        if level in self.rab_levels:
            return self.rab[str(level)](x)
        return x

    def forward(self, x):
        e1 = self._rab(1, self.e1(x))
        e2 = self._rab(2, self.e2(self.pool(e1)))
        e3 = self._rab(3, self.e3(self.pool(e2)))
        e4 = self._rab(4, self.e4(self.pool(e3)))
        b = self.dm(self.bott(self.pool(e4)))

        s4 = self.g4(e4, b) if "g4" in self._modules else e4
        d4 = self.d4(torch.cat([self.up(b), s4], 1))
        s3 = self.g3(e3, d4) if "g3" in self._modules else e3
        d3 = self.d3(torch.cat([self.up(d4), s3], 1))
        s2 = self.g2(e2, d3) if "g2" in self._modules else e2
        d2 = self.d2(torch.cat([self.up(d3), s2], 1))
        s1 = self.g1(e1, d2) if "g1" in self._modules else e1
        d1 = self.d1(torch.cat([self.up(d2), s1], 1))
        return self.head(d1)


def build_model(name: str, nclass: int = 3, cin: int = 1, **kw) -> nn.Module:
    """按名称构建模型。名称同时决定训练脚本保存的文件名。"""
    name = name.lower()
    if name == "unet3d":
        kw.pop("use_rab", None)
        kw.pop("use_dm", None)
        kw.pop("use_gate", None)
        return UNet3D(cin, nclass, block="conv", **kw)
    if name == "resunet3d":
        return UNet3D(cin, nclass, block="res", **kw)
    if name == "attnunet3d":
        kw.pop("use_gate", None)
        return UNet3D(cin, nclass, block="conv", use_gate=True, **kw)
    if name == "rabunet3d":
        kw.pop("use_rab", None)
        kw.pop("use_dm", None)
        return UNet3D(cin, nclass, block="res", use_rab=True, use_dm=True, **kw)
    raise ValueError(f"未知模型: {name}")


MODEL_NAMES = {
    "unet3d": "3D U-Net",
    "resunet3d": "3D ResU-Net",
    "attnunet3d": "3D Attention U-Net",
    "rabunet3d": "3D RAB-UNet (Ours)",
}
