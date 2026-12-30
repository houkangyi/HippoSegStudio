# ====================== 三维基础模块 ======================
"""3D RAB-UNet 的构件。

包含：
  ConvBlock3d      : 双 3x3x3 卷积 + GroupNorm + ReLU
  ResBlock3d       : 残差版（3D ResU-Net 的基础块）
  ChannelAttention3d: 通道注意力（avg + max 双路共享 MLP）
  SpatialAttention3d: 空间注意力（通道维 avg/max 拼接后 3D 卷积）
  RAB3d            : 残差通道-空间注意力块，Y = Proj(X) + V * Ms
  DilationModule3d : 多尺度扩张卷积，Y = X + F1(X) + F2(F1(X))
  AttentionGate3d  : 标准加性注意力门（对照基线用，非本文模块）

设计约束：
  - 所有模块保持空间尺寸不变（padding 补齐），便于插在编码器任意一级。
  - 归一化用 GroupNorm：3D 训练 batch 很小（1~4），BatchNorm 统计量不稳定。
"""

import torch
import torch.nn as nn


def norm3d(ch: int) -> nn.Module:
    """GroupNorm，组数取能整除通道数的最大值（<=8）。"""
    for g in (8, 4, 2, 1):
        if ch % g == 0:
            return nn.GroupNorm(g, ch)
    return nn.GroupNorm(1, ch)


def conv3d(cin: int, cout: int, k: int = 3, dilation: int = 1, bias: bool = False) -> nn.Conv3d:
    pad = dilation * (k // 2)
    return nn.Conv3d(cin, cout, k, padding=pad, dilation=dilation, bias=bias)


class ConvBlock3d(nn.Module):
    """两次 3x3x3 卷积，U-Net 的标准编码/解码单元。"""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.net = nn.Sequential(
            conv3d(cin, cout), norm3d(cout), nn.ReLU(inplace=True),
            conv3d(cout, cout), norm3d(cout), nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.net(x)


class ResBlock3d(nn.Module):
    """残差卷积块：主路两次卷积，旁路 1x1x1 对齐通道。"""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.body = nn.Sequential(
            conv3d(cin, cout), norm3d(cout), nn.ReLU(inplace=True),
            conv3d(cout, cout), norm3d(cout),
        )
        if cin != cout:
            self.short = nn.Sequential(conv3d(cin, cout, k=1), norm3d(cout))
        else:
            self.short = nn.Identity()
        self.act = nn.ReLU(inplace=True)

    def forward(self, x):
        return self.act(self.body(x) + self.short(x))


class ChannelAttention3d(nn.Module):
    """通道注意力：全局平均池化与全局最大池化各过一遍共享 MLP，相加后 Sigmoid。

    共享 MLP 用 1x1x1 卷积实现（等价于逐通道全连接），降维比 r=8。
    """

    def __init__(self, ch: int, reduction: int = 8):
        super().__init__()
        hidden = max(ch // reduction, 4)
        self.mlp = nn.Sequential(
            nn.Conv3d(ch, hidden, 1, bias=False), nn.ReLU(inplace=True),
            nn.Conv3d(hidden, ch, 1, bias=False),
        )

    def forward(self, u):
        avg = self.mlp(u.mean(dim=(2, 3, 4), keepdim=True))
        mx = self.mlp(u.amax(dim=(2, 3, 4), keepdim=True))
        return torch.sigmoid(avg + mx)


class SpatialAttention3d(nn.Module):
    """空间注意力：沿通道维取平均/最大，拼成 2 通道后用 3D 卷积生成单通道权重图。

    卷积核取 3（而非二维 CBAM 的 7），因为三维 7^3 的参数量与计算量在
    96^3 特征图上不可接受；3^3 已能覆盖海马边界的局部邻域。
    """

    def __init__(self, k: int = 3):
        super().__init__()
        pad = k // 2
        self.conv = nn.Conv3d(2, 1, k, padding=pad, bias=False)

    def forward(self, v):
        avg = v.mean(dim=1, keepdim=True)
        mx = v.amax(dim=1, keepdim=True)
        return torch.sigmoid(self.conv(torch.cat([avg, mx], dim=1)))


class RAB3d(nn.Module):
    """残差通道-空间注意力块（Residual Attention Block）。

        U  = F(X)                    # 残差特征提取（两次 3x3x3 + GN）
        Mc = ChannelAttention(U)
        V  = U * Mc
        Ms = SpatialAttention(V)
        Y  = Proj(X) + V * Ms        # Proj 在通道不一致时用 1x1x1 对齐

    刻意保留 Proj(X) 的直通项：海马体只占 ROI 的 1.5%~2%，注意力若完全
    抑制背景，深层梯度会过于稀疏；直通项保证梯度始终有一条无损通路。
    """

    def __init__(self, cin: int, cout: int, reduction: int = 8):
        super().__init__()
        self.f = nn.Sequential(
            conv3d(cin, cin), norm3d(cin), nn.ReLU(inplace=True),
            conv3d(cin, cin), norm3d(cin),
        )
        self.ca = ChannelAttention3d(cin, reduction)
        self.sa = SpatialAttention3d(3)
        self.proj = nn.Identity() if cin == cout else nn.Sequential(conv3d(cin, cout, k=1), norm3d(cout))

    def forward(self, x):
        u = self.f(x)
        v = u * self.ca(u)
        y = self.proj(x) + v * self.sa(v)
        return y


class DilationModule3d(nn.Module):
    """多尺度扩张卷积模块（DM），放在编码器与解码器之间的 Bottleneck。

        F1 = Conv(dilation=1)  局部纹理
        F2 = Conv(dilation=2)  更大感受野的上下文
        Y  = X + F1(X) + F2(F1(X))

    两级串行而非并行：第二级的输入带第一级的局部响应，等价于复合感受野。
    """

    def __init__(self, ch: int):
        super().__init__()
        self.f1 = nn.Sequential(conv3d(ch, ch, 3, dilation=1), norm3d(ch), nn.ReLU(inplace=True))
        self.f2 = nn.Sequential(conv3d(ch, ch, 3, dilation=2), norm3d(ch), nn.ReLU(inplace=True))

    def forward(self, x):
        f1 = self.f1(x)
        f2 = self.f2(f1)
        return x + f1 + f2


class AttentionGate3d(nn.Module):
    """标准加性注意力门（Oktay et al.），作为 RAB 的对照基线。

    与 RAB 的区别：只产生门控系数、无通道注意力、无残差直通、不做双层特征提取。
    """

    def __init__(self, cs: int, cg: int, inter: int = None):
        super().__init__()
        inter = inter or max(cs // 2, 8)
        self.ws = nn.Conv3d(cs, inter, 1, bias=False)
        self.wg = nn.Conv3d(cg, inter, 1, bias=False)
        self.psi = nn.Sequential(
            nn.Conv3d(inter, inter, 3, padding=1, bias=False),
            norm3d(inter), nn.ReLU(inplace=True),
            nn.Conv3d(inter, 1, 1, bias=True),
        )
        self.up = nn.Upsample(scale_factor=2, mode="trilinear", align_corners=False)

    def forward(self, s, g):
        a = torch.sigmoid(self.psi(self.ws(s) + self.up(self.wg(g))))
        return s * a
