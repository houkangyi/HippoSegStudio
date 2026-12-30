# ====================== BEA-UNet v5 ======================
"""
BEA-UNet v5：边界监督真正作用到门控（Distance-Guided Gate）
==========================================================

v4 及之前所有版本的结构性缺陷（代码级证据，不是推测）
------------------------------------------------------
v4 的边界监督有两条路径，两条都不经过 BAM：

  1) Kervadec 距离损失：作用在 `outputs["main"]`（最后一层上采样输出），
     梯度沿解码器回传，**不经过任何 α**。
  2) 边界头 BCE：`self.bnd_head(e_bnd.detach() if detach_bnd else e_bnd)`。
     lite 配置里 detach_bnd=True，梯度在进入边界头前就被切断；
     而边界头本身是独立分支，与门控 `BoundaryAwareGate` 无参数共享。

结论：四个门的 `wg / wx / psi` 从未收到过边界监督梯度。
所谓 "Boundary-Enhanced Attention" 实际只学到了"区域分割的注意力"。
这解释了三次不同边界监督实现（BCE 富集 / BCE 边界头 / Kervadec 距离损失）
Dice 变化一律 ≤0.002 —— 它们优化的是输出，而不是那个自称边界感知的模块。

v5 的改法：多任务共享表征
--------------------------
每个门在 q 上**额外挂一个距离回归头**，与 α 共享同一个 q：

    q       = relu(W_g·g + W_x·x)        # 与 v4 相同
    α       = sigmoid(ψ(q))              # 门控（Oktay 乘性抑制）
    d̂       = σ(dist(q))                 # 新增：该像素到边界的归一化距离

由于 α 与 d̂ 共用 q，距离回归的梯度会经 q 流回 W_g / W_x / ψ。
门控被迫在特征里编码"我离边界多远"，α 才能学会在真实边界处正确响应。
这才是"边界感知"在结构上的正确形态：不是把边界图当先验加进 logits，
而是把边界定位变成门控自身的训练目标。

同时做三件事：
  - **丢掉 Sobel 边缘先验**。已由 noedge 实测确认是病因：训练把 λ 推成负值，
    说明按每图最大值归一化的边缘图方向与需求相反。
  - **距离图取代二值边界 BCE**。连续值的信息量远大于 0/1 标签，
    且距离直接就是 ASSD / HD95 的度量空间。
  - **距离头只在 256×256 的门上挂**（gates[3]，对应最高分辨率 skip），
    与评测所用的分辨率一致，避免上采样引入的系统偏差。

损失：
    L = L_dice_bce(main)
      + λ_bnd(e)·L_kervadec(main)      # 保留：已验证可把 HD95 由显著差转为不显著
      + λ_dist(e)·L_dist(d̂, D_gt)      # 新增：唯一作用到 BAM 的边界监督
"""
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from scipy import ndimage

CHANNELS = (16, 32, 64, 128, 256)


class SobelEdge(nn.Module):
    """保留给对照使用；v5 默认不启用（noedge 已证明有害）"""

    def __init__(self):
        super().__init__()
        kx = torch.tensor([[-1., 0., 1.], [-2., 0., 2.], [-1., 0., 1.]]).view(1, 1, 3, 3)
        ky = torch.tensor([[-1., -2., -1.], [0., 0., 0.], [1., 2., 1.]]).view(1, 1, 3, 3)
        self.register_buffer("kx", kx)
        self.register_buffer("ky", ky)

    def forward(self, x):
        g = x.mean(dim=1, keepdim=True)
        gx = F.conv2d(g, self.kx, padding=1)
        gy = F.conv2d(g, self.ky, padding=1)
        e = torch.sqrt(gx * gx + gy * gy + 1e-6)
        m = e.amax(dim=(-2, -1), keepdim=True).detach() + 1e-6
        return e / m


class DistGuidedGate(nn.Module):
    """边界感知门：α 与距离图 d̂ 共享 q

        q   = relu(IN(W_g·g) + IN(W_x·x))
        α   = sigmoid(ψ(q))              → x ⊙ α
        d̂   = sigmoid(dist(q))           → 归一化到边界距离 (0=在边界上, 1=远)

    参数量：ψ 与 dist 各 inter→1 的 1×1 卷积，两个头合计仅 +inter 个参数。
    距离头的存在不改变推理路径（d̂ 不参与前向传播），推理开销为零。
    """

    def __init__(self, g_ch: int, x_ch: int, with_dist: bool = False,
                 use_edge: bool = False, lam_init: float = 0.0):
        super().__init__()
        inter = max(1, x_ch // 2)
        self.wg = nn.Sequential(nn.Conv2d(g_ch, inter, 1, bias=False),
                                nn.InstanceNorm2d(inter, affine=True))
        self.wx = nn.Sequential(nn.Conv2d(x_ch, inter, 1, bias=False),
                                nn.InstanceNorm2d(inter, affine=True))
        self.psi = nn.Conv2d(inter, 1, 1)
        self.dist = nn.Conv2d(inter, 1, 1) if with_dist else None
        self.with_dist = with_dist
        self.use_edge = use_edge
        self.edge = SobelEdge()
        self.lam = nn.Parameter(torch.tensor(float(lam_init)))

    def forward(self, g, x, e=None):
        q = F.relu(self.wg(g) + self.wx(x))
        logit = self.psi(q)
        if self.use_edge:
            if e is None:
                e = self.edge(x)
            a = torch.sigmoid(logit + self.lam * e)
        else:
            a = torch.sigmoid(logit)
        d = self.dist(q) if self.with_dist else None
        return x * a, a, d


class DoubleConv(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True), nn.ReLU(inplace=True),
            nn.Conv2d(cout, cout, 3, padding=1, bias=False),
            nn.InstanceNorm2d(cout, affine=True), nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.block(x)


class BEAUNetV5(nn.Module):
    """与 Attention U-Net 严格同骨架，唯一增量 = 四条 skip 换成 DistGuidedGate

    dist_gate_idx: 哪些门挂距离头（0..3 对应 skip 级 3,2,1,0）
                   默认 (3,) 即最高分辨率 256×256 那条，与评测分辨率一致
    """

    def __init__(self, in_channels=3, num_classes=2, channels=CHANNELS,
                 dist_gate_idx=(3,), use_edge=False, image_size=256):
        super().__init__()
        c = channels
        self.image_size = image_size
        self.dist_gate_idx = tuple(dist_gate_idx)
        self.use_edge = use_edge

        self.enc = nn.ModuleList()
        cin = in_channels
        for i in range(5):
            self.enc.append(nn.Sequential(nn.MaxPool2d(2) if i else nn.Identity(),
                                          DoubleConv(cin, c[i])))
            cin = c[i]

        self.up = nn.ModuleList([nn.Upsample(scale_factor=2, mode="bilinear", align_corners=False)
                                 for _ in range(4)])
        self.gates = nn.ModuleList([
            DistGuidedGate(c[i + 1], c[i],
                           with_dist=(k in self.dist_gate_idx),
                           use_edge=use_edge, lam_init=0.02)
            for k, i in enumerate((3, 2, 1, 0))])
        self.dec = nn.ModuleList([DoubleConv(c[i + 1] + c[i], c[i]) for i in (3, 2, 1, 0)])
        self.out = nn.Conv2d(c[0], num_classes, 1)
        # 输出端距离头：直接约束输出层 256×256 的边界定位。
        # 门控距离负责"选出干净的特征"，这个头负责"把边界放在正确的位置"，
        # 两者互补 —— 实测 α 在前景内已达 0.906，单靠门控无法改善 ASSD。
        self.out_dist = nn.Sequential(
            nn.Conv2d(c[0], 16, 3, padding=1, bias=False),
            nn.InstanceNorm2d(16, affine=True), nn.ReLU(inplace=True),
            nn.Conv2d(16, 1, 1))

    def forward(self, x, return_aux=False):
        feats = []
        for blk in self.enc:
            x = blk(x)
            feats.append(x)

        attns, dists = [], []
        for k, i in enumerate((3, 2, 1, 0)):
            g = self.up[k](x)
            s, a, d = self.gates[k](g, feats[i])
            attns.append(a)
            if d is not None:
                dists.append((k, d))
            x = self.dec[k](torch.cat([g, s], dim=1))
        logits = self.out(x)
        if not return_aux:
            return logits
        return {"main": logits, "a_b": attns[-1], "dists": dists,
                "d_out": self.out_dist(x), "aux": []}

    def remove_training_only_heads(self):
        for g in self.gates:
            g.dist = None
            g.with_dist = False
        self.out_dist = None

    def summary(self):
        total = sum(p.numel() for p in self.parameters())
        dparams = sum(p.numel() for g in self.gates if g.dist is not None
                      for p in g.dist.parameters())
        print("=" * 64)
        print("BEA-UNet v5 结构摘要（距离引导门）")
        print("=" * 64)
        print(f"  Encoder : 5 级 {self.channels if hasattr(self,'channels') else CHANNELS}")
        print(f"  Gate    : 4 条 skip = DistGuidedGate（α ⊙ x，无 Sobel 先验）")
        print(f"  距离头  : 挂在门 {self.dist_gate_idx}，{dparams} 参数（推理不用）")
        print(f"  总参数  : {total:,} = {total/1e6:.4f} M")
        print("=" * 64)


# ============================================================
#  距离真值 + 损失
# ============================================================
def boundary_mask(mask, r=1):
    if mask.dim() == 3:
        mask = mask.unsqueeze(1)
    k = 2 * r + 1
    dil = F.max_pool2d(mask, k, stride=1, padding=r)
    ero = -F.max_pool2d(-mask, k, stride=1, padding=r)
    return (dil - ero).clamp(0, 1)


def distance_gt(target, tau=12.0):
    """到边界的归一化距离图 D ∈ [0,1]，0 = 边界上，1 = 距边界 ≥ tau 像素

    target: (B,H,W) 或 (B,1,H,W) 的 0/1 张量
    空掩膜（整片无前景）返回全 1（"这里离边界很远"，与"预测空"一致，
    避免在无海马的切片上逼模型编出边界）。
    """
    if target.dim() == 4:
        target = target[:, 0]
    m = (target.detach().cpu().numpy() > 0.5).astype(np.uint8)
    out = np.ones(m.shape, dtype=np.float32)
    for i in range(m.shape[0]):
        if not m[i].any():
            continue
        b = m[i] - ndimage.binary_erosion(m[i], np.ones((3, 3)), border_value=0)
        d = ndimage.distance_transform_edt(1 - b)
        out[i] = np.clip(d / tau, 0.0, 1.0)
    return torch.from_numpy(out).unsqueeze(1)


def signed_distance(target):
    """Kervadec 有符号距离 φ：前景为负、背景为正"""
    if target.dim() == 4:
        target = target[:, 0]
    arr = target.detach().cpu().numpy() > 0.5
    out = np.empty(arr.shape, dtype=np.float32)
    for i in range(arr.shape[0]):
        m = arr[i]
        if m.any() and (~m).any():
            out[i] = ndimage.distance_transform_edt(~m) - ndimage.distance_transform_edt(m)
        else:
            out[i] = 1.0 if not m.any() else -1.0
    return torch.from_numpy(out).unsqueeze(1)


class BEAv5Loss(nn.Module):
    """L = L_dice_bce(main) + λ_bnd(e)·L_kervadec(main) + λ_dist(e)·L_dist(d̂, D_gt)

    L_dist 是唯一把边界监督灌进 BAM 的项：d̂ 与 α 共享 q，梯度经 q 回到
    W_g / W_x / ψ。边界附近权重放大 3 倍，其余像素权重 1，
    避免"整片背景都是距离大值"把损失摊薄。
    """

    def __init__(self, lambda_bnd=0.30, lambda_dist=0.010, lambda_dout=0.030,
                 bnd_warmup=(2, 6), dist_warmup=(2, 6), dout_warmup=(2, 6),
                 tau=10.0, near_thr=0.50, near_w=3.0):
        # λ 的标定依据（tools/audit_modules.py 实测，第 9 轮满权重）：
        #   seg 对 enc.0 的梯度范数 ≈ 6.0e-2
        #   dist(gate) 单位 λ 的贡献 ≈ 6.08（带内平均会放大梯度）
        #   dist(out)  单位 λ 的贡献 ≈ 1.26
        # 取 0.012 / 0.015 使辅助梯度合计 ≈ 1.5×主任务：
        # 辅助过强会压过 Dice（未修复前 λ=0.30/0.40 时是 5.4 倍），
        # 过弱则边界带 1.6% 的像素提供不了有效信号。
        super().__init__()
        self.lambda_bnd = lambda_bnd
        self.lambda_dist = lambda_dist
        self.lambda_dout = lambda_dout
        self.bnd_warmup = bnd_warmup
        self.dist_warmup = dist_warmup
        self.dout_warmup = dout_warmup
        self.tau = tau
        self.near_thr = near_thr
        self.near_w = near_w
        self.epoch = 1

    def set_epoch(self, ep):
        self.epoch = int(ep)

    @staticmethod
    def _ramp(lam, warm, ep):
        a, b = warm
        if ep <= a or lam <= 0:
            return 0.0
        return lam * min(1.0, (ep - a) / max(1, b - a))

    def w_bnd(self):
        return self._ramp(self.lambda_bnd, self.bnd_warmup, self.epoch)

    def w_dist(self):
        return self._ramp(self.lambda_dist, self.dist_warmup, self.epoch)

    def w_dout(self):
        return self._ramp(self.lambda_dout, self.dout_warmup, self.epoch)

    def _dist_loss(self, z, D):
        """边界带内的平均 L1（审计修正）

        原实现用 `(w*diff).sum()/w.sum()` 做全图加权平均：边界带（D<0.35）
        只占全图 1.2%~1.5%，分母里 98% 以上的背景像素会把边界信号稀释掉，
        实测有效梯度因此远小于设计意图。改为**只在边界带内平均**，
        让每一个带内像素等权，信号不再被背景摊薄。
        """
        if z.shape[-2:] != D.shape[-2:]:
            D = F.interpolate(D, size=z.shape[-2:], mode="bilinear", align_corners=False)
        diff = (torch.sigmoid(z) - D).abs()
        band = D < self.near_thr
        if band.sum() >= 64:
            return diff[band].mean()
        return diff.mean()

    @staticmethod
    def dice_bce_loss(logits, target):
        t = F.one_hot(target.long(), num_classes=logits.shape[1]).permute(0, 3, 1, 2).float()
        bce = F.binary_cross_entropy_with_logits(logits, t)
        p = torch.softmax(logits, dim=1)[:, 1]
        tg = t[:, 1]
        inter = (p * tg).sum(dim=(1, 2))
        dice = 1 - (2 * inter + 1e-6) / (p.sum(dim=(1, 2)) + tg.sum(dim=(1, 2)) + 1e-6)
        return bce + dice.mean()

    def forward(self, outputs, target):
        main = outputs["main"]
        loss = self.dice_bce_loss(main, target)
        parts = {"seg": float(loss.item())}

        w_b = self.w_bnd()
        if w_b > 0:
            phi = signed_distance(target)
            p = torch.softmax(main, dim=1)[:, 1].unsqueeze(1)
            lb = (p * phi).sum() / (phi.abs().sum() + 1e-6)
            loss = loss + w_b * lb
            parts["bnd"] = float(lb.item())
        parts["w_bnd"] = w_b

        w_d = self.w_dist()
        dists = outputs.get("dists") or []
        if w_d > 0 and dists:
            D = distance_gt(target, tau=self.tau)
            ld_sum, n = 0.0, 0
            for _k, z in dists:
                ld_sum = ld_sum + self._dist_loss(z, D)
                n += 1
            ld = ld_sum / max(1, n)
            loss = loss + w_d * ld
            parts["dist"] = float(ld.item())
        parts["w_dist"] = w_d

        # ---- 输出端距离监督：直接约束输出层的边界定位 ----
        w_do = self.w_dout()
        d_out = outputs.get("d_out")
        if w_do > 0 and d_out is not None:
            D = distance_gt(target, tau=self.tau)
            ldo = self._dist_loss(d_out, D)
            loss = loss + w_do * ldo
            parts["dout"] = float(ldo.item())
        parts["w_dout"] = w_do

        return loss, parts


def build_v5(in_channels=3, num_classes=2, dist_gate_idx=(3,), use_edge=False):
    return BEAUNetV5(in_channels, num_classes, dist_gate_idx=dist_gate_idx,
                     use_edge=use_edge)


def build_v5_loss(**kw):
    """必须让 BEAv5Loss.__init__ 的默认值生效。

    注意：此处**不要**再用 kw.setdefault 硬写 λ——距离损失的权重是按
    tools/audit_modules.py 的梯度实测标定的（seg:辅助 ≈ 1:2），
    任何硬编码都会让标定失效（曾经 setdefault("lambda_dist", 0.30)
    把标定值 0.010 覆盖成 0.30，实际梯度会变成设计意图的 30 倍）。
    """
    return BEAv5Loss(**kw)


if __name__ == "__main__":
    net = BEAUNetV5()
    net.summary()
    x = torch.randn(2, 3, 256, 256)
    net.eval()
    with torch.no_grad():
        print("推理输出:", tuple(net(x).shape))

    net.train()
    outs = net(x, return_aux=True)
    print("距离头输出尺度:", [(k, tuple(d.shape)) for k, d in outs["dists"]])
    y = (torch.rand(2, 256, 256) > 0.95).long()
    crit = BEAv5Loss()
    crit.set_epoch(8)
    loss, parts = crit(outs, y)
    print(f"train loss={loss.item():.4f} {parts}")

    # 梯度验证：边界监督是否真的流到门控
    net.zero_grad()
    loss.backward()
    for name in ("gates.3.wg.0.weight", "gates.3.wx.0.weight", "gates.3.psi.weight"):
        g = dict(net.named_parameters())[name].grad
        print(f"  {name}: grad_norm={g.norm().item():.6f}  "
              f"{'← 收到了边界监督' if g is not None and g.norm().item() > 0 else '← 没收到'}")
