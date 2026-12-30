# ====================== 辅助分析报告生成 ======================
"""根据分割结果与形态指标生成图文报告（HTML + PDF）。"""
import json
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from .. import config


def _fmt(v, unit="", nd=3):
    if v is None:
        return "—"
    if isinstance(v, (int,)):
        return f"{v:,}"
    return f"{float(v):.{nd}f}{unit}"


def build_html_report(case: dict, metrics: dict, figures: dict, out_path: str) -> str:
    dim = metrics.get("dimension", "?")
    rows = []
    if dim == "3D":
        ps = metrics.get("per_side", {})
        for name, cn in (("left", "左侧海马"), ("right", "右侧海马")):
            d = ps.get(name, {})
            rows.append(f"<tr><td>{cn}</td><td>{_fmt(d.get('volume_mm3'),' mm³',1)}</td>"
                        f"<td>{_fmt(d.get('volume_ml'),' mL',3)}</td>"
                        f"<td>{_fmt(d.get('surface_area_mm2'),' mm²',1)}</td>"
                        f"<td>{_fmt(d.get('extent_x_mm'),' mm',1)} × {_fmt(d.get('extent_y_mm'),' mm',1)} × {_fmt(d.get('extent_z_mm'),' mm',1)}</td>"
                        f"<td>{_fmt(d.get('dice'),'',4) if 'dice' in d else '—'}</td></tr>")
        summary = (f"<p>双侧海马总体积 <b>{_fmt(metrics.get('total_volume_ml'),' mL',3)}</b>，"
                   f"左右体积不对称指数 <b>{_fmt(metrics.get('asymmetry_index'),'',4)}</b>。</p>")
    else:
        rows.append(f"<tr><td>海马体（单层）</td><td>{_fmt(metrics.get('area_px'),' px',0)}</td>"
                    f"<td>{_fmt(metrics.get('area_mm2'),' mm²',3)}</td>"
                    f"<td>{_fmt(metrics.get('perimeter_px'),' px',0)}</td>"
                    f"<td>{_fmt(metrics.get('major_axis_px'),' px',1)} × {_fmt(metrics.get('minor_axis_px'),' px',1)}</td>"
                    f"<td>{_fmt(metrics.get('dice'),'',4) if 'dice' in metrics else '—'}</td></tr>")
        summary = "<p>二维切片层面形态测量结果。</p>"

    figs_html = ""
    for key, path in figures.items():
        if path and Path(path).exists():
            rel = Path(path).name
            figs_html += f'<div class="fig"><img src="figures/{rel}" alt="{key}"><p>{key}</p></div>'

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>海马体分割与形态量化分析报告</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;color:#1f2937;max-width:960px;margin:32px auto;line-height:1.7}}
h1{{font-size:24px;color:#0f766e;border-bottom:3px solid #0f766e;padding-bottom:8px}}
h2{{font-size:17px;margin-top:28px;color:#0f766e}}
table{{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px}}
th,td{{border:1px solid #d1d5db;padding:8px 10px;text-align:center}}
th{{background:#ecfdf5}}
.meta{{background:#f8fafc;padding:12px 16px;border-left:4px solid #0f766e}}
.fig{{margin:16px 0}}.fig img{{max-width:100%;border:1px solid #e5e7eb;border-radius:6px}}
.fig p{{text-align:center;color:#6b7280;font-size:13px}}
.foot{{margin-top:36px;font-size:12px;color:#9ca3af;border-top:1px solid #e5e7eb;padding-top:10px}}
</style></head><body>
<h1>海马体分割与形态量化分析报告</h1>
<div class="meta">
<p><b>病例编号：</b>{case.get('name','-')}　 <b>模态：</b>{case.get('kind','-')}　 <b>分割模型：</b>{case.get('model_name','-')}</p>
<p><b>生成时间：</b>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}　 <b>系统：</b>{config.APP_NAME} v{config.APP_VERSION}</p>
</div>
<h2>一、分割方法</h2>
<p>二维采用双侧海马 Attention U-Net（左、右海马分别使用专用网络推理，并保留最大连通域、填洞去除碎点）；三维采用 3D RAB-UNet（残差通道-空间注意力 + 扩张卷积 + 滑窗推理）。
形态指标在原始体素间距下计算，三维结果同时提供头部+大脑+海马体交互式曲面模型。</p>
<h2>二、形态量化结果</h2>
<table><thead><tr><th>结构</th><th>体素/像素数</th><th>体积/面积</th><th>表面积/周长</th><th>三轴径 / 长短轴</th><th>Dice（若有金标准）</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
{summary}
<h2>三、可视化结果</h2>
{figs_html if figs_html else '<p>无可视化图。</p>'}
<h2>四、说明</h2>
<p>本报告由系统自动生成，仅供科研辅助参考，不作为临床诊断依据。</p>
<div class="foot">HippoSeg Studio · 抑郁症脑影像海马体分割研究辅助工具</div>
</body></html>"""
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(html, encoding="utf-8")
    return out_path


def build_pdf_report(case: dict, metrics: dict, figures: dict, out_path: str) -> str:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    with PdfPages(out_path) as pdf:
        # 第 1 页：文字 + 表格
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.5, 0.94, "海马体分割与形态量化分析报告", ha="center", fontsize=20,
                 color="#0f766e", fontweight="bold")
        meta = (f"病例: {case.get('name','-')}    模态: {case.get('kind','-')}\n"
                f"模型: {case.get('model_name','-')}\n"
                f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        fig.text(0.08, 0.89, meta, fontsize=11, va="top",
                 bbox=dict(boxstyle="round,pad=0.5", fc="#f1f5f9", ec="#0f766e"))
        fig.text(0.08, 0.80, "一、分割方法", fontsize=14, color="#0f766e", fontweight="bold")
        fig.text(0.08, 0.77,
                 "二维: 双侧海马 Attention U-Net（左右专用网络，去碎点后处理）；三维: 3D RAB-UNet（残差注意力+扩张卷积，滑窗推理）。\n"
                 "后处理: 每类保留最大连通域并填充内部空洞；形态学指标在原始体素间距下计算。",
                 fontsize=10, va="top")

        rows = [["结构", "体素数", "体积/面积", "表面积/周长", "Dice"]]
        if metrics.get("dimension") == "3D":
            for name, cn in (("left", "左侧"), ("right", "右侧")):
                d = metrics["per_side"].get(name, {})
                rows.append([cn, str(d.get("voxel_count", 0)),
                             f"{d.get('volume_ml',0):.3f} mL",
                             f"{d.get('surface_area_mm2',0):.1f} mm2",
                             f"{d.get('dice','-')}"])
            rows.append(["合计", "-", f"{metrics.get('total_volume_ml',0):.3f} mL", "-", "-"])
        else:
            rows.append(["海马(单层)", str(metrics.get("area_px", 0)),
                         f"{metrics.get('area_mm2') or 0:.3f} mm2",
                         str(metrics.get("perimeter_px", 0)),
                         f"{metrics.get('dice','-')}"])
        ax = fig.add_axes([0.08, 0.34, 0.84, 0.38])
        ax.axis("off")
        tbl = ax.table(cellText=rows, cellLoc="center", loc="center")
        tbl.auto_set_font_size(False); tbl.set_fontsize(10); tbl.scale(1, 1.9)
        for c in tbl.get_celld().values():
            c.set_edgecolor("#94a3b8")
        fig.text(0.08, 0.28, "二、形态量化结果", fontsize=14, color="#0f766e", fontweight="bold")
        fig.text(0.08, 0.24,
                 "注: 左右不对称指数 = |V_left - V_right| / (V_left + V_right)。\n"
                 "本报告由系统自动生成，仅供科研辅助参考，不作为临床诊断依据。",
                 fontsize=10, va="top")
        pdf.savefig(fig); plt.close(fig)

        # 后续页：图片
        for key, path in figures.items():
            if not path or not Path(path).exists():
                continue
            img = plt.imread(path)
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.05, 0.08, 0.9, 0.84])
            ax.imshow(img); ax.axis("off"); ax.set_title(key, fontsize=13, color="#0f766e")
            pdf.savefig(fig); plt.close(fig)
    return out_path
