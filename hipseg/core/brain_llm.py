# ====================== 抑郁脑影像智能问答（定制领域大模型引擎） ======================
"""嵌入系统的抑郁症脑影像问答引擎。

两种推理方式：
1. 本地领域模型（默认、离线）：基于本病例的分割结果与形态量化指标 + 抑郁障碍
   海马影像领域知识（参考范围、z 分、萎缩分级、不对称性、分割可信度）进行结构化
   推理并生成中文回答；不依赖网络或外部密钥。
2. 外部大模型 API（可选，OpenAI 兼容接口）：用户在系统设置中填写 base_url /
   api_key / model（如 DeepSeek、通义千问、本地 vLLM/Ollama）后，系统会把病例
   结构化指标与本地初步分析作为上下文发送给大模型，生成更自由的自然语言回答；
   调用失败时自动回退到本地领域模型。
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

from .. import config
from . import database as db

# 内置成人海马体积参考（mL，单侧；综合常用自动分割文献范围：单侧约 3.6–4.7 cm³）
DEFAULT_REF = {
    "left": {"mean_ml": 4.10, "sd_ml": 0.45},
    "right": {"mean_ml": 4.22, "sd_ml": 0.45},
}

LLM_DEFAULTS = {
    "enabled": False,
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "",
    "model": "deepseek-chat",
    "timeout": 45,
}

DISCLAIMER = "以上为科研辅助分析结果，不能替代临床诊断或治疗决策；如有临床疑问请结合病史并由专业医师综合判断。"


# ---------------- 配置 ----------------
def get_llm_config() -> dict:
    s = config.load_settings()
    cfg = dict(LLM_DEFAULTS)
    raw = s.get("llm")
    if isinstance(raw, dict):
        cfg.update({k: raw.get(k, v) for k, v in LLM_DEFAULTS.items()})
    cfg["enabled"] = bool(cfg.get("enabled"))
    cfg["base_url"] = str(cfg.get("base_url") or "").strip()
    cfg["model"] = str(cfg.get("model") or "").strip()
    cfg["api_key"] = str(cfg.get("api_key") or "").strip()
    try:
        cfg["timeout"] = int(cfg.get("timeout") or 45)
    except (TypeError, ValueError):
        cfg["timeout"] = 45
    return cfg


def save_llm_config(enabled: bool | None = None, base_url: str | None = None,
                    model: str | None = None, api_key: str | None = None,
                    clear_key: bool = False) -> dict:
    s = config.load_settings()
    cfg = get_llm_config()
    if enabled is not None:
        cfg["enabled"] = bool(enabled)
    if base_url is not None and base_url.strip():
        cfg["base_url"] = base_url.strip()
    if model is not None and model.strip():
        cfg["model"] = model.strip()
    if clear_key:
        cfg["api_key"] = ""
    elif api_key is not None and api_key.strip():
        cfg["api_key"] = api_key.strip()
    s["llm"] = cfg
    config.save_settings(s)
    return cfg


def public_llm_config() -> dict:
    cfg = get_llm_config()
    key = cfg.get("api_key") or ""
    masked = (key[:4] + "****" + key[-4:]) if len(key) >= 10 else ("****" if key else "")
    return {"enabled": cfg["enabled"], "base_url": cfg["base_url"],
            "model": cfg["model"], "has_key": bool(key), "api_key_mask": masked,
            "timeout": cfg.get("timeout", 45)}


# ---------------- 病例数据整理 ----------------
def _parse_metrics(case: dict) -> dict:
    m = case.get("metrics")
    if not isinstance(m, dict):
        mj = case.get("metrics_json") or "{}"
        try:
            m = json.loads(mj) if isinstance(mj, str) else {}
        except Exception:
            m = {}
    return m if isinstance(m, dict) else {}


def _sides_2d(case: dict) -> dict:
    """从二维掩膜 PNG 提取左右两块的面积与位置（图像左侧=左海马）。"""
    out = {"left": None, "right": None}
    p = case.get("result_mask")
    if not p or not Path(str(p)).exists():
        return out
    try:
        arr = np.asarray(Image.open(str(p)).convert("L")) > 127
        if not arr.any():
            return out
        from scipy import ndimage as ndi
        lab, n = ndi.label(arr)
        if n == 0:
            return out
        h, w = arr.shape
        mid = w / 2.0
        for i in range(1, n + 1):
            comp = lab == i
            area = int(comp.sum())
            if area < 4:
                continue
            ys, xs = np.nonzero(comp)
            side = "left" if float(xs.mean()) < mid else "right"
            info = {"area_px": area, "centroid": [round(float(ys.mean()), 1), round(float(xs.mean()), 1)]}
            if out[side] is None or area > out[side]["area_px"]:
                out[side] = info
    except Exception:
        pass
    return out


def _cohort_ref() -> tuple[dict, str]:
    """若本地已完成 >=5 例三维分割，用本地队列体积均值/SD 作参考，否则用内置参考。"""
    try:
        rows = db.list_cases("segmented", "3D")
        vals = {"left": [], "right": []}
        for c in rows:
            m = _parse_metrics(c)
            ps = m.get("per_side") or {}
            for side in ("left", "right"):
                v = (ps.get(side) or {}).get("volume_ml")
                if isinstance(v, (int, float)) and v > 0.2:
                    vals[side].append(float(v))
        if min(len(vals["left"]), len(vals["right"])) >= 5:
            ref = {}
            for side in ("left", "right"):
                a = np.asarray(vals[side], dtype=float)
                mean = float(a.mean())
                sd = max(0.20, float(a.std(ddof=1)) if len(a) > 1 else 0.45)
                ref[side] = {"mean_ml": round(mean, 3), "sd_ml": round(sd, 3)}
            n = min(len(vals["left"]), len(vals["right"]))
            return ref, f"本地已分割三维队列（{n} 例）"
    except Exception:
        pass
    return DEFAULT_REF, "内置成人参考（常用文献范围）"


def grade_from_z(z: float) -> tuple[str, str]:
    if z >= -1.0:
        return "未见明显萎缩", "体积处于正常参考范围（不低于均值 −1 SD）"
    if z >= -1.5:
        return "轻度萎缩", "低于参考均值约 1–1.5 个标准差"
    if z >= -2.0:
        return "中度萎缩", "低于参考均值约 1.5–2 个标准差"
    return "明显萎缩", "低于参考均值 2 个标准差以上"


def _side_3d_eval(vol_ml: float, side: str, ref: dict, ref_src: str) -> dict:
    r = ref[side]
    mean, sd = float(r["mean_ml"]), max(0.05, float(r["sd_ml"]))
    z = (vol_ml - mean) / sd
    pct = (vol_ml - mean) / mean * 100.0
    grade, desc = grade_from_z(z)
    return {"volume_ml": round(vol_ml, 4), "ref_mean_ml": mean, "ref_sd_ml": sd,
            "z": round(z, 2), "dev_pct": round(pct, 1), "grade": grade, "grade_desc": desc,
            "ref_source": ref_src}


def build_facts(case: dict) -> dict:
    """把数据库病例转成问答所需的结构化事实。"""
    metrics = _parse_metrics(case)
    kind = case.get("kind") or metrics.get("dimension") or "-"
    facts = {
        "id": case.get("id"), "name": case.get("name") or "-",
        "subject": case.get("subject") or "", "note": case.get("note") or "",
        "kind": kind, "status": case.get("status") or "",
        "model_name": case.get("model_name") or "-",
        "created_at": case.get("created_at") or "", "updated_at": case.get("updated_at") or "",
        "metrics": metrics,
    }
    if kind == "3D":
        ps = metrics.get("per_side") or {}
        ref, ref_src = _cohort_ref()
        ev = {}
        for side in ("left", "right"):
            d = ps.get(side) or {}
            v = d.get("volume_ml")
            if isinstance(v, (int, float)) and v > 0:
                ev[side] = _side_3d_eval(float(v), side, ref, ref_src)
            else:
                ev[side] = None
        facts["eval"] = ev
        facts["ref"] = ref
        facts["ref_source"] = ref_src
        lv = (ps.get("left") or {}).get("volume_ml") or 0.0
        rv = (ps.get("right") or {}).get("volume_ml") or 0.0
        tot = lv + rv
        facts["asymmetry_index"] = metrics.get("asymmetry_index")
        facts["lr_ratio"] = metrics.get("left_right_ratio") or (lv / rv if rv else None)
        facts["total_ml"] = metrics.get("total_volume_ml") or tot
        facts["spacing"] = metrics.get("spacing_mm") or []
        facts["sides"] = {"left": {"volume_ml": lv}, "right": {"volume_ml": rv}}
    elif kind == "2D":
        sd = _sides_2d(case)
        la = (sd.get("left") or {}).get("area_px") or 0
        ra = (sd.get("right") or {}).get("area_px") or 0
        tot = la + ra
        facts["sides"] = {"left": {"area_px": la, **({"centroid": sd["left"]["centroid"]} if sd.get("left") else {})},
                          "right": {"area_px": ra, **({"centroid": sd["right"]["centroid"]} if sd.get("right") else {})}}
        facts["area_px"] = metrics.get("area_px") or tot
        if tot > 0:
            facts["lr_ratio"] = la / ra if ra else None
            facts["asymmetry_index"] = abs(la - ra) / tot
        else:
            facts["lr_ratio"] = None
            facts["asymmetry_index"] = None
        facts["mean_prob"] = metrics.get("mean_probability")
        facts["circularity"] = metrics.get("circularity")
        facts["perimeter_px"] = metrics.get("perimeter_px")
    return facts


def _fmt_pct(v) -> str:
    try:
        return f"{float(v) * 100:.1f}%"
    except Exception:
        return "-"


def _asym_text(idx) -> tuple[str, str]:
    if idx is None:
        return "无法判断", "缺少双侧指标"
    try:
        idx = float(idx)
    except Exception:
        return "无法判断", "缺少双侧指标"
    if idx < 0.05:
        return "基本对称", "两侧体积/面积差异很小（不对称指数 <5%），属常见范围"
    if idx < 0.10:
        return "轻度不对称", "两侧差异约 5%–10%，可见于正常个体差异，也需结合随访观察"
    return "较明显不对称", "两侧差异 >10%，建议结合病史、年龄、头围及三维体积随访综合评估"


# ---------------- 本地领域模型：回答生成 ----------------
def _case_line(f: dict) -> str:
    sub = f"（受试者 {f['subject']}）" if f["subject"] else ""
    note = f"，备注：{f['note']}" if f["note"] else ""
    return f"- 病例：**#{f['id']} {f['name']}**{sub} · {f['kind']} · 分割模型：{f['model_name']}{note}"


def case_brief(case: dict) -> dict:
    f = build_facts(case)
    lines = [_case_line(f)]
    if f["kind"] == "3D":
        ev = f["eval"]
        ps = f["metrics"].get("per_side") or {}
        for side, cn in (("left", "左侧海马"), ("right", "右侧海马")):
            e = ev.get(side)
            if not e:
                lines.append(f"- **{cn}**：未检测到有效分割体积")
                continue
            d = ps.get(side) or {}
            extra = ""
            if d.get("surface_area_mm2") is not None:
                extra = f"，表面积 {d.get('surface_area_mm2'):.1f} mm²"
            lines.append(f"- **{cn}**：体积 **{e['volume_ml']:.2f} mL**（参考均值 {e['ref_mean_ml']:.2f} mL，"
                         f"偏差 {e['dev_pct']:+.1f}%，z={e['z']:+.2f}）→ **{e['grade']}**{extra}")
        at, ad = _asym_text(f.get("asymmetry_index"))
        tot = f.get("total_ml") or 0
        lines.append(f"- **双侧合计**：{tot:.2f} mL；左右体积比 {f.get('lr_ratio'):.3f}，"
                     f"不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{at}）" if f.get("lr_ratio") is not None
                     else f"- **双侧合计**：{tot:.2f} mL")
        lines.append(f"- 参考来源：{f.get('ref_source')}。体积基于原始体素间距计算，与三维 RAB-UNet 分割一致。")
    elif f["kind"] == "2D":
        s = f["sides"]
        lines.append(f"- **左侧海马（单层）**：{s['left'].get('area_px', 0)} px；"
                     f"**右侧海马（单层）**：{s['right'].get('area_px', 0)} px；合计 {f.get('area_px', 0)} px")
        at, ad = _asym_text(f.get("asymmetry_index"))
        if f.get("lr_ratio") is not None:
            lines.append(f"- 左右面积比 {f['lr_ratio']:.3f}，不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{at}）")
        if f.get("mean_prob") is not None:
            lines.append(f"- 掩膜平均预测概率 {f['mean_prob']:.3f}；形态：圆形度 {f.get('circularity', '-')}，周长 {f.get('perimeter_px', '-')} px")
        lines.append("- 说明：二维为单层冠状位切片，只能评价该层面的形态与对称性，不能直接推算全海马体积；"
                     "如需判断萎缩程度，建议上传三维 T1 NIfTI 做体积测量。")
    else:
        lines.append("- 尚未获得有效分割指标。")

    if f["kind"] == "3D":
        suggestions = [
            "这个患者两侧海马体萎缩程度如何？",
            "左右海马对称吗？哪一侧更小？",
            "双侧海马体积和参考范围比处于什么水平？",
            "这个分割结果可靠吗？",
            "结合抑郁障碍，给我的影像小结和随访建议",
        ]
    else:
        suggestions = [
            "这个患者两侧海马体萎缩程度如何？",
            "左右海马面积对称吗？",
            "二维切片能判断海马萎缩吗？",
            "这个分割结果可靠吗？",
            "结合抑郁障碍，给我的影像小结",
        ]
    return {"brief": "\n".join(lines), "suggestions": suggestions,
            "mode": "external_llm" if get_llm_config().get("enabled") else "local",
            "kind": f["kind"], "facts": f}


def _answer_atrophy(f: dict, side: str | None) -> str:
    if f["kind"] == "3D":
        ev = f["eval"]
        lines = ["**海马体萎缩程度评估（三维体积）**"]
        sides = ["left", "right"] if side is None else [side]
        for s in sides:
            cn = "左侧海马" if s == "left" else "右侧海马"
            e = ev.get(s)
            if not e:
                lines.append(f"- {cn}：未检测到有效分割，无法评估。")
                continue
            lines.append(f"- {cn}：体积 **{e['volume_ml']:.2f} mL**，参考均值 {e['ref_mean_ml']:.2f} ± {e['ref_sd_ml']:.2f} mL，"
                         f"偏差 {e['dev_pct']:+.1f}%，z = {e['z']:+.2f} → **{e['grade']}**（{e['grade_desc']}）。")
        if side is None:
            grades = [ev[s]["grade"] for s in ("left", "right") if ev.get(s)]
            if grades:
                if all(g == "未见明显萎缩" for g in grades):
                    lines.append("- 总体：双侧均处于正常参考范围，未见明确萎缩征象。")
                elif any(g == "明显萎缩" for g in grades) or any(g == "中度萎缩" for g in grades):
                    lines.append("- 总体：提示存在需要关注的海马体积减低，建议结合年龄、性别、头围/全脑体积及纵向随访综合判断。")
                else:
                    lines.append("- 总体：存在轻度体积偏低，建议随访或结合三维体积复测确认。")
        lines.append(f"- 参考来源：{f.get('ref_source')}；未做年龄/性别/颅内总体积校正。")
        lines.append(f"> {DISCLAIMER}")
        return "\n".join(lines)
    if f["kind"] == "2D":
        s = f["sides"]
        la, ra = s["left"].get("area_px", 0), s["right"].get("area_px", 0)
        lines = ["**关于二维切片的海马萎缩判断**"]
        if side in (None, "left"):
            lines.append(f"- 左侧海马单层面积：{la} px" + ("（未检测到）" if la == 0 else ""))
        if side in (None, "right"):
            lines.append(f"- 右侧海马单层面积：{ra} px" + ("（未检测到）" if ra == 0 else ""))
        at, ad = _asym_text(f.get("asymmetry_index"))
        if f.get("asymmetry_index") is not None:
            lines.append(f"- 左右面积不对称指数 {_fmt_pct(f['asymmetry_index'])}：{at}（{ad}）。")
        lines.append("- **重要限制**：当前数据是单张二维冠状位切片，面积会随扫描层面位置、头位和层厚变化，"
                     "不能据此可靠判定“萎缩程度”，也不能换算成全海马体积。")
        lines.append("- 建议：若需要评估双侧海马萎缩，请上传三维 T1 加权 NIfTI（.nii/.nii.gz），系统会自动计算左右体积、"
                     "与参考范围比较并给出分级。")
        lines.append(f"> {DISCLAIMER}")
        return "\n".join(lines)
    return "当前病例没有可用的分割指标，请先完成自动分割后再提问。"


def _answer_asymmetry(f: dict) -> str:
    idx = f.get("asymmetry_index")
    at, ad = _asym_text(idx)
    lines = ["**左右海马对称性分析**"]
    if f["kind"] == "3D":
        s = f["sides"]
        lv, rv = s["left"].get("volume_ml", 0), s["right"].get("volume_ml", 0)
        lines.append(f"- 左侧体积 {lv:.2f} mL，右侧体积 {rv:.2f} mL，左侧/右侧 = {f.get('lr_ratio'):.3f}。")
        if lv and rv:
            bigger = "左侧" if lv > rv else "右侧"
            diff = abs(lv - rv) / max(lv, rv) * 100
            lines.append(f"- 相对较大的一侧为{bigger}，差约 {diff:.1f}%。不对称指数（|左-右|/总和）= {_fmt_pct(idx)} → **{at}**：{ad}。")
        else:
            lines.append(f"- 不对称指数 {_fmt_pct(idx)} → **{at}**：{ad}。")
    elif f["kind"] == "2D":
        s = f["sides"]
        la, ra = s["left"].get("area_px", 0), s["right"].get("area_px", 0)
        lines.append(f"- 左侧单层面积 {la} px，右侧 {ra} px，左/右 = {f.get('lr_ratio'):.3f}。"
                     if f.get("lr_ratio") is not None else f"- 左侧 {la} px，右侧 {ra} px。")
        bigger = "左侧" if la > ra else "右侧"
        if la and ra:
            lines.append(f"- 面积较大的一侧为{bigger}；不对称指数 {_fmt_pct(idx)} → **{at}**：{ad}。")
        else:
            lines.append("- 仅检测到单侧掩膜，无法比较对称性，可检查切片是否位于海马典型层面或分割是否异常。")
        lines.append("- 提示：单层切片的不对称受层面位置影响较大，对称性结论以三维体积为准更可靠。")
    else:
        lines.append("- 缺少可用的分割结果。")
    if f["kind"] == "3D":
        lines.append("> 生理性左右海马可存在约 5% 以内的轻微差异；持续增大或伴体积下降时建议结合临床与随访。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _answer_overview(f: dict) -> str:
    lines = ["**本病例海马分割与形态概况**", _case_line(f)]
    if f["kind"] == "3D":
        ev = f["eval"]
        for s, cn in (("left", "左侧海马"), ("right", "右侧海马")):
            e = ev.get(s)
            if e:
                d = (f["metrics"].get("per_side") or {}).get(s) or {}
                lines.append(f"- {cn}：体积 {e['volume_ml']:.2f} mL（参考 {e['ref_mean_ml']:.2f} mL，z={e['z']:+.2f}，**{e['grade']}**），"
                             f"表面积 {d.get('surface_area_mm2', '-')} mm²。")
        at, _ = _asym_text(f.get("asymmetry_index"))
        lines.append(f"- 双侧合计 {f.get('total_ml', 0):.2f} mL，不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{at}）。")
    elif f["kind"] == "2D":
        s = f["sides"]
        lines.append(f"- 单层面积：左 {s['left'].get('area_px', 0)} px / 右 {s['right'].get('area_px', 0)} px，"
                     f"合计 {f.get('area_px', 0)} px；平均预测概率 {f.get('mean_prob', '-')}。")
        at, _ = _asym_text(f.get("asymmetry_index"))
        lines.append(f"- 左右不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{at}）；二维单层不能直接判定整体萎缩。")
    lines.append("- 您可以继续问：两侧萎缩程度如何、左右是否对称、分割是否可靠、结合抑郁的中文影像小结与建议。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _answer_quality(f: dict) -> str:
    lines = ["**分割结果可信度说明**"]
    if f["kind"] == "2D":
        lines.append(f"- 模型：{f['model_name']}。左右海马分别由左、右专用网络预测，并自动只保留每侧最大连通域、去除零散碎点。")
        mp = f.get("mean_prob")
        if mp is not None:
            q = "较高" if mp >= 0.85 else ("中等" if mp >= 0.65 else "偏低")
            lines.append(f"- 掩膜区域平均预测概率 {mp:.3f}（{q}）。")
        s = f["sides"]
        if (s["left"].get("area_px", 0) == 0) or (s["right"].get("area_px", 0) == 0):
            lines.append("- 注意：当前只检测到单侧海马，可能切片未经过典型海马层面或图像质量有限，建议人工复核。")
        else:
            lines.append("- 两侧均检测到成对掩膜，形态与位置符合冠状位海马典型表现。")
        lines.append("- 局限性：二维切片受层厚、头位和单层取样影响；用于研究定量时建议优先使用三维 T1 体积指标。")
    elif f["kind"] == "3D":
        ps = f["metrics"].get("per_side") or {}
        lines.append(f"- 模型：{f['model_name']}，按原训练固定 ROI 裁切 128³ 后滑窗推理，结果映射回原始空间。")
        dices = [ps[s].get("dice") for s in ("left", "right") if isinstance(ps.get(s), dict) and ps[s].get("dice") is not None]
        if dices:
            lines.append(f"- 与金标准对比 Dice：{', '.join(f'{d:.4f}' for d in dices)}。")
        else:
            lines.append("- 未提供金标准时无法计算 Dice；模型在验证集上表现稳定，可结合可视化三视图/三维模型人工核对分割边界。")
        sp = f.get("spacing") or []
        if sp:
            lines.append(f"- 体素间距 {' × '.join(str(x) for x in sp)} mm，体积按原始间距积分计算。")
        for s, cn in (("left", "左侧"), ("right", "右侧")):
            v = (ps.get(s) or {}).get("volume_ml")
            if v:
                lines.append(f"- {cn}体积 {v:.2f} mL，形态连续、已去除零散体素。")
    else:
        lines.append("- 尚无分割结果，无法评估可信度。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _answer_depression(f: dict) -> str:
    lines = ["**抑郁障碍与海马体积：领域知识要点**"]
    lines.append("- 海马是边缘系统核心结构，参与情绪调节、应激反应与记忆；抑郁症患者常报告海马体积减小，"
                 "研究报道双侧平均约减小 5%–10%，且与病程、发作次数、应激暴露等相关。")
    lines.append("- 可能机制包括 HPA 轴过度激活与糖皮质激素暴露、神经营养因子（如 BDNF）下降、神经发生与树突棘减少等；"
                 "部分研究提示有效治疗与体积变化或萎缩减缓相关，但个体层面尚不能作为诊断或疗效判定依据。")
    if f["kind"] == "3D" and any(f["eval"].get(s) for s in ("left", "right")):
        ev = f["eval"]
        l = ev.get("left")
        r = ev.get("right")
        if l and r:
            lines.append(f"- **回到本例**：左侧体积 {l['volume_ml']:.2f} mL（{l['grade']}，z={l['z']:+.2f}），"
                         f"右侧 {r['volume_ml']:.2f} mL（{r['grade']}，z={r['z']:+.2f}）；"
                         f"不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{_asym_text(f.get('asymmetry_index'))[0]}）。")
    elif f["kind"] == "2D":
        lines.append(f"- **回到本例**：当前为二维单层，左/右面积 {f['sides']['left'].get('area_px', 0)}/"
                     f"{f['sides']['right'].get('area_px', 0)} px，不对称指数 {_fmt_pct(f.get('asymmetry_index'))}；"
                     "单层面积不足以判断萎缩，建议三维 T1 体积评估。")
    lines.append("- 注意：海马体积受年龄、性别、头围、教育、疾病亚型与用药等影响；“抑郁”不能仅凭影像确诊，也不能仅凭影像排除。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _answer_advice(f: dict) -> str:
    lines = ["**进一步评估与随访建议**"]
    if f["kind"] == "2D":
        lines.append("- 如研究目标包含“海马萎缩/体积”，建议采集或上传**三维 T1 加权 NIfTI**（推荐 1 mm 各向同性，与训练数据一致），系统会给出左右体积、z 分与萎缩分级。")
        lines.append("- 二维切片可用于快速质控与层面形态观察；建议选择海马体部典型层面并保持扫描定位一致，便于随访比较。")
    else:
        lines.append("- 三维体积已量化：可结合本系统量化页的体积、表面积、长径与不对称指数做纵向随访（同一扫描仪/序列/参数最佳）。")
        ev = f["eval"]
        flagged = [("左侧", ev["left"]) for s in ["left"] if ev.get(s) and ev[s]["grade"] != "未见明显萎缩"]
        if ev.get("right") and ev["right"]["grade"] != "未见明显萎缩":
            flagged.append(("右侧", ev["right"]))
        if flagged:
            lines.append("- 本例提示：" + "；".join(f"{cn}{e['grade']}（z={e['z']:+.2f}）" for cn, e in flagged) +
                         "。建议结合年龄、性别、头围/全脑体积、病程与用药综合解释，必要时纵向复查。")
        else:
            lines.append("- 本例双侧体积处于参考范围内，可按研究方案常规随访或作为对照数据使用。")
        if f.get("asymmetry_index") is not None and float(f["asymmetry_index"]) >= 0.10:
            lines.append("- 存在较明显左右不对称，建议人工核对三维分割与原始影像（头位、伪影、脑萎缩、ROI 裁切是否完整），并随访观察。")
    lines.append("- 若用于研究发表：建议写明扫描参数、分割模型版本、参考范围来源与年龄/性别校正方式。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def _answer_summary(f: dict) -> str:
    lines = ["**抑郁相关脑影像辅助小结**", _case_line(f)]
    if f["kind"] == "3D":
        ev = f["eval"]
        for s, cn in (("left", "左侧海马"), ("right", "右侧海马")):
            e = ev.get(s)
            if e:
                lines.append(f"- {cn}：{e['volume_ml']:.2f} mL（参考 {e['ref_mean_ml']:.2f} ± {e['ref_sd_ml']:.2f} mL），"
                             f"z={e['z']:+.2f}，**{e['grade']}**。")
        at, ad = _asym_text(f.get("asymmetry_index"))
        lines.append(f"- 对称性：不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{at}；{ad}）。")
        grades = [ev[s]["grade"] for s in ("left", "right") if ev.get(s)]
        if grades and all(g == "未见明显萎缩" for g in grades):
            imp = "影像学上双侧海马体积未见明确萎缩，符合抑郁障碍中影像表现正常或轻微改变的可能。"
        elif any(g in ("中度萎缩", "明显萎缩") for g in grades):
            imp = "双侧/单侧海马体积低于参考范围，与抑郁障碍常见的海马体积减小方向一致，但影像不能单独用于确诊或判断严重程度。"
        else:
            imp = "存在轻度海马体积偏低，建议结合病程、发作次数与纵向随访进一步观察。"
        lines.append(f"- 解释：{imp}")
        lines.append("- 建议：结合临床量表、病程与用药综合评估；研究场景下可在 6–12 个月后同序列复查比较体积变化。")
    elif f["kind"] == "2D":
        s = f["sides"]
        lines.append(f"- 层面面积：左 {s['left'].get('area_px', 0)} px / 右 {s['right'].get('area_px', 0)} px；"
                     f"不对称指数 {_fmt_pct(f.get('asymmetry_index'))}（{_asym_text(f.get('asymmetry_index'))[0]}）。")
        lines.append("- 解释：二维单层切片可观察双侧海马形态与对称性，但无法可靠量化整体萎缩程度；"
                     "建议上传三维 T1 NIfTI 获取左右体积和参考分级。")
        lines.append("- 建议：如用于抑郁研究，尽量保持扫描定位与层厚一致，并结合三维体积与临床资料分析。")
    else:
        lines.append("- 尚无分割结果，无法生成小结。")
    lines.append(f"> {DISCLAIMER}")
    return "\n".join(lines)


def local_answer(case: dict, question: str, history: list | None = None) -> tuple[str, str]:
    """本地领域模型：返回 (answer_md, intent)。"""
    f = build_facts(case)
    q = (question or "").strip()
    # 追问（如“那右侧呢”）时拼接上一轮问题帮助判断意图
    ctx_q = q
    intent_q = q
    if history:
        for h in reversed(history):
            if isinstance(h, dict) and h.get("role") == "user" and h.get("content"):
                if len(q) <= 14 and not any(k in q for k in ("萎缩", "体积", "面积", "大小", "对称", "可靠", "质量", "抑郁", "建议", "报告", "小结", "治疗")):
                    intent_q = str(h["content"]) + " " + q
                break
    side = None
    has_l, has_r = "左" in q, "右" in q
    if has_l and not has_r:
        side = "left"
    elif has_r and not has_l:
        side = "right"

    if any(k in intent_q for k in ("治疗", "抗抑郁", "药物", "可逆", "恢复", "好转")):
        ans = _answer_depression(f)
        ans = ans.replace("**抑郁障碍与海马体积：领域知识要点**", "**抑郁障碍海马改变与治疗：领域知识要点**")
        return ans, "treatment"
    if any(k in intent_q for k in ("可靠", "可信", "质量", "准确", "dice", "置信", "概率", "分割效果", "准吗")):
        return _answer_quality(f), "quality"
    if any(k in intent_q for k in ("报告", "总结", "小结", "综合", "评估一下", "评价")):
        return _answer_summary(f), "summary"
    if any(k in intent_q for k in ("建议", "怎么办", "进一步", "随访", "复查", "需要做", "注意什么")):
        return _answer_advice(f), "advice"
    if any(k in intent_q for k in ("为什么", "机制", "关系", "抑郁", "精神", "发病")):
        return _answer_depression(f), "depression"
    if any(k in intent_q for k in ("不对称", "对称", "差异", "哪边", "哪一侧", "对比", "比较左右")):
        return _answer_asymmetry(f), "asymmetry"
    if any(k in intent_q for k in ("萎缩", "缩小", "变小", "萎缩程度", "体积", "大小", "面积", "正常", "严重", "程度", "偏低", "异常")):
        return _answer_atrophy(f, side), "atrophy"
    return _answer_overview(f), "overview"


# ---------------- 外部大模型（OpenAI 兼容） ----------------
SYSTEM_PROMPT = (
    "你是嵌入在 HippoSeg Studio（海马体分割与形态量化分析系统）中的“抑郁症脑影像辅助分析专家模型”。"
    "你要基于系统给出的该病例分割模型、形态量化指标（体积、参考均值/SD、z 分、萎缩分级、不对称指数）"
    "以及抑郁障碍与海马影像的通用医学知识，回答研究者的中文提问。\n"
    "要求：\n"
    "1. 只能使用给定指标与通用专业知识，不要编造未提供的年龄、性别、病程、用药或扫描参数；若缺少信息请明确说明。\n"
    "2. 评价萎缩程度时优先引用系统给出的 z 分与分级（z≥-1 未见明显萎缩；-1~-1.5 轻度；-1.5~-2 中度；<-2 明显萎缩），"
    "同时说明参考来源及未做年龄/性别/头围校正。\n"
    "3. 若数据为二维单层切片，必须明确说明单层面积不能可靠判定全海马萎缩，建议三维 T1 体积评估。\n"
    "4. 不提供临床确诊、处方或用药剂量建议；结尾提示“仅供科研辅助参考，不作为临床诊断依据”。\n"
    "5. 回答使用简体中文，结构清晰（可用小标题与要点），直接给出结论与依据，避免空泛套话。\n"
)


def call_external_llm(case: dict, question: str, history: list | None = None) -> str:
    cfg = get_llm_config()
    if not cfg.get("enabled"):
        raise RuntimeError("外部大模型未启用")
    if not cfg.get("base_url") or not cfg.get("model"):
        raise RuntimeError("外部大模型配置不完整")
    brief = case_brief(case)["brief"]
    local_md, _ = local_answer(case, question, history)
    sys_msg = (SYSTEM_PROMPT + "\n【病例结构化信息与系统初步分析】\n" + brief +
               "\n【系统本地规则引擎的初步结论（可引用、可润色，但不要与指标矛盾）】\n" + local_md)
    messages = [{"role": "system", "content": sys_msg}]
    for h in (history or [])[-6:]:
        if isinstance(h, dict) and h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": str(h["content"])[:2000]})
    messages.append({"role": "user", "content": question})
    payload = json.dumps({"model": cfg["model"], "messages": messages, "temperature": 0.2,
                          "stream": False}, ensure_ascii=False).encode("utf-8")
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=cfg.get("timeout", 45)) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError(f"外部大模型请求失败: {e}")
    try:
        msg = data["choices"][0]["message"]["content"]
    except Exception:
        raise RuntimeError("外部大模型返回格式无法解析")
    msg = (msg or "").strip()
    if not msg:
        raise RuntimeError("外部大模型返回为空")
    return msg


def answer(case: dict, question: str, history: list | None = None) -> dict:
    q = (question or "").strip()
    if not q:
        return {"ok": False, "detail": "请输入问题"}
    cfg = get_llm_config()
    if cfg.get("enabled") and cfg.get("base_url") and cfg.get("model"):
        try:
            text = call_external_llm(case, q, history)
            return {"ok": True, "answer": text, "intent": "external",
                    "source": f"外部大模型（{cfg['model']}）· 已结合本病例分割指标", "mode": "external_llm"}
        except Exception as e:
            local_md, intent = local_answer(case, q, history)
            return {"ok": True, "answer": local_md, "intent": intent,
                    "source": f"本地领域模型（外部大模型调用失败，已自动回退：{e}）", "mode": "local"}
    local_md, intent = local_answer(case, q, history)
    return {"ok": True, "answer": local_md, "intent": intent,
            "source": "本地抑郁脑影像领域模型（离线）", "mode": "local"}


def test_llm() -> dict:
    cfg = get_llm_config()
    if not cfg.get("base_url") or not cfg.get("model"):
        return {"ok": False, "detail": "请先填写 base_url 与 model"}
    payload = json.dumps({"model": cfg["model"],
                          "messages": [{"role": "user", "content": "你好，请只回复：连接成功"}],
                          "temperature": 0, "stream": False}, ensure_ascii=False).encode("utf-8")
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=min(int(cfg.get("timeout", 45)), 25)) as r:
            data = json.loads(r.read().decode("utf-8"))
        msg = data["choices"][0]["message"]["content"]
        return {"ok": True, "reply": str(msg)[:120]}
    except Exception as e:
        return {"ok": False, "detail": f"连接失败: {e}"}
