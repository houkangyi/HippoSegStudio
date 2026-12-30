# ====================== 对照模型库（与 BEA-UNet 同骨架宽度） ======================
"""
为了让"BEA-UNet 是否真的更好"这个问题能被公平回答，这里的 4 个对照模型
**刻意与 BEA-UNet 共用同一套骨架超参**：

    编码器 5 级、通道 (16, 32, 64, 128, 256)、归一化统一用 InstanceNorm(affine=True)、
    解码器 4 次双线性上采样 + 拼接 skip、输出 1x1 conv -> 2 类

各模型之间**只差被比较的那一个设计**，因此 Dice 差异可以归因到架构本身：

| 模型 | skip 连接 | 卷积单元 | 门控 |
|---|---|---|---|
| U-Net          | 直接拼接        | 双 3x3 卷积      | 无 |
| ResU-Net       | 直接拼接        | 残差单元         | 无 |
| U-Net++        | 嵌套稠密拼接    | 双 3x3 卷积      | 无 |
| Attention U-Net| 直接拼接        | 双 3x3 卷积      | 加法注意力门（4 条 skip） |
| BEA-UNet       | 直接拼接        | LFE(Ghost) 轻量单元 | 加法注意力门 + BAM 边界增强 + DS |

注意：BEA-UNet 不在此文件里，它是 src/bea_unet_v2.py 的 BEAUNetV2，
由 scripts/train_suite.py 统一调度。

用法：
  from model_zoo import build_model
  m = build_model("unetpp", in_channels=3)
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

CHANNELS = (16, 32, 64, 128, 256)


# ---------------------------------------------------------------
#  基础单元
# ---------------------------------------------------------------
class DoubleConv(nn.Module):
    """(conv3x3 -> IN -> ReLU) x 2，与 BEA-UNet 的 DoubleConv 配置一致"""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True),
            nn.ReLU(inplace=True),
            nn.Conv2d(cout, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True),
            nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.block(x)


class ResBlock(nn.Module):
    """残差单元：out = ReLU(conv-IN-ReLU-conv-IN(x) + shortcut(x))"""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.conv1 = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True),
            nn.ReLU(inplace=True),
        )
        self.conv2 = nn.Sequential(
            nn.Conv2d(cout, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True),
        )
        self.short = (nn.Identity() if cin == cout else
                      nn.Sequential(nn.Conv2d(cin, cout, 1, bias=False),
                                    nn.InstanceNorm2d(cout, affine=True)))
        self.act = nn.ReLU(inplace=True)

    def forward(self, x):
        return self.act(self.conv2(self.conv1(x)) + self.short(x))


class AttentionGate(nn.Module):
    """与 BEA-UNet 完全相同的加法注意力门（同源码搬过来，保证对照公平）"""

    def __init__(self, g_ch: int, x_ch: int):
        super().__init__()
        inter = max(1, x_ch // 2)
        self.wg = nn.Sequential(nn.Conv2d(g_ch, inter, 1, bias=False),
                                nn.InstanceNorm2d(inter, affine=True))
        self.wx = nn.Sequential(nn.Conv2d(x_ch, inter, 1, bias=False),
                                nn.InstanceNorm2d(inter, affine=True))
        self.psi = nn.Sequential(nn.Conv2d(inter, 1, 1), nn.Sigmoid())

    def forward(self, g, x):
        return x * self.psi(F.relu(self.wg(g) + self.wx(x)))


# ---------------------------------------------------------------
#  1) U-Net
# ---------------------------------------------------------------
class UNet(nn.Module):
    def __init__(self, in_channels: int = 3, num_classes: int = 2, channels=CHANNELS):
        super().__init__()
        c = channels
        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(nn.MaxPool2d(2) if i else nn.Identity(),
                                          DoubleConv(cin, c[i])))
            cin = c[i]
        self.up = nn.ModuleList([nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
                                 for _ in range(4)])
        self.dec = nn.ModuleList([DoubleConv(c[i + 1] + c[i], c[i]) for i in (3, 2, 1, 0)])
        self.out = nn.Conv2d(c[0], num_classes, 1)

    def forward(self, x, return_aux: bool = False):
        feats = []
        for i, blk in enumerate(self.enc):
            x = blk(x)
            feats.append(x)
        for k, i in enumerate((3, 2, 1, 0)):
            x = self.up[k](x)
            x = self.dec[k](torch.cat([x, feats[i]], dim=1))
        logits = self.out(x)
        return logits if not return_aux else {"main": logits, "aux": [], "z_b": None, "a_b": None}


# ---------------------------------------------------------------
#  2) ResU-Net
# ---------------------------------------------------------------
class ResUNet(nn.Module):
    def __init__(self, in_channels: int = 3, num_classes: int = 2, channels=CHANNELS):
        super().__init__()
        c = channels
        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(nn.MaxPool2d(2) if i else nn.Identity(),
                                          ResBlock(cin, c[i])))
            cin = c[i]
        self.up = nn.ModuleList([nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
                                 for _ in range(4)])
        self.dec = nn.ModuleList([ResBlock(c[i + 1] + c[i], c[i]) for i in (3, 2, 1, 0)])
        self.out = nn.Conv2d(c[0], num_classes, 1)

    def forward(self, x, return_aux: bool = False):
        feats = []
        for blk in self.enc:
            x = blk(x)
            feats.append(x)
        for k, i in enumerate((3, 2, 1, 0)):
            x = self.up[k](x)
            x = self.dec[k](torch.cat([x, feats[i]], dim=1))
        logits = self.out(x)
        return logits if not return_aux else {"main": logits, "aux": [], "z_b": None, "a_b": None}


# ---------------------------------------------------------------
#  3) U-Net++（嵌套稠密 skip）
# ---------------------------------------------------------------
class UNetPlusPlus(nn.Module):
    """标准 UNet++：节点 X[i][j] 接收 X[i-1][j] 的上采样与 X[i][0..j-1] 的拼接。

    与常见实现一致，只用最后一列 X[0][j] 中的最深节点输出，不做深监督，
    以保证与其它对照模型"单一主输出"的口径一致。
    """

    def __init__(self, in_channels: int = 3, num_classes: int = 2, channels=CHANNELS,
                 deep: int = 4):
        super().__init__()
        c = channels
        self.deep = deep
        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(nn.MaxPool2d(2) if i else nn.Identity(),
                                          DoubleConv(cin, c[i])))
            cin = c[i]
        # 节点 X[i][j]，0 <= i <= 4-j，1 <= j <= 4
        self.nodes = nn.ModuleDict()
        self.ups = nn.ModuleDict()
        for j in range(1, deep + 1):
            for i in range(0, 5 - j):
                cin_node = c[i] * j + c[i + 1]        # j 个同级特征 + 1 个下层上采样
                self.nodes[f"{i}_{j}"] = DoubleConv(cin_node, c[i])
                self.ups[f"{i}_{j}"] = nn.Upsample(scale_factor=2, mode="bilinear",
                                                   align_corners=False)
        self.out = nn.Conv2d(c[0], num_classes, 1)

    def forward(self, x, return_aux: bool = False):
        col = []
        for blk in self.enc:
            x = blk(x)
            col.append(x)
        table = {f"{i}_0": col[i] for i in range(5)}
        for j in range(1, self.deep + 1):
            for i in range(0, 5 - j):
                parts = [self.ups[f"{i}_{j}"](table[f"{i + 1}_{j - 1}"])]
                parts += [table[f"{i}_{k}"] for k in range(j)]
                table[f"{i}_{j}"] = self.nodes[f"{i}_{j}"](torch.cat(parts, dim=1))
        logits = self.out(table[f"0_{self.deep}"])
        return logits if not return_aux else {"main": logits, "aux": [], "z_b": None, "a_b": None}


# ---------------------------------------------------------------
#  4) Attention U-Net（只有注意力门，不加 BAM / LFE / DS）
# ---------------------------------------------------------------
class AttnUNet(nn.Module):
    def __init__(self, in_channels: int = 3, num_classes: int = 2, channels=CHANNELS):
        super().__init__()
        c = channels
        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(nn.MaxPool2d(2) if i else nn.Identity(),
                                          DoubleConv(cin, c[i])))
            cin = c[i]
        self.up = nn.ModuleList([nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
                                 for _ in range(4)])
        self.gates = nn.ModuleList([AttentionGate(c[i + 1], c[i]) for i in (3, 2, 1, 0)])
        self.dec = nn.ModuleList([DoubleConv(c[i + 1] + c[i], c[i]) for i in (3, 2, 1, 0)])
        self.out = nn.Conv2d(c[0], num_classes, 1)

    def forward(self, x, return_aux: bool = False):
        feats = []
        for blk in self.enc:
            x = blk(x)
            feats.append(x)
        for k, i in enumerate((3, 2, 1, 0)):
            g = self.up[k](x)
            s = self.gates[k](g, feats[i])
            x = self.dec[k](torch.cat([g, s], dim=1))
        logits = self.out(x)
        return logits if not return_aux else {"main": logits, "aux": [], "z_b": None, "a_b": None}


# ---------------------------------------------------------------
#  工厂
# ---------------------------------------------------------------
REGISTRY = {
    "unet": UNet,
    "resunet": ResUNet,
    "unetpp": UNetPlusPlus,
    "attnunet": AttnUNet,
}

LABELS = {
    "unet": "U-Net",
    "resunet": "ResU-Net",
    "unetpp": "U-Net++",
    "attnunet": "Attention U-Net",
    "bea": "BEA-UNet v2 (Ours)",
    "bea4": "BEA-UNet v4 (Ours)",
    "bea4b": "BEA-UNet v4-lite (Ours)",
    "bea4c": "BEA-UNet v4-LFE (Ours)",
    "bea5": "BEA-UNet v5 (Ours)",
    "bea5a": "BEA-UNet v5-2gate (Ours)",
    "bea5b": "BEA-UNet v5-4gate (Ours)",
    "bea6": "BEA-UNet v6 (Ours)",
    "bea7": "BEA-UNet v7 (Ours)",
    "bea8": "BEA-UNet v8 (Ours)",
    "bea9": "BEA-UNet v9 (Ours)",
    "bea11": "BEA-UNet v11 (Ours)",
    "bea11_nodpc": "BEA-UNet v11 w/o DPC",
    "bea11_noeca": "BEA-UNet v11 w/o ECA",
    "bea11_nobnd": "BEA-UNet v11 w/o Boundary Head",
    "resunet_dist": "ResU-Net + DistHead",
    "resunet_dpc": "ResU-Net + DPC",
    "resunet_dpcb": "ResU-Net + DPC + BndHead",
    "res_attn": "ResU-Net + Attn + DPC",
    "res_attn_nd": "ResU-Net + Attn (no DPC)",
}

V4_VARIANTS = {"bea4": "full", "bea4b": "lite", "bea4c": "lfe"}
# v5：距离引导门。值为「哪些门挂距离头」（0..3 对应 skip 级 3,2,1,0）
V5_VARIANTS = {"bea5": (3,), "bea5a": (2, 3), "bea5b": (0, 1, 2, 3)}
# v6：距离耦合门。α 显式依赖 d̂，距离头推理保留
V6_VARIANTS = {"bea6": (3, 2)}
# v7：v6 结构 + 边界加权 Dice（只改训练目标，推理与 v6 完全一致）
V7_VARIANTS = {"bea7": (3, 2)}
# v8：α = σ(ψ(q) + γ(0.5 − d̂))，门控开合由预测边界位置决定（+1 标量参数/门）
V8_VARIANTS = {"bea8": (3,), "bea8a": (2, 3), "bea8b": (0, 1, 2, 3)}
# v9：v8 + ECA 通道注意力 + 边界辅助头（后者仅训练期）
V9_VARIANTS = {"bea9": (3,), "bea9a": (2, 3)}
# v11：v9 + DPC。距离先验以「加性」偏置注入 logits —— 乘性门控会被
# DoubleConv 里的 InstanceNorm 归零（实测 dec(x*k)==dec(x)），这是 v5~v9
# 全部零增益的根因。值为 build_v11 的关键字参数，便于单变量消融。
V11_VARIANTS = {
    "bea11": {"dist_gate_idx": (3,)},
    "bea11a": {"dist_gate_idx": (2, 3)},
    "bea11_nodpc": {"dist_gate_idx": (3,), "with_dpc": False},
    "bea11_noeca": {"dist_gate_idx": (3,), "with_eca": False},
    "bea11_nobnd": {"dist_gate_idx": (3,), "with_bnd_head": False},
}
# v12：v11 + 轻量多尺度上下文（挂在 enc[3] 输出 20×20，非瓶颈 10×10）
V12_VARIANTS = {
    "bea12": {"with_msl": True},
    "bea12_nomsl": {"with_msl": False},
}
# ResU-Net + DPC：把 v11 的核心机制迁到当前最强骨架（三维 19 胜 0 负）上
#   resunet_dist = 距离头 + 距离监督，无 DPC（隔离辅助任务贡献）
#   resunet_dpc  = 再加 DPC（隔离 DPC 净效应）
RESDPC_VARIANTS = {
    "resunet_dist": {"with_out_dist": True, "with_dpc": False},
    "resunet_dpc": {"with_out_dist": True, "with_dpc": True},
    "resunet_dpcb": {"with_out_dist": True, "with_dpc": True, "with_bnd_head": True},
    # v13：+ 末端通道-空间注意力（out 之前，唯一不被后续 IN 处理的位置）
    "res_attn": {"with_out_dist": True, "with_dpc": True, "with_attn": True},
    "res_attn_nd": {"with_out_dist": True, "with_dpc": False, "with_attn": True},
    # v13c：注意力去均值（禁止整体增益，只保留空间选择）
    "res_attn_c": {"with_out_dist": True, "with_dpc": True, "with_attn": True,
                   "attn_center": True},
    # 纯 ResU-Net，但走 ResUNetDPC 的 forward（支持 return_aux），
    # 供 train_v12_bg.py（空片混采样）使用；与 resunet 权重完全等价
    "resunet_plain": {"with_out_dist": False, "with_dpc": False},
}


def build_model(arch: str, in_channels: int = 3, num_classes: int = 2):
    """'bea' → v2；'bea4*' → v4；'bea5*' → v5；'bea6/7' → v6/v7；'bea8*' → v8；'bea9*' → v9；'bea11*' → v11"""
    arch = arch.lower()
    if arch in RESDPC_VARIANTS:
        from resunet_dpc import build_resunet_dpc
        return build_resunet_dpc(in_channels=in_channels, num_classes=num_classes,
                                 **RESDPC_VARIANTS[arch])
    if arch in V12_VARIANTS:
        from bea_unet_v12 import build_v12
        return build_v12(in_channels=in_channels, num_classes=num_classes,
                         **V12_VARIANTS[arch])
    if arch in V11_VARIANTS:
        from bea_unet_v11 import build_v11
        return build_v11(in_channels=in_channels, num_classes=num_classes,
                         **V11_VARIANTS[arch])
    if arch in V9_VARIANTS:
        from bea_unet_v9 import build_v9
        return build_v9(in_channels=in_channels, num_classes=num_classes,
                        dist_gate_idx=V9_VARIANTS[arch])
    if arch in V8_VARIANTS:
        from bea_unet_v8 import build_v8
        return build_v8(in_channels=in_channels, num_classes=num_classes,
                        dist_gate_idx=V8_VARIANTS[arch])
    if arch in V7_VARIANTS:
        from bea_unet_v7 import build_v7
        return build_v7(in_channels=in_channels, num_classes=num_classes,
                        dist_gate_idx=V7_VARIANTS[arch])
    if arch in V6_VARIANTS:
        from bea_unet_v6 import build_v6
        return build_v6(in_channels=in_channels, num_classes=num_classes,
                        dist_gate_idx=V6_VARIANTS[arch])
    if arch in V5_VARIANTS:
        from bea_unet_v5 import build_v5
        return build_v5(in_channels=in_channels, num_classes=num_classes,
                        dist_gate_idx=V5_VARIANTS[arch])
    if arch in V4_VARIANTS:
        from bea_unet_v4 import build_v4
        return build_v4(V4_VARIANTS[arch], in_channels=in_channels, num_classes=num_classes)
    if arch in ("bea", "bea_unet", "beaunet"):
        from bea_unet_v2 import BEAUNetV2
        return BEAUNetV2(in_channels=in_channels, num_classes=num_classes)
    if arch not in REGISTRY:
        raise ValueError(f"未知架构 {arch}")
    return REGISTRY[arch](in_channels=in_channels, num_classes=num_classes)


if __name__ == "__main__":
    for a in list(REGISTRY) + ["bea"]:
        m = build_model(a, 3)
        n = sum(p.numel() for p in m.parameters())
        x = torch.randn(2, 3, 256, 256)
        with torch.no_grad():
            y = m(x)
        print(f"{LABELS[a]:<18} 参数量 {n/1e6:6.3f} M | 输出 {tuple(y.shape)}")
