# 生成毕业论文第五章示意图（依据系统实际代码结构绘制，非界面截图）
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Ellipse, Circle, Rectangle, Polygon

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_shots")
os.makedirs(OUT, exist_ok=True)

TEAL = "#0f766e"; TEAL_L = "#ccfbf1"; SLATE = "#334155"; SLATE_L = "#f1f5f9"
BLUE = "#1d4ed8"; BLUE_L = "#dbeafe"; AMBER = "#b45309"; AMBER_L = "#fef3c7"
ROSE = "#be123c"; ROSE_L = "#ffe4e6"; GREEN = "#15803d"; GREEN_L = "#dcfce7"
MUTED = "#64748b"; LINE = "#475569"


def tbox(ax, x, y, w, h, text, fc=SLATE_L, ec="#cbd5e1", fs=10.5, bold=False, color="#0f172a", lw=1.2, r=0.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0.02,rounding_size={r}",
                                linewidth=lw, edgecolor=ec, facecolor=fc, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            color=color, fontweight="bold" if bold else "normal", linespacing=1.45, zorder=3)


def arrow(ax, p1, p2, text="", color=LINE, lw=1.5, rad=0.0, fs=9, style="-|>", lw2=1.0, tpos=0.5, toff=(0, 1.2)):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=13, linewidth=lw,
                                 color=color, connectionstyle=f"arc3,rad={rad}", zorder=1,
                                 shrinkA=1, shrinkB=1))
    if text:
        tx = p1[0] + (p2[0] - p1[0]) * tpos + toff[0]
        ty = p1[1] + (p2[1] - p1[1]) * tpos + toff[1]
        ax.text(tx, ty, text, ha="center", va="center", fontsize=fs, color=color,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.92), zorder=4)


def frame(w=14, h=8.5, xlim=100, ylim=60):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, xlim); ax.set_ylim(0, ylim); ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


def save(fig, name):
    p = os.path.join(OUT, name)
    fig.savefig(p, dpi=220, facecolor="white", bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    print("saved", p)


def actor(ax, x, y, label, color=SLATE, fs=10.5):
    ax.add_patch(Circle((x, y + 4.6), 1.0, facecolor="white", edgecolor=color, lw=1.8, zorder=4))
    ax.plot([x, x], [y + 3.6, y + 0.8], color=color, lw=1.8, zorder=4)
    ax.plot([x - 1.8, x + 1.8], [y + 2.8, y + 2.8], color=color, lw=1.8, zorder=4)
    ax.plot([x, x - 1.4], [y + 0.8, y - 0.9], color=color, lw=1.8, zorder=4)
    ax.plot([x, x + 1.4], [y + 0.8, y - 0.9], color=color, lw=1.8, zorder=4)
    ax.text(x, y - 2.2, label, ha="center", va="top", fontsize=fs, color=color, linespacing=1.3)


# ============ 图 5-1 系统用例图 ============
fig, ax = frame(13.5, 9.2, ylim=60)
ax.add_patch(FancyBboxPatch((22, 3), 56, 55, boxstyle="round,pad=0.2,rounding_size=1.0",
                            fill=False, edgecolor=TEAL, lw=1.6))
ax.text(50, 56.0, "HippoSeg Studio 海马体分割与形态量化分析系统", ha="center", va="center",
        fontsize=12.5, fontweight="bold", color=TEAL)
use_cases = [
    (51, 50.5, "导入 2D 切片 / 3D NIfTI 影像"),
    (51, 44.0, "管理病例信息（预览 / 编辑 / 删除）"),
    (51, 37.0, "提交自动分割队列并查看进度 / 异常"),
    (51, 29.5, "查看 2D 叠加图、3D 三视图与交互模型"),
    (51, 22.0, "查看形态量化指标并下载 PDF / HTML 报告"),
    (51, 14.0, "抑郁脑影像智能问答（本地 / 外部 API）"),
    (51, 7.0, "系统设置（修改密码 / 领域模型配置）"),
]
for x, y, txt in use_cases:
    w = 40 if len(txt) > 18 else 32
    ax.add_patch(Ellipse((x, y), w, 4.9, facecolor=TEAL_L, edgecolor=TEAL, lw=1.2, zorder=2))
    ax.text(x, y, txt, ha="center", va="center", fontsize=9.2, color="#134e4a", zorder=3)
actor(ax, 10, 30, "研究者 /\n课题操作者")
for _, y, _ in use_cases:
    arrow(ax, (13.2, 34.5), (43, y), style="-", lw=1.0, color="#64748b")
actor(ax, 89, 42, "外部大模型 API\n（可选）", color=AMBER)
actor(ax, 89, 9, "系统管理员\n（本机）", color=MUTED)
arrow(ax, (86.4, 46), (71.2, 15.6), color=AMBER, lw=1.5, rad=0.08)
ax.text(86, 30, "HTTPS 请求\n（仅在用户显式启用后）", fontsize=8.5, color=AMBER, ha="center",
        bbox=dict(boxstyle="round,pad=0.35", fc=AMBER_L, ec="#fcd34d"), linespacing=1.4)
arrow(ax, (86.4, 13), (68, 7), color=MUTED, lw=1.2, rad=-0.12)
ax.text(84, 55, "说明：外部大模型为可选增强；\n默认使用离线本地领域推理，\n不联网、无需 API Key。", fontsize=8.5, color=AMBER,
        bbox=dict(boxstyle="round,pad=0.45", fc=AMBER_L, ec="#fcd34d"), va="center", ha="center", linespacing=1.5)
save(fig, "fig1_usecase.png")

# ============ 图 5-2 系统总体架构图 ============
fig, ax = frame(14.5, 9.2, xlim=102, ylim=76)
# 用户层
ax.add_patch(FancyBboxPatch((2, 65), 76, 8, boxstyle="round,pad=0.15,rounding_size=0.8",
                            facecolor=TEAL_L, edgecolor=TEAL, lw=1.5))
ax.text(5, 69, "用户层", fontsize=11, fontweight="bold", color=TEAL, va="center")
ax.text(52, 69, "浏览器（本机 127.0.0.1）\n单页前端 index.html + app.js + style.css + viewer3d.html（three.js r128 / OrbitControls）",
        ha="center", va="center", fontsize=8.8, color="#0f172a", linespacing=1.5)
# 外部 LLM
ax.add_patch(FancyBboxPatch((81, 63), 19, 10, boxstyle="round,pad=0.15,rounding_size=0.7",
                            facecolor=AMBER_L, edgecolor=AMBER, lw=1.4, linestyle="--"))
ax.text(90.5, 68, "外部大模型 API（可选）\nOpenAI Chat Completions\n（用户启用后经 HTTPS 调用）", ha="center", va="center",
        fontsize=8.4, color=AMBER, linespacing=1.5)
# 服务层
ax.add_patch(FancyBboxPatch((2, 49), 76, 11.5, boxstyle="round,pad=0.15,rounding_size=0.8",
                            facecolor=BLUE_L, edgecolor=BLUE, lw=1.5))
ax.text(5, 57.5, "服务层", fontsize=11, fontweight="bold", color=BLUE, va="center")
ax.text(52, 55.0, "FastAPI + uvicorn：REST API · Cookie 会话认证 · StaticFiles 静态资源\n"
                     "/api/upload · /api/cases · /api/segment · /api/cases/{id}/slice|viewer|mesh|brief|chat · /api/llm/config|test · /api/file",
        ha="center", va="center", fontsize=8.2, color="#0f172a", linespacing=1.65)
# 业务与算法层
ax.add_patch(FancyBboxPatch((2, 24), 76, 21, boxstyle="round,pad=0.15,rounding_size=0.8",
                            facecolor=SLATE_L, edgecolor=SLATE, lw=1.5))
ax.text(5, 42.2, "算法与业务层（Python 模块）", fontsize=11, fontweight="bold", color=SLATE, va="center")
mods = [
    ("数据上传 / 管理", "database.py\nuploads + SQLite\nCRUD"),
    ("任务队列", "jobs.py\n单 worker 线程\n状态/进度"),
    ("2D 分割", "infer2d.py\nAttention U-Net\n左右专用+去碎点"),
    ("3D 分割", "infer3d.py\ninference3d.py\nROI+滑窗+后处理"),
    ("形态量化", "morphology.py\n2D/3D 指标\n不对称指数"),
    ("可视化 / 网格", "visualization.py\nmesh3d.py\n三视图/WebGL"),
    ("报告 / 问答", "report.py\nbrain_llm.py\nHTML·PDF / 问答"),
]
w = 9.6; gap = 0.85; x0 = 3.2
for i, (title, body) in enumerate(mods):
    x = x0 + i * (w + gap)
    ax.add_patch(FancyBboxPatch((x, 28.2), w, 11.8, boxstyle="round,pad=0.08,rounding_size=0.5",
                                facecolor="white", edgecolor="#64748b", lw=1.0, zorder=4))
    ax.text(x + w / 2, 37.2, title, ha="center", va="center", fontsize=8.4, fontweight="bold", color=TEAL, zorder=5)
    ax.text(x + w / 2, 32.3, body, ha="center", va="center", fontsize=7.2, color="#1e293b", linespacing=1.5, zorder=5)
ax.text(40, 26.0, "单 worker 统一调度分割 → 保存结果 → 量化 → 生成报告；静态模块可被 API 与队列复用",
        ha="center", va="center", fontsize=7.7, color=MUTED)
# 模型与运行环境
ax.add_patch(FancyBboxPatch((2, 12), 76, 9.5, boxstyle="round,pad=0.15,rounding_size=0.8",
                            facecolor=GREEN_L, edgecolor=GREEN, lw=1.5))
ax.text(5, 18.5, "模型与运行环境", fontsize=10.5, fontweight="bold", color=GREEN, va="center")
ax.text(52, 16.6, "CPU 版 PyTorch 2.4.1+cpu · MONAI 1.5.2 · NumPy / SciPy / scikit-image / nibabel / matplotlib / Pillow\n"
                     "权重：attnunet_2d_bilateral.pth + attnunet_2d_right.pth · rabunet3d_f1.pth（保留 bea5_mdd_f1.pth / unet3d fallback）",
        ha="center", va="center", fontsize=7.7, color="#0f172a", linespacing=1.55)
# 数据与存储层
ax.add_patch(FancyBboxPatch((2, 1.2), 76, 7.8, boxstyle="round,pad=0.15,rounding_size=0.8",
                            facecolor=AMBER_L, edgecolor=AMBER, lw=1.5))
ax.text(5, 6.7, "数据与存储层", fontsize=10.5, fontweight="bold", color=AMBER, va="center")
ax.text(52, 4.8, "SQLite hipseg.db（cases 表，保存状态/模型/指标 JSON/文件路径）\n"
                     "user_data/：uploads/ · results/<id>/（mask / segmentation.nii.gz / mesh.json / report.html|pdf）· settings.json · 内存 LRU 切片缓存",
        ha="center", va="center", fontsize=7.6, color="#0f172a", linespacing=1.55)
# 层间箭头
arrow(ax, (40, 65), (40, 61.0), "HTTP 请求 / 响应", fs=7.8, tpos=0.5, toff=(12, 0))
arrow(ax, (40, 49), (40, 45.5), "函数调用 / 任务入队", fs=7.8, tpos=0.5, toff=(14, 0))
arrow(ax, (40, 24), (40, 21.8), "模型加载与推理", fs=7.8, tpos=0.5, toff=(11, 0))
arrow(ax, (40, 12), (40, 9.2), "读写数据库 / 文件 / 缓存", fs=7.8, tpos=0.5, toff=(17, 0))
arrow(ax, (78.5, 55), (81, 65), "HTTPS（显式开启）", color=AMBER, fs=7.6, rad=-0.12, tpos=0.5, toff=(6, 1.0))
ax.text(91.5, 44, "部署形态：B/S 架构\n浏览器访问本机服务；\n所有数据保存在本机\nuser_data，默认不上传云端。",
        ha="center", va="center", fontsize=8.6, color=MUTED,
        bbox=dict(boxstyle="round,pad=0.55", fc="#f8fafc", ec="#cbd5e1"), linespacing=1.6)
save(fig, "fig2_architecture.png")

# ============ 图 5-3 系统功能模块图 ============
fig, ax = frame(15.5, 6.2, ylim=58)
ax.set_ylim(21, 58)
ax.add_patch(FancyBboxPatch((4, 49), 92, 7, boxstyle="round,pad=0.2,rounding_size=0.8",
                            facecolor=TEAL, edgecolor=TEAL, lw=1.2))
ax.text(50, 52.5, "HippoSeg Studio 海马体分割与形态量化分析系统（v1.2.0）", ha="center", va="center",
        fontsize=13.5, color="white", fontweight="bold")
mods = [
    ("数据上传", ["拖拽/选择文件", "2D/3D 自动识别", "预览与元信息"], "PNG/JPG/TIFF\nNIfTI/NPZ"),
    ("数据管理", ["病例列表/筛选", "编辑受试者与备注", "预览/删除影像"], "SQLite\nuploads"),
    ("海马体分割", ["未分割/分割中/已分割/异常", "模型下拉与勾选（全选/半选）", "单 worker 队列与进度"], "jobs\ninfer2d/infer3d"),
    ("结果可视化", ["2D 红叠加图", "3D 三视图 + 实时切片", "WebGL 头-脑-海马交互模型"], "viz\nmesh3d/viewer3d"),
    ("形态量化分析", ["体积/表面积/轴长/质心", "不对称指数/左右比", "PDF/HTML 报告下载"], "morphology\nreport"),
    ("抑郁智问", ["病例指标摘要", "自然语言多轮问答", "本地领域模型/外部 API"], "brain_llm\nOpenAI 兼容"),
    ("系统设置", ["登录/修改密码", "数据目录说明", "版本与模型信息"], "settings\npassword"),
]
w = 12.4; gap = 1.25; x0 = 4
for i, (title, items, foot) in enumerate(mods):
    x = x0 + i * (w + gap)
    ax.add_patch(FancyBboxPatch((x, 41.5), w, 5.2, boxstyle="round,pad=0.1,rounding_size=0.5",
                                facecolor="white", edgecolor=TEAL, lw=1.6))
    ax.text(x + w / 2, 44.1, title, ha="center", va="center", fontsize=10.2, fontweight="bold", color=TEAL)
    arrow(ax, (x + w / 2, 49), (x + w / 2, 46.7), color=TEAL, lw=1.1, style="-")
    # 子项
    y = 38.2
    for it in items:
        ax.add_patch(FancyBboxPatch((x - 0.2, y - 2.4), w + 0.4, 3.0, boxstyle="round,pad=0.08,rounding_size=0.4",
                                    facecolor=SLATE_L, edgecolor="#cbd5e1", lw=0.9))
        ax.text(x + w / 2, y - 0.9, it, ha="center", va="center", fontsize=7.4, color="#1e293b", linespacing=1.35)
        y -= 3.6
    ax.add_patch(FancyBboxPatch((x + 0.8, y - 2.0), w - 1.6, 2.2, boxstyle="round,pad=0.05,rounding_size=0.6",
                                facecolor="white", edgecolor="#94a3b8", lw=0.8, linestyle="--"))
    ax.text(x + w / 2, y - 0.9, foot, ha="center", va="center", fontsize=6.9, color=MUTED, linespacing=1.3)
save(fig, "fig3_modules.png")

# ============ 图 5-4 系统业务流程图 ============
fig, ax = frame(12.5, 14.2, xlim=100, ylim=118)
def flow_box(x, y, w, h, text, fc=SLATE_L, ec=SLATE, fs=9.8):
    tbox(ax, x, y, w, h, text, fc=fc, ec=ec, fs=fs, r=0.7)

def diamond(x, y, w, h, text, fc="#fef9c3", ec="#a16207", fs=9.2):
    pts = [(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=ec, lw=1.4, zorder=2))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color="#713f12", linespacing=1.35, zorder=3)

flow_box(33, 111, 34, 5.2, "开始：本机启动 HippoSegStudio.exe\n浏览器打开 http://127.0.0.1:8765/", fc=TEAL, ec=TEAL, fs=9.2)
ax.texts[-1].set_color("white")
arrow(ax, (50, 111), (50, 107.5))
diamond(50, 103.5, 24, 6.4, "登录成功？\n（默认 admin/123456）")
arrow(ax, (50, 100.3), (50, 96.6))
flow_box(31, 91.5, 38, 5.0, "上传 MRI 影像：2D 冠状位切片 / 3D NIfTI(.nii.gz) / NPZ\n写入 uploads/ 并登记 SQLite cases（状态 unsegmented）")
arrow(ax, (50, 91.5), (50, 87.8))
flow_box(28, 82.6, 44, 5.0, "在分割队列勾选病例（支持全选/半选）→ 点击“自动分割”\nPOST /api/segment → jobs 单 worker 队列")
arrow(ax, (50, 82.6), (50, 79.0))
diamond(50, 74.8, 26, 6.8, "病例模态？")
# branch 2D left, 3D right
arrow(ax, (37, 74.8), (24, 74.8), "2D", fs=9.5, tpos=0.4, toff=(0, 1.3))
arrow(ax, (63, 74.8), (76, 74.8), "3D", fs=9.5, tpos=0.6, toff=(0, 1.3))
flow_box(4, 57.5, 40, 15.0,
         "2D 预处理（infer2d._attn_input）\n灰度 → 转置(W,H) → 双线性 256×256\n实例 min-max 归一化\n↓\n左：attnunet_2d_bilateral.pth\n右：attnunet_2d_right.pth（无则镜像回退）\n概率图缩回原尺寸（H,W）→ 阈值 0.5", fs=8.2)
flow_box(56, 57.5, 40, 15.0,
         "3D 预处理（infer3d.load_volume）\n固定 ROI [39:167, 66:194, 95:223] → 128³\n非零体素 1%/99% 分位裁剪 + z-score\n↓\n3D RAB-UNet（10.70 M 参数）\n64³ patch / stride 32 滑窗 + 高斯权重融合\nargmax → 每类最大连通域 + 填孔", fs=8.2)
arrow(ax, (24, 57.5), (24, 54.2))
arrow(ax, (76, 57.5), (76, 54.2))
flow_box(4, 48.2, 40, 6.0,
         "2D 后处理：每侧只留最大连通域 + 闭运算/填孔\n小碎片丢弃（<max(12px, 12%大侧)）→ 双侧二值掩膜", fs=8.4)
flow_box(56, 48.2, 40, 6.0,
         "3D 后处理与空间还原\nROI 标签 1/2 映射回原网格为 17/53\n保留原 affine/header，保存 segmentation.nii.gz", fs=8.4)
arrow(ax, (24, 48.2), (24, 44.8))
arrow(ax, (76, 48.2), (76, 44.8))
flow_box(16, 38.5, 68, 6.3,
         "保存结果与量化：mask.png / prob.npy（2D）或 label.npy（3D）；morphology.analyze_2d / analyze_3d\n"
         "生成 triplanar.png + mesh.json（v3 头/脑/海马）→ report.build_html_report / build_pdf_report", fs=8.3)
arrow(ax, (50, 38.5), (50, 35.0))
flow_box(22, 29.4, 56, 5.6,
         "状态置为 segmented（updated_at 更新）；若任一步异常 → status=error 并记录 error 字段", fs=8.8)
arrow(ax, (50, 29.4), (50, 25.8))
diamond(50, 21.6, 30, 7.4, "用户选择后续操作？")
arrow(ax, (50, 17.9), (50, 14.8))
flow_box(12, 8.0, 76, 6.8,
         "结果可视化（2D 叠加 / 3D 三视图、实时切片与 WebGL 交互模型） → 形态量化分析（体积/表面积/轴长/不对称指数）\n"
         "→ 抑郁智问（本地领域模型或外部 LLM API，基于本病例指标回答） → 导出掩膜/NIfTI 与 PDF/HTML 报告", fs=8.5)
arrow(ax, (50, 8.0), (50, 4.6))
flow_box(36, 0.8, 28, 3.8, "结束（可继续处理下一病例；数据保存在本机 user_data）", fc=TEAL, ec=TEAL, fs=8.4)
ax.texts[-1].set_color("white")
# 登录失败 loop
arrow(ax, (38, 103.5), (12, 103.5), "否", fs=9, tpos=0.5, toff=(0, 1.2))
arrow(ax, (12, 103.5), (12, 114.2), style="-", lw=1.3)
arrow(ax, (12, 114.2), (33, 113.6), style="-|>", lw=1.3)
# error branch note
ax.text(83, 32, "异常文件/模型失败\n→ error 列表可查看", fontsize=8.3, color=ROSE,
        bbox=dict(boxstyle="round,pad=0.4", fc=ROSE_L, ec="#fda4af"), ha="center", va="center", linespacing=1.4)
save(fig, "fig4_workflow.png")

# ============ 图 5-5 大语言模型辅助分析流程图 ============
fig, ax = frame(14.5, 10.6, xlim=100, ylim=78)
ax.text(2, 75.5, "大语言模型辅助分析流程（事实提取 → 本地规则 → 可选外部 LLM → 回退 → 前端展示）",
        fontsize=12.5, fontweight="bold", color=TEAL, va="center")
flow_box(25, 67.5, 50, 5.6, "用户选择已分割病例并输入问题 / 点击推荐问题\nPOST /api/cases/{cid}/chat（question, history≤8条）", fc=TEAL, ec=TEAL, fs=9.0)
ax.texts[-1].set_color("white")
arrow(ax, (50, 67.5), (50, 63.6))
flow_box(22, 57.2, 56, 6.2, "读取病例：SQLite cases + metrics_json + result_mask PNG\n3D：左/右体积（mL）、体素间距、不对称指数；2D：从掩膜连通域取左右面积", fs=8.3)
arrow(ax, (50, 57.2), (50, 53.4))
flow_box(22, 47.2, 56, 6.0, "build_facts：计算 z=(V−mean)/SD、偏差%、萎缩分级（≥−1 正常；−1~−1.5 轻度；−1.5~−2 中度；<−2 明显）\n参考：内置成人参考 4.10±0.45 / 4.22±0.45 mL；本地已分割 3D 病例≥5 例时改用本地均值/SD", fs=7.8)
arrow(ax, (50, 47.2), (50, 43.4))
flow_box(20, 36.8, 60, 6.4, "本地领域规则引擎 local_answer：按关键词与上下文判断意图（萎缩、对称性、可信度、综合小结、随访建议、抑郁机制等）\n基于事实模板生成中文回答 + 参考来源 + 固定“仅供科研辅助参考，不作为临床诊断依据”声明", fs=7.9)
arrow(ax, (50, 36.8), (50, 33.0))
diamond(50, 29.0, 34, 7.0, "启用外部大模型 API？\n（settings.json 中 llm.enabled）", fc="#ffedd5", ec=AMBER)
arrow(ax, (33, 29.0), (30, 29.0), "否", fs=9, tpos=0.3, toff=(0, 1.3))
flow_box(2, 23.5, 28, 11.0, "返回本地回答（mode=local）\nsource 标注“本地抑郁脑影像领域模型（离线）”\nintent 记录识别出的意图\n→ 前端聊天气泡展示回答与来源",
         fc=GREEN_L, ec=GREEN, fs=8.0)
arrow(ax, (50, 25.5), (50, 21.6), "是", fs=9, tpos=0.35, toff=(2.2, 0.6))
flow_box(22, 13.8, 56, 7.6, "组装请求：SYSTEM_PROMPT（角色、分级口径、2D 限制、不确诊/不处方）\n+ 病例结构化摘要 brief + 本地初步结论 local_md + 最近 6 条历史 + 当前问题\nPOST {base_url}/chat/completions（temperature=0.2，timeout=45 s，非流式）", fs=7.8)
arrow(ax, (50, 13.8), (50, 10.4))
diamond(50, 7.2, 32, 6.6, "调用成功且返回内容非空？", fc="#ffedd5", ec=AMBER)
arrow(ax, (34, 7.2), (31, 7.2), "否 / 异常", fs=8.5, tpos=0.35, toff=(-1, 1.4))
flow_box(2, 1.2, 28, 9.6, "自动回退本地回答（auto fallback）\nsource 标注外部调用失败原因\n（连接拒绝 / 超时 / 返回格式异常）\n→ 前端展示本地回答",
         fc=ROSE_L, ec=ROSE, fs=8.0)
arrow(ax, (66, 7.2), (69, 7.2), "是", fs=9, tpos=0.2, toff=(0, 1.3))
flow_box(69.5, 1.2, 29, 9.6, "返回外部大模型回答（mode=external_llm）\n仅校验 HTTP 成功且 choices[0] 内容非空\n无程序化数值复核 / 无引用校验\n→ 前端聊天气泡展示",
         fc=GREEN_L, ec=GREEN, fs=8.0)
ax.text(50, -1.2, "注：LLM 仅负责自然语言组织；所有体积、z 分、分级与不对称指数均来自本地事实层。对话仅保存在页面内存，刷新即清空，不落库、无导出。",
        ha="center", va="center", fontsize=8.0, color=MUTED)
ax.set_ylim(-3, 79)
save(fig, "fig5_llm_flow.png")

# ============ 图 5-6 分割-量化-智能分析-报告 技术链路 ============
fig, ax = frame(15.5, 4.8, xlim=100, ylim=28)
steps = [
    (1.5, "① MRI 影像输入", "2D PNG/JPG/TIFF\n3D NIfTI/NPZ\n固定 ROI + 归一化", TEAL_L, TEAL),
    (21.0, "② 深度学习分割", "2D：Attention U-Net（左/右专用）\n3D：3D RAB-UNet\n滑窗 + 连通域后处理", BLUE_L, BLUE),
    (40.5, "③ 形态量化", "体积(mm³/mL)、表面积、轴长\n左右比、不对称指数\n（morphology.py）", GREEN_L, GREEN),
    (60.0, "④ 智能辅助分析", "brain_llm.py\n结构化事实 → 本地规则回答\n可选外部 LLM（带事实上下文）", AMBER_L, AMBER),
    (79.5, "⑤ 报告与可视化", "report.py（HTML/PDF 模板）\n三视图/切片/WebGL mesh\n下载掩膜与 NIfTI", ROSE_L, ROSE),
]
for x, title, body, fc, ec in steps:
    ax.add_patch(FancyBboxPatch((x, 6), 18.5, 16.0, boxstyle="round,pad=0.2,rounding_size=0.9",
                                facecolor=fc, edgecolor=ec, lw=1.4))
    ax.text(x + 9.25, 19.0, title, ha="center", va="center", fontsize=10.5, fontweight="bold", color=ec)
    ax.text(x + 9.25, 12.2, body, ha="center", va="center", fontsize=8.4, color="#0f172a", linespacing=1.55)
    if x < 70:
        arrow(ax, (x + 18.5, 14), (x + 19.5, 14), color="#475569", lw=1.6)
ax.text(50, 2.3, "数据流：分割结果与指标写入 SQLite/本地文件 → 量化事实供问答与报告复用；LLM 仅组织语言，不产生新的测量数值；报告模板不依赖 LLM。",
        ha="center", va="center", fontsize=8.5, color=MUTED)
save(fig, "fig6_chain.png")
