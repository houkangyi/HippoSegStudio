# ====================== BEA-UNet（最终版，论文第三章主模型） ======================
"""
BEA-UNet Final = Attention U-Net 骨架
               + V5 距离引导注意力门（DistGuidedGate，仅最高分辨率 skip）
               + 双分支边界回归（Gate Dist 1x1 + Out Dist 3x3-IN-ReLU-1x1）
               + V11 距离-概率校准（DPC：z1' = z1 + kappa*(1 - 2*D_out)）

严格按论文最终配置（2026-12-17 用户确认）：
  - 编码器 5 级 16/32/64/128/256，解码器 4 级 128/64/32/16（DoubleConv = 2x(3x3 + IN + ReLU)）
  - 最高分辨率跳连（gates[3]，160×160）挂 DistGuidedGate（with_dist=True）
  - 其余三条跳连为普通注意力门（同一实现，不挂距离头）
  - 门控距离头 Gate Dist : 1×1 Conv（inter -> 1）【仅训练期使用，推理移除】
  - 输出距离头 Out Dist  : 3×3 Conv(16->16, bias=False) + IN + ReLU + 1×1 Conv(16->1)
  - 主分割头              : 1×1 Conv(16 -> 2)
  - DPC                  : 仅对前景 logit 通道加 kappa*(1 - 2*sigmoid(out_dist))，
                           背景 logit 通道 z0 不变；kappa 为可学习标量，初值 0.5
  - 推理阶段移除 Gate Dist，保留 Out Dist 与 DPC
  - 不包含 v11 的 ECA、bnd_head、距离直接耦合门控（alpha = sigmoid(psi(q))，无 gamma 项）

消融变体（同一实现 + 开关，model_zoo 注册）：
  bea_final      (A6) DG + OutDist + DPC   —— 最终完整模型
  bea_final_a5   (A5) OutDist + DPC（无 DG）
  bea_final_a4   (A4) DG + OutDist（无 DPC）
  bea_final_a3   (A3) OutDist only（无 DG、无 DPC）
  bea_final_a2   (A2) DG only（无 OutDist、无 DPC）
  A1 = Attention U-Net（对照基线，model_zoo 的 attnunet，不在此文件）

距离头前向输出为 logit；概率距离图 d_hat = sigmoid(logit)，由损失函数
（scripts/train_final_mdd.py 的 signed 模式）与 DPC 内部计算 sigmoid。
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

CHANNELS = (16, 32, 64, 128, 256)


class DistGuidedGate(nn.Module):
    """V5 距离引导门：alpha 与距离预测共享中间特征 q

        q     = ReLU(IN(Wg·g) + IN(Wx·x))
        alpha = sigmoid(psi(q))                # 注意力权重（无距离耦合项）
        d     = dist(q)  (1×1 Conv, inter->1)  # 距离 logit（仅训练期，且仅带距离头的门）

    with_dist=False 时等价于普通 Attention Gate（Oktay 加法门）。
    """

    def __init__(self, g_ch: int, x_ch: int, with_dist: bool = False):
        super().__init__()
        inter = max(1, x_ch // 2)
        self.wg = nn.Sequential(
            nn.Conv2d(g_ch, inter, 1, bias=False),
            nn.InstanceNorm2d(inter, affine=True),
        )
        self.wx = nn.Sequential(
            nn.Conv2d(x_ch, inter, 1, bias=False),
            nn.InstanceNorm2d(inter, affine=True),
        )
        self.psi = nn.Conv2d(inter, 1, 1)
        self.dist = nn.Conv2d(inter, 1, 1) if with_dist else None
        self.with_dist = bool(with_dist)

    def forward(self, g, x):
        q = F.relu(self.wg(g) + self.wx(x))
        a = torch.sigmoid(self.psi(q))
        d = self.dist(q) if self.dist is not None else None
        return x * a, a, d

    def drop_dist(self):
        self.dist = None
        self.with_dist = False


class DoubleConv(nn.Module):
    """2 × (3×3 Conv -> IN -> ReLU)，与 Attention U-Net 基线严格一致"""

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


class BEAUNetFinal(nn.Module):
    def __init__(self, in_channels: int = 3, num_classes: int = 2,
                 channels=CHANNELS, gate_dist_idx=(3,),
                 with_out_dist: bool = True, with_dpc: bool = True,
                 kappa_init: float = 0.5):
        super().__init__()
        c = channels
        self.gate_dist_idx = tuple(gate_dist_idx)
        self.with_out_dist = bool(with_out_dist)
        self.with_dpc = bool(with_dpc and with_out_dist)
        self.num_classes = num_classes

        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(
                nn.MaxPool2d(2) if i else nn.Identity(),
                DoubleConv(cin, c[i]),
            ))
            cin = c[i]

        self.up = nn.ModuleList([
            nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
            for _ in range(4)
        ])
        self.gates = nn.ModuleList([
            DistGuidedGate(c[i + 1], c[i], with_dist=(k in self.gate_dist_idx))
            for k, i in enumerate((3, 2, 1, 0))
        ])
        self.dec = nn.ModuleList([
            DoubleConv(c[i + 1] + c[i], c[i]) for i in (3, 2, 1, 0)
        ])

        self.out = nn.Conv2d(c[0], num_classes, 1)
        self.out_dist = nn.Sequential(
            nn.Conv2d(c[0], 16, 3, padding=1, bias=False),
            nn.InstanceNorm2d(16, affine=True),
            nn.ReLU(inplace=True),
            nn.Conv2d(16, 1, 1),
        ) if self.with_out_dist else None
        self.kappa = nn.Parameter(torch.tensor(float(kappa_init))) if self.with_dpc else None

    def forward(self, x, return_aux: bool = False):
        feats = []
        for blk in self.enc:
            x = blk(x)
            feats.append(x)

        attns, dists = [], []
        for k, i in enumerate((3, 2, 1, 0)):
            g = self.up[k](x)
            s, a, d = self.gates[k](g, feats[i])
            if a is not None:
                attns.append(a)
            if d is not None:
                dists.append((k, d))
            x = self.dec[k](torch.cat([g, s], dim=1))

        logits = self.out(x)
        d_out = self.out_dist(x) if self.out_dist is not None else None

        if self.with_dpc:
            # DPC：仅校准前景通道，背景通道不变
            d_hat = torch.sigmoid(d_out)
            bias = self.kappa * (1.0 - 2.0 * d_hat)
            add = torch.zeros_like(logits)
            add[:, 1:2] = bias
            logits = logits + add

        if not return_aux:
            return logits
        return {
            "main": logits,
            "a_b": attns[-1] if attns else None,
            "dists": dists,
            "d_out": d_out,
            "aux": [],
        }

    def drop_gate_dist(self):
        """推理阶段移除门控距离头（Gate Dist），Out Dist 与 DPC 保留。"""
        for g in self.gates:
            if g.dist is not None:
                g.drop_dist()


def build_final(in_channels: int = 3, num_classes: int = 2,
                gate_dist_idx=(3,), with_out_dist: bool = True,
                with_dpc: bool = True):
    return BEAUNetFinal(in_channels=in_channels, num_classes=num_classes,
                        gate_dist_idx=gate_dist_idx, with_out_dist=with_out_dist,
                        with_dpc=with_dpc)


if __name__ == "__main__":
    torch.manual_seed(0)
    variants = {
        "A2 DG only": dict(gate_dist_idx=(3,), with_out_dist=False, with_dpc=False),
        "A3 OutDist only": dict(gate_dist_idx=(), with_out_dist=True, with_dpc=False),
        "A4 DG+OutDist": dict(gate_dist_idx=(3,), with_out_dist=True, with_dpc=False),
        "A5 OutDist+DPC": dict(gate_dist_idx=(), with_out_dist=True, with_dpc=True),
        "A6 Full": dict(gate_dist_idx=(3,), with_out_dist=True, with_dpc=True),
    }
    for name, kw in variants.items():
        m = BEAUNetFinal(**kw)
        n_tr = sum(p.numel() for p in m.parameters())
        x = torch.randn(2, 3, 160, 160)
        out = m(x, return_aux=True)
        print(f"{name:16s} train_params={n_tr:,} main={tuple(out['main'].shape)} "
              f"dists={len(out['dists'])} d_out={None if out['d_out'] is None else tuple(out['d_out'].shape)}")
        if "A6" in name:
            m.eval()
            with torch.no_grad():
                y0 = m(x)
            m.drop_gate_dist()
            n_inf = sum(p.numel() for p in m.parameters())
            with torch.no_grad():
                y1 = m(x)
            print(f"  推理参数（移除 Gate Dist 后）={n_inf:,} | 移除前后输出一致: {torch.allclose(y0, y1)}")
            print(f"  训练参数-推理参数 = {n_tr - n_inf} (Gate Dist 1×1 Conv inter=8 -> 8+1=9)")
            # DPC 方向自检
            m2 = BEAUNetFinal(gate_dist_idx=(3,), with_out_dist=True, with_dpc=False)
            m2.load_state_dict({k: v for k, v in m.state_dict().items()
                                if not k.startswith('kappa')}, strict=False)
            m3 = BEAUNetFinal(gate_dist_idx=(3,), with_out_dist=True, with_dpc=True)
            # 同一权重构造无 DPC 版本，比较 logits
            m4 = BEAUNetFinal(gate_dist_idx=(3,), with_out_dist=True, with_dpc=False)
            m4.load_state_dict({k: v for k, v in m.state_dict().items()
                                if not k.startswith('kappa')}, strict=False)
            m.train(); m4.train()
            out6 = m(x, return_aux=True)
            out4 = m4(x, return_aux=True)
            diff = (out6['main'] - out4['main'])
            print(f"  DPC 仅改变前景通道: bg通道最大差 {diff[:,0:1].abs().max().item():.2e}, "
                  f"fg通道最大差 {diff[:,1:2].abs().max().item():.4f}, kappa={m.kappa.item():.3f}")
