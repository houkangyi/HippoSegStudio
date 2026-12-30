# -*- coding: utf-8 -*-
"""Part A of the audit report: cover, executive summary, sections 1-3."""
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from rpt_lib import (Report, set_run_font, rich, shade, TEAL, DARK, GRAY, MUTED,
                     LIGHT_TEAL, LIGHT_GRAY, AMBER, AMBER_TXT, LIGHT_RED, RED,
                     GREEN_TXT, BORDER)


def cover(r: Report):
    doc = r.doc
    for _ in range(2):
        r.spacer(10)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run("首都师范大学硕士学位论文 · 第五章写作支撑材料")
    set_run_font(run, 12, bold=True, color=TEAL, east="黑体", ascii_="Arial")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("海马体分割与形态量化分析系统")
    set_run_font(run, 25, bold=True, color="0B3B36", east="黑体", ascii_="Arial")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run("第五章技术核查报告")
    set_run_font(run, 25, bold=True, color="0B3B36", east="黑体", ascii_="Arial")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run("——HippoSeg Studio v1.2.0 源代码、模型权重、运行记录与界面实测核查")
    set_run_font(run, 11.5, color=GRAY, east="宋体", ascii_="Times New Roman")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(22)
    run = p.add_run("系统版本 v1.2.0　|　核查日期 2026-12-17　|　核查性质：只读核查，不修改系统代码与模型")
    set_run_font(run, 9.5, color=MUTED)

    rows = [
        ("核查对象", "HippoSeg Studio v1.2.0（单机 B/S 架构，FastAPI + 本地浏览器前端；PyInstaller 打包的 Windows 安装版与便携版）"),
        ("文档用途", "为硕士学位论文第五章《海马体分割与形态量化分析系统设计与实现》提供可追溯的技术事实、模型对应关系、测试证据与配图"),
        ("论文上下文", "第三章：基于边界增强注意力的二维海马体分割方法（BEA-UNet）；第四章：基于 3D RAB-UNet 的三维海马体分割方法；第五章：系统设计与实现及结合大语言模型的形态量化与智能辅助分析"),
        ("核查依据", "项目源码与配置（hipseg/）、模型权重文件、运行日志（packaging/、tests/）、SQLite 数据库、打包产物（dist/）以及在安装版 v1.2.0 上实际执行的接口测试、性能测试与界面截图"),
        ("交付文件", "本报告（Word）及配图源文件目录 tests/audit_shots/；所有数值均标注出处或实测条件"),
    ]
    tbl = doc.add_table(rows=0, cols=2)
    tbl.alignment = 1
    from rpt_lib import _fixed_layout, _cell_margins
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    _fixed_layout(tbl, [3.1, 12.8])
    _cell_margins(tbl, top=90, bottom=90, left=120, right=120)
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for tag in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + tag)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "D9DEE3")
        el.set(qn("w:space"), "0")
        borders.append(el)
    tblPr.append(borders)
    for k, v in rows:
        cells = tbl.add_row().cells
        cells[0].width = Cm(3.1)
        cells[1].width = Cm(12.8)
        shade(cells[0], LIGHT_TEAL)
        p0 = cells[0].paragraphs[0]
        p0.paragraph_format.space_after = Pt(1)
        rr = p0.add_run(k)
        set_run_font(rr, 9.3, bold=True, color="0B3B36", east="黑体", ascii_="Arial")
        p1 = cells[1].paragraphs[0]
        p1.paragraph_format.space_after = Pt(1)
        p1.paragraph_format.line_spacing = 1.3
        rich(p1, v, size=9.3, color=DARK)

    r.spacer(8)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Cm(1.2)
    p.paragraph_format.right_indent = Cm(1.2)
    p.paragraph_format.line_spacing = 1.4
    rich(p, "**声明**：本报告为科研论文写作所需的技术核查与整理，不构成临床诊断依据，也不代表算法性能的正式评测结论。"
            "文中出现的病例名称均为公开数据集或演示用示例编号（如 `sub-718211`、`ADNI_xxx`），不含姓名、住院号、身份证号等个人身份信息；"
            "报告不记录、不展示任何 API 密钥、访问令牌或密码明文。核查期间仅在测试安装目录产生测试用病例数据，未修改系统源码、权重与既有配置。",
         size=9.3, color=GRAY)
    r.page_break()


def front_matter(r: Report):
    r.h1("核查结论速览")
    r.p("本次核查在安装版 HippoSeg Studio v1.2.0（Windows，CPU 推理）上，对源码、配置、权重哈希、运行日志与真实界面进行了交叉核对，并对 2D/3D 分割、形态量化、三维可视化、报告、抑郁智问与异常路径进行了实际运行测试。以下十条为对第五章写作影响最大的事实，建议在动笔前优先阅读。")

    items = [
        "**系统形态**：HippoSeg Studio v1.2.0 是单机部署的 B/S 架构 Web 应用（FastAPI + uvicorn 仅监听 127.0.0.1，浏览器前端 + SQLite + 单 worker 任务队列），不依赖 GPU，已打包为 Windows 安装版（272.3 MiB）与便携版（265.8 MiB），冻结版回归测试全部通过。",
        "**二维分割模型与第三章不一致（最重要）**：系统实际启用且唯一对用户开放的 2D 模型是 Attention U-Net 基础网络（左：原 ADNI-Left `best_model.pth`，右侧：在其上微调的右侧专用网络 `attnunet_2d_right.pth`），并非第三章的 BEA-UNet。BEA-UNet v5 的代码与权重虽保留在仓库和安装包中（`bea5_mdd_f1.pth`），但 `jobs._process` 强制 2D 使用 `2d_bilateral`，`/api/models` 也不列出 `2d_bea5`；实测其权重在 ADNI 冠状切片上几乎无有效输出。**第五章不能写“系统已集成第三章 BEA-UNet 并完成验证”。**",
        "**三维分割模型与第四章一致**：默认 3D 模型即第四章 3D RAB-UNet 的原始权重 `f1_rabunet3d_best.pth`（系统中为 `rabunet3d_f1.pth`，SHA-1 相同；10.70 M 参数，验证集 Dice 0.8786，checkpoint epoch 49）。固定 ROI `[39:167, 66:194, 95:223]`→128³、非零体素 1%/99% 分位裁剪 + z-score、64³ patch / stride 32 高斯加权滑窗、每类最大连通域 + 填孔后处理均与原工程一致，并可将标签 1/2 还原为原始网格的 17/53 写出 NIfTI。",
        "**形态量化**：3D 体积按 `n × sx × sy × sz` 计算，spacing 取自 NIfTI header 的 zooms（实测 0.8×0.8×0.8 mm），不是由 affine 行列式或重采样得到；表面积用暴露面计数法；不对称指数定义为 `|VL−VR|/(VL+VR)`；实测病例左 4.3392 mL、右 4.4042 mL、总体积 8.7434 mL、不对称指数 0.0074（0.74%）、左右比 0.9852。2D 仅输出像素级指标，`area_mm2` 因流水线未传入 spacing 恒为 `null`。Dice/IoU/HD95/ASSD 代码已实现，但系统没有金标准（gt）上传入口，正常运行流程中不会被计算。",
        "**可视化**：2D 为灰度图上红色半透明掩膜叠加；3D 提供轴状/冠状/矢状三视图与基于 threshold+morphology+smoothing 的四部件 WebGL 网格（头部、大脑、左海马、右海马；实测顶点/面数完整），使用 three.js r128 + OrbitControls 支持旋转、缩放、平移、自动旋转与分层显隐，并可按三个解剖轴实时切换切片。注意头/脑网格是近似表面重建，仅用于三维示意，不得作为解剖分割或测量依据。",
        "**大语言模型机制的真实定位**：系统**没有**自研、微调或本地部署任何大语言模型。所谓“抑郁智问”由两部分组成：默认的本地抑郁脑影像领域规则引擎（参考值 z 分级、不对称阈值、意图分类、固定免责声明），以及可选的通用大模型 OpenAI 兼容 API 调用（默认配置 `deepseek-chat`，默认关闭）。本地问答数值与 `metrics_json` 一致；外部调用仅验证了“失败自动回退本地”路径（2.07 s），**真实成功链路未验证**；无 RAG、无向量知识库、无程序化数值/格式/引用校验、无结构化 JSON 输出约束。报告由固定模板生成，不调用大模型。",
        "**测试与性能**：2D 端到端 1.69 s；3D 端到端约 19.7 s（其中 128³ 滑窗推理约 13.94 s，CPU 无 GPU）；三维切片首次约 870 ms、之后单次 27–56 ms、缓存命中 10–39 ms；服务进程工作集约 862 MB、峰值约 1.07 GB；PDF 报告 2 页 0.21 MB（中文与图正常嵌入）。右侧专用模型相对镜像基线在验证集/测试集上 Dice 由 0.4336/0.4531 提升至 0.7277/0.7193。",
        "**已发现的缺陷**：① HTML 报告图片路径错误（引用不存在的 `figures/` 子目录，图片不显示；PDF 正常）；② `POST /api/segment` 传入非 JSON 的 `ids` 时返回 500；③ 不存在的病例 id 可入队且 200，随后被 worker 静默丢弃；④ 外部 LLM 输出无程序化事实校验；⑤ 默认账号 `admin/123456`，API Key 与密码明文存于本机 `settings.json`（界面仅掩码显示）。",
        "**尚未实现 / 未验证**：第三章 BEA-UNet 在系统中的正式接入与复测、gt 上传与精度指标流程、2D 毫米级面积、LLM 输出数值自动校验、RAG/知识库、对话持久化与导出、报告嵌入 LLM 解读、多用户/远程部署与并发调度、GPU 推理路径、真实外部 LLM 成功调用与长时稳定性测试。上述内容均不得在论文中写成“已实现”或“已通过测试”。",
        "**写作原则**：第五章应围绕“将第三章、第四章算法工程化并扩展形态量化与 LLM 辅助分析”展开，但涉及 2D 模型时须如实说明实际部署的是 Attention U-Net 基线与右侧微调模型，BEA-UNet v5 仅为保留代码/权重、尚未启用；对大语言模型应表述为“本地领域规则引擎 + 可选外部通用大模型 API 的科研辅助问答”，不能表述为新提出的 LLM 算法，也不能表述为临床诊断工具。",
    ]
    r.numbered(items, size=10)
    r.spacer(4)

    r.p("**状态标识约定**（全文各表统一使用）：", after=3)
    r.table(
        ["标识", "含义", "判定标准"],
        [
            ["【已验证】", "已实现并经过本次实测", "在安装版 v1.2.0 实际运行，结果与预期一致，有日志/截图/数值佐证"],
            ["【未验证】", "已实现但本次未完成真实成功路径验证", "代码与入口存在，受环境或数据限制未实际走通（如无有效 API Key、无金标准）"],
            ["【有缺陷】", "已实现但存在明确缺陷或重要限制", "实测发现错误、缺失或限制，论文中必须如实说明或修复后再写"],
            ["【未实现】", "尚未实现或仅有计划", "无对应代码入口或未接入生产流程"],
            ["【部分验证】", "仅验证部分分支或少量样本", "如仅验证失败回退、仅验证单病例，不能外推为全面通过"],
        ],
        widths=[2.3, 5.0, 9.0],
        status_cols=(0,),
        first_col_bold=True,
        align_center_cols=(0,),
    )

    r.spacer(2)
    r.p("**报告目录**", size=11.5, color=TEAL, bold=True, before=6, after=4)
    toc = [
        "一、系统总体情况（定位、功能、对象场景、技术架构、模块关系、业务流程、开发完成度）",
        "二、二维与三维分割模型集成核查（与第三、四章模型逐一对照、预处理、推理、后处理、输出差异）",
        "三、可视化与形态量化（三视图、三维重建与交互、指标公式/单位/实现、实测结果、导出与历史查询）",
        "四、大语言模型辅助分析机制（真实定位、本地规则、外部 API、提示词与约束、报告生成、链路总结）",
        "五、系统测试与验证（环境、功能与接口测试、性能资源、异常测试、待补测试清单、缺陷清单）",
        "六、毕业论文配图（示意图与真实界面截图，共 15 幅，逐图说明来源与写法）",
        "七、创新点总结与论文写作建议（创新点边界、第五章目录建议、各节技术要点、答辩问题）",
        "八、报告交付说明（交付清单、依据索引、隐私处理、功能状态总表、附录索引）",
    ]
    for t in toc:
        par = r.doc.add_paragraph()
        par.paragraph_format.left_indent = Cm(0.4)
        par.paragraph_format.space_after = Pt(1)
        rich(par, t, size=9.8, color="374151")
    r.page_break()


def section1(r: Report):
    r.h1("一、系统总体情况")

    r.h2("1.1 系统定位与建设目标")
    r.p("HippoSeg Studio 是一套面向抑郁症脑影像研究的海马体分割与形态量化辅助分析系统，当前版本 v1.2.0。其建设目标可以概括为三个层次：第一，把论文第三章的二维海马体分割算法与第四章的三维海马体分割算法工程化为一个可安装、可交互、可复现的完整软件系统；第二，在分割结果之上自动完成左右海马体的形态量化（体积、表面积、三轴径、不对称指数等）、三维可视化与分析报告生成；第三，引入大语言模型辅助分析能力，对量化指标进行科研层面的解读与问答，形成“影像导入—自动分割—形态量化—三维可视化—辅助分析—报告导出”的闭环。")
    r.p("需要明确的是，该系统的定位是**科研辅助工具**，服务对象是研究人员与研究生，不是医疗器械或临床诊断系统；其所有输出（包括大语言模型生成的文字）均带有科研辅助声明，不能替代临床诊断与治疗决策。系统默认离线单机运行，数据保存在本机用户目录；只有在用户主动开启“外部大模型”模式时，才会将病例指标与提问文本发送至用户配置的第三方 API。")

    r.h2("1.2 系统功能总览")
    r.p("系统前端为单页应用，左侧导航共七个功能页签：数据上传、数据管理、海马体分割、结果可视化、形态量化分析、抑郁智问、系统设置。各模块的主要功能、入口与实现状态如下表所示（状态的详细证据见第二至五章）。")
    r.table(
        ["功能模块", "主要功能", "前端 / 接口", "状态", "详见"],
        [
            ["数据上传", "上传 MRI 影像（2D 冠状位切片 PNG/JPG/TIF；3D NIfTI `.nii/.nii.gz` 或 NPZ），自动识别模态、写入 uploads/ 并登记 SQLite；拒绝不支持的格式（返回 400）", "上传页；`POST /api/upload`", "【已验证】", "5.3"],
            ["数据管理", "病例列表、状态与模型信息查看、统计、更新备注/受试者字段、删除病例及结果文件", "数据管理页；`/api/cases`、`/api/cases/{id}`、`/api/stats`", "【部分验证】列表/详情已验证；删除清理未单独实测", "3.7"],
            ["海马体分割", "勾选一个或多个未分割病例，选择模型后入队；单 worker 顺序执行 2D/3D 分割，显示状态与进度", "分割页；`GET /api/models`、`POST /api/segment`", "【已验证】", "2.4、5.2"],
            ["结果可视化", "2D 叠加图；3D 三视图、可交互三维模型（头/脑/左右海马）、三轴切片滑块；下载 NIfTI/掩膜、打开 PDF/HTML 报告", "结果页；`/api/cases/{id}/viewer|slice|mesh` 等", "【已验证】三维切片与网格；HTML 报告有缺陷", "3.1–3.3"],
            ["形态量化分析", "展示 2D/3D 形态指标表与左右体积柱状图；3D 体积、表面积、三轴径、质心、不对称指数、左右比", "量化页；读取 `metrics_json`", "【已验证】", "3.4、3.5"],
            ["抑郁智问", "基于当前病例分割与量化结果进行问答；本地领域规则引擎（默认/离线）或外部 OpenAI 兼容大模型（可选）；领域模型设置与连接测试", "智问页；`/api/cases/{id}/brief|chat`、`/api/llm/config|test`", "【部分验证】本地问答已验证；外部成功链路未验证；失败回退已验证", "四"],
            ["系统设置", "修改登录密码、查看系统版本与数据目录信息；账号会话认证", "设置页；登录接口", "【已验证】登录；改密未单独实测", "1.4"],
            ["报告与导出", "分割完成后自动生成 `report.html` 与 `report.pdf`（量化表 + 图）；结果页提供 NIfTI/掩膜下载", "结果页；`/api/file`、结果目录文件", "【部分验证】PDF 与量化表已验证；HTML 图片缺失", "3.6、5.7"],
            ["自动分割与去碎点", "2D 双侧分别推理：左侧原模型、右侧专用微调模型（缺失时镜像回退）；每侧最大连通域、闭运算、填孔、小碎片丢弃；概率阈值 0.5", "`hipseg/core/infer2d.py`", "【已验证】", "2.2"],
            ["三维重建与渲染", "由原始 T1 与分割标签提取头部、大脑、左右海马四个网格（v3），WebGL 交互查看", "`hipseg/core/mesh3d.py`、`viewer3d.html`", "【已验证】", "3.3"],
        ],
        widths=[2.35, 6.35, 4.55, 1.75, 1.3],
        font_size=8.4,
        status_cols=(3,),
        first_col_bold=True,
        caption="表 1-1　系统功能总览与本次核查状态",
    )

    r.h2("1.3 使用对象与应用场景")
    r.bullets([
        "**科研人员与研究生**：对单个受试者的二维冠状位切片或三维 T1 加权影像执行海马体分割，获取可量化的形态指标、三维示意图和可引用的分析报告；也可用于论文算法效果的定性展示。",
        "**抑郁障碍脑影像研究场景**：系统内置成人海马体积参考范围（左 4.10±0.45 mL、右 4.22±0.45 mL），按 z 分给出“未见明显萎缩 / 轻度 / 中度 / 明显”的科研分级提示，并计算左右不对称指数，用于辅助解读而不是诊断；当本地已完成 3D 病例数≥5 时，参考均值与标准差自动改用本地队列统计。",
        "**教学与答辩演示场景**：完整的 B/S 界面、三视图与可旋转三维模型、端到端量化与报告，适合现场演示系统闭环；安装包为单机免配置，便于评审机上复现。",
        "**不适用场景**：临床诊断、急诊决策、PACS/放射科工作流集成、多中心多用户并发、非 T1 加权影像或其他解剖结构分割。系统未做年龄、性别、颅内总体积（ICV）校正，不能用于人群常模判定。",
    ])

    r.h2("1.4 技术架构（B/S 架构判定）")
    r.callout("架构判定：B/S（浏览器/服务器），单机本地部署",
              ["系统前端是运行在本机浏览器中的单页应用（`index.html` + `app.js` + `style.css`，三维查看器为 `viewer3d.html`），"
               "后端是 FastAPI + uvicorn 服务，默认监听 `127.0.0.1:8765`（端口可在 `settings.json` 中配置，本次测试使用 8777）。"
               "所有业务逻辑、模型推理、数据库与文件存储均在服务端完成，浏览器不承担计算；没有任何独立桌面客户端或 C/S 通信协议。",
               "与传统多用户 B/S 系统不同，它只绑定回环地址、默认单账号（`admin`）、SQLite 本地库、单 worker 任务队列，属于“单机工具型 B/S 应用”。论文中建议表述为“基于 B/S 架构的单机 Web 系统”，并注明仅本机访问、数据不出本机（外部 LLM 模式除外）。"])
    r.p("系统分层与主要技术选型如下表；总体架构图见图 5-2（第六章）。")
    r.table(
        ["层次", "技术 / 组件", "说明"],
        [
            ["表现层", "HTML5 + 原生 JavaScript + CSS；three.js r128（本地 vendor）+ OrbitControls；Canvas/图片切片", "单页应用，七个功能页签；结果页以 iframe 嵌入 `viewer3d.html`，通过 `mesh` 查询参数加载网格 JSON；切片滑块请求后端渲染 PNG，前端内存缓存"],
            ["服务层", "FastAPI 0.162.5 + uvicorn 0.54.0；Python 3.10.11", "REST 接口、Cookie 会话认证、静态资源、multipart 文件上传；仅监听 `127.0.0.1`"],
            ["任务调度", "`hipseg/core/jobs.py` 单后台线程 + 队列", "`/api/segment` 入队即返回；单 worker 顺序处理 2D/3D，任务失败写入 `status=error` 与 `error` 字段；前端每 2 s 轮询刷新"],
            ["算法与业务层", "PyTorch 2.4.1+cpu、MONAI 1.5.2；`infer2d.py`、`infer3d.py`、`morphology.py`、`visualization.py`、`mesh3d.py`、`report.py`、`brain_llm.py`", "2D 推理、3D ROI 预处理/滑窗推理、形态指标、三视图与网格、PDF/HTML 报告、当地规则问答与外部 LLM 调用"],
            ["模型与权重", "6 个 `.pth` 权重，合计约 85 MB（`hipseg/weights/`）", "2D：`attnunet_2d_bilateral.pth`、`attnunet_2d_right.pth`、`bea5_mdd_f1.pth`（未启用）、`attnunet_2d_fallback.pth`；3D：`rabunet3d_f1.pth`、`unet3d_fallback.pth`"],
            ["数据存储", "SQLite `hipseg.db`；文件目录 `user_data/uploads/`、`results/<id>/`、`cache/`、`reports/`；`settings.json`", "冻结安装后数据根目录为 exe 同级的 `user_data/`；开发态为 `hipseg/data/`；病例记录在 `cases` 表，量化指标以 JSON 文本存入 `metrics_json`"],
            ["运行环境", "Windows 11，Intel Core Ultra 9 285H（16 核 16 线程），31.4 GB 内存，无可用 CUDA（CPU 推理）", "设备检测优先 `cuda`，不可用时自动回退 `cpu`；本次所有实测均为 CPU"],
            ["打包与交付", "PyInstaller 单目录程序 + 自解压安装器；`packaging/installer.py`、`hipseg.spec`", "产物：`HippoSegStudio_Setup.exe`（285,540,296 B ≈ 272.3 MiB）与 `HippoSegStudio_Portable.zip`（278,747,638 B ≈ 265.8 MiB），构建时间 2026-12-16 23:09"],
            ["代码规模", "`hipseg/` 下 21 个 Python 文件，合计 3,856 行（不含 tests/ 与 packaging/ 脚本）", "另有前端静态文件、打包脚本与测试脚本若干"],
        ],
        widths=[1.85, 6.4, 8.05],
        font_size=8.4,
        first_col_bold=True,
        caption="表 1-2　系统技术架构与实现选型",
    )

    r.h2("1.5 模块划分与模块关系")
    r.p("功能模块图见图 5-3。后端按职责分为五组，关系如下：")
    r.bullets([
        "**入口与认证（`web/app.py`）**：提供页面与全部 REST 接口、Cookie 会话、静态资源与受控文件下载（`/api/file` 限制在数据根目录内）。",
        "**病例与任务（`core/database.py`、`core/jobs.py`）**：`cases` 表登记病例名称、模态、路径、状态、所用模型、结果路径、`metrics_json` 与报错；`jobs` 队列按病例模态调用对应推理器，并串起“分割 → 结果保存 → 量化 → 可视化/网格 → 报告”的后处理流水线。",
        "**分割推理（`core/infer2d.py`、`core/infer3d.py`，模型定义在 `models/`）**：2D 输出双侧二值掩膜与概率图；3D 输出 ROI 标签并还原到原始网格保存 NIfTI。`jobs._process` 对 2D 强制 `2d_bilateral`；3D 默认 `3d_rabunet`，可选 `3d_unet`。",
        "**量化与可视化（`core/morphology.py`、`core/visualization.py`、`core/mesh3d.py`、`core/report.py`）**：量化读取 2D 掩膜或 3D ROI 标签与 spacing；可视化生成叠加图、三视图与四部件网格；报告模块用固定模板把指标表和图片排版成 HTML 与 PDF。",
        "**智能辅助（`core/brain_llm.py`）**：读取病例的 `metrics_json`、模态与掩膜摘要构造事实 brief，先由本地规则引擎生成回答；若用户在设置中启用了外部大模型，则组装提示词调用 OpenAI 兼容接口，失败或空返回时自动回退本地回答。该模块不参与分割与量化计算，也不写回指标。",
    ])
    r.p("数据流可以概括为：浏览器 → `/api/upload` → `uploads/` + SQLite → `/api/segment` → 任务队列 → 推理器 → `results/<id>/`（掩膜、概率、NIfTI、网格、三视图、报告）→ `metrics_json` 写库 → 结果页/量化页/智问页读取。")

    r.h2("1.6 完整业务流程")
    r.p("端到端业务流程见图 5-4，具体步骤如下：")
    r.numbered([
        "**启动与登录**：运行 `HippoSegStudio.exe`，程序加载 `settings.json` 中的端口与账号，自动打开浏览器访问 `http://127.0.0.1:<端口>/`；用户以账号密码登录（默认 `admin/123456`，建议首次使用即修改）。",
        "**导入影像**：在“数据上传”页选择单个或多个文件。系统按扩展名与内容识别模态：图片（PNG/JPG/TIFF 等）记为 2D，NIfTI（`.nii/.nii.gz`）与 NPZ 记为 3D；不支持的格式返回 400 并提示。上传完成后病例状态为 `unsegmented`，原始文件保存至 `uploads/`。",
        "**选择病例与模型**：“海马体分割”页勾选待处理病例（支持单选/全选），2D 模型固定为“双侧海马分割网络（左右专用，默认）”，3D 可选“3D RAB-UNet（本文方法，推荐）”或“3D U-Net（基础方案）”；点击“自动分割”提交 `/api/segment` 入队。",
        "**2D 分割流水线**：读取切片 → 灰度化并转置为 (W,H) → 双线性缩放至 256×256 → 实例 min-max 归一化 → 左侧原模型与右侧专用模型（或镜像回退）分别推理 → 概率图缩放回原尺寸 → 阈值 0.5 → 每侧最大连通域 + 闭运算 + 填孔 + 小碎片丢弃 → 双侧掩膜与概率图。结果写入 `results/<id>/mask.png`、`prob.npy`、`overlay.png`，并计算 2D 指标。",
        "**3D 分割流水线**：读取整脑 NIfTI → 按固定 ROI 裁剪为 128³（不足时居中补零）→ 非零体素 1%/99% 分位裁剪 + z-score → 64³/stride 32 高斯加权滑窗推理（默认 TTA 关闭）→ softmax + argmax → 每类保留最大连通域并填孔 → ROI 标签（0/1/2）。随后将 1/2 映射回 17/53 写回原始网格保存 `segmentation.nii.gz`（保留 affine/header），并计算 3D 指标、生成三视图与头/脑/海马网格。",
        "**量化与报告**：`jobs._process` 在分割后自动调用 `analyze_2d` 或 `analyze_3d`，并生成 `report.html` 与 `report.pdf`；全部完成后病例状态置为 `segmented`、进度 100，写入模型名与 `metrics_json`。",
        "**查看与交互**：在“结果可视化”页查看任务信息、2D 叠加图或 3D 三视图与交互模型；拖动三轴滑块切换切片；“形态量化分析”页查看指标与柱状图；下载 NIfTI/掩膜或打开报告。",
        "**辅助问答（可选）**：在“抑郁智问”页选择已分割病例，系统读取量化结果生成事实 brief 与推荐问题；用户提问后由本地领域引擎回答，若已启用外部大模型则尝试调用并在失败时自动回退；所有回答带科研辅助声明，不写入报告，也不持久化。",
        "**数据管理**：病例与结果保留在本机 SQLite 与 `user_data/` 中，可在数据管理页查看或删除；删除病例时会同步清理其上传文件与结果目录。",
    ], size=10)

    r.h2("1.7 开发完成度评估")
    r.p("系统已经完成从算法到可交付软件的主要工程化工作，并在安装版上完成了核心链路验证：源代码 21 个 Python 模块约 3,856 行；模型权重 6 个约 85 MB；安装包与便携版均可生成并启动；v1.2.0 的冻结版回归脚本记录为 ALL PASS。核心功能（2D 分割、3D 分割、量化、三视图与三维交互、PDF 报告、本地问答、外部 LLM 失败回退）均已实际跑通。")
    r.p("但开发完成度不等于论文所述内容的全面验证。按照本文状态标识，当前可归结为：**已完成并验证**的是工程集成、三维分割与量化、三维可视化、本地领域问答与报告导出主链路；**已完成但有缺陷或限制**的是 HTML 报告图片、非法参数校验、入队存在性检查、2D 毫米面积、LLM 输出校验、对话持久化与安全默认值；**已实现但未验证**的是外部大模型成功调用、删除清理流程、Dice/HD95 指标的实际运行；**未实现**的是 BEA-UNet 在系统中的正式启用与复测、RAG/知识库、报告嵌入 LLM 解读、多用户并发与远程部署。各功能状态总表见第八章表 8-2。")
    r.page_break()


def section2(r: Report):
    r.h1("二、二维与三维分割模型集成核查")

    r.h2("2.1 核查结论：论文模型与系统实际模型对照")
    r.callout("核心差异提示（务必在第五章如实处理）",
              ["第三章提出的 **BEA-UNet** 与系统实际启用的二维模型**不一致**。系统默认且唯一对用户开放的二维模型为 **Attention U-Net**：左侧使用原工程 ADNI-Left 权重 `best_model.pth`（系统内重命名为 `attnunet_2d_bilateral.pth`），右侧使用在该数据上微调的右侧专用网络 `attnunet_2d_right.pth`。",
               "BEA-UNet v5 的网络定义与 MDD 数据权重（`bea5_mdd_f1.pth`，对应 `suite_bea5_mdd_f1_best.pth`）仍保留在仓库和安装包中，`infer2d._load` 也保留了 `2d_bea5` 分支，但 `jobs._process` 对 2D 无条件强制 `model_key = \"2d_bilateral\"`，`/api/models` 的 2D 列表只有 `2d_bilateral`。在 ADNI 冠状位示例切片上实测 `2d_bea5` 几乎无有效前景输出（掩膜合计约 28 像素，而 `2d_bilateral` 为 657 像素）。",
               "**因此第五章不能写“系统集成了第三章提出的 BEA-UNet 并完成验证”**；只能如实写“保留 BEA-UNet 代码与权重，当前生产流程启用的二维模型为 Attention U-Net 基线与右侧微调网络”，或先完成 BEA-UNet 的接入适配与重新评测（本次核查未修改代码）。",
               "第四章 **3D RAB-UNet** 与系统默认三维模型**一致**：权重文件 SHA-1 相同，预处理、滑窗推理、后处理与空间还原与原工程一致，详见 2.3。"])
    r.table(
        ["论文章节", "论文方法", "系统内对应实现", "是否生产启用", "本次核查结论"],
        [
            ["第三章", "BEA-UNet（边界增强注意力 2D 分割）", "`bea_unet_v5.py`、`build_v5`、权重 `bea5_mdd_f1.pth`（`2d_bea5`）", "否：`jobs._process` 强制 2D 走 `2d_bilateral`，`/api/models` 不暴露；仅代码路径保留", "代码与权重存在；MDD 权重在 ADNI 切片上实测几乎无输出；【未作为系统模型启用】"],
            ["基础对照（非第三章）", "Attention U-Net（ADNI-Left 基线）", "`build_attnunet_1ch`（MONAI AttentionUnet）、权重 `attnunet_2d_bilateral.pth`（SHA-1 与原 `best_model.pth` 相同）", "是：2D 左侧默认网络", "【已验证】系统实际 2D 主力模型"],
            ["工程补充（非论文章节）", "右侧海马专用微调网络", "`attnunet_2d_right.pth`，同一 Attention U-Net 结构，右侧数据微调", "是：2D 右侧默认网络；缺失时镜像回退", "【已验证】实测 val/test Dice 较镜像基线显著提升（2.2.4）"],
            ["第四章", "3D RAB-UNet（残差注意力 + 扩张卷积 + 滑窗）", "`networks3d.UNet3D`（`build_model(\"rabunet3d\", nclass=3)`）+ `blocks.py`；权重 `rabunet3d_f1.pth`", "是：3D 默认模型", "【已验证】权重 SHA-1 与原 `f1_rabunet3d_best.pth` 相同；详细参数见 2.3"],
            ["基础对照（非第四章）", "3D U-Net", "`build_model(\"unet3d\")`；权重 `unet3d_fallback.pth`", "可选：`/api/models` 暴露为“3D U-Net（基础方案）”", "权重可加载；本次未单独评测其分割效果（【未验证】）"],
        ],
        widths=[2.05, 3.35, 5.5, 3.05, 2.35],
        font_size=8.2,
        first_col_bold=True,
        caption="表 2-1　论文第三、四章模型与系统实际模型的对应关系",
    )

    r.h2("2.2 二维分割模型集成核查")

    r.h3("2.2.1 实际权重、网络结构与来源核查")
    r.p("系统 2D 分割的网络定义位于 `hipseg/models/attn_unet_1ch.py`：`build_attnunet_1ch()` 构建 MONAI `AttentionUnet`，单通道输入、2 类输出，`channels=(16, 32, 64, 128)`、`strides=(2, 2, 2)`、卷积块归一化采用 `BatchNorm→InstanceNorm(affine=True)`，参数量约 0.494 M。加载时对 checkpoint 取 `model`/`state_dict` 字段后 `strict=True` 载入。实际权重与启用情况见下表。")
    r.table(
        ["配置键 / 文件", "网络", "参数量", "SHA-1（前 8 位）", "来源与实测情况", "是否启用"],
        [
            ["`2d_bilateral` / `attnunet_2d_bilateral.pth`", "Attention U-Net（1 通道）", "约 0.494 M", "`fd07cf01`", "与原工程 `Attention u-net/weights/best_model.pth` 为同一文件；对应 ADNI-Left 基线模型；左侧推理使用", "【已验证】是（左）"],
            ["`2d_right` / `attnunet_2d_right.pth`", "Attention U-Net（1 通道）", "约 0.494 M", "`89eb36bc`", "在同一结构上基于 ADNI 右侧数据微调；训练日志 `packaging/train_right3.log`：104 个 epoch，最优 epoch 3，验证 Dice≈0.7277；右侧推理使用", "【已验证】是（右）"],
            ["`2d_bea5` / `bea5_mdd_f1.pth`", "BEA-UNet v5（`build_v5(in_channels=3, num_classes=2, dist_gate_idx=(3,))`）", "约 1.998 M", "`c346d735`", "与原工程 `Attention u-net/weights/suite_bea5_mdd_f1_best.pth` 为同一文件；MDD 数据（OpenNeuro ds003653，SynthSeg 伪标签）fold1 Dice≈0.899；在 ADNI 切片上实测几乎无输出（示例切片掩膜合计 28 像素）", "【有缺陷】否（保留未启用）"],
            ["`2d_attnunet` / `attnunet_2d_fallback.pth`", "Attention U-Net（2.5D 兼容分支）", "—", "—", "旧版 2.5D 分支的降级权重；生产路径未使用", "未启用"],
        ],
        widths=[4.35, 3.0, 1.45, 1.45, 4.55, 1.5],
        font_size=8.2,
        status_cols=(5,),
        caption="表 2-2　二维权重文件核查（SHA-1 为实际计算结果的前 8 位）",
    )
    r.p("**关于“2.5D 相邻切片”**：`infer2d.py` 中确实保留了 `build_25d(slices)`（将 1 张图复制为 3 通道，或拼接 `[a,a,b]`、`[prev,cur,next]`）以及 `Segmenter2D.predict(pil_img, neighbor_prev, neighbor_next)` 的相邻切片接口，`segment_2d` 也接受 `neighbors` 参数；但该逻辑只服务于旧版 2.5D 模型（`2d_bea5`/`2d_attnunet` 分支）。系统当前实际使用的 `2d_bilateral` 在 `predict` 入口即转入 `_predict_bilateral`，只对**单张切片**做 1 通道推理，**没有使用相邻切片上下文**；`jobs._process` 调用 `engine.predict(pil)` 时也没有传入前后切片。论文中不应把当前系统描述为“2.5D 相邻切片推理系统”。")

    r.h3("2.2.2 预处理、推理与后处理流程")
    r.p("2D 分割的完整计算链路集中在 `hipseg/core/infer2d.py`，具体如下表：")
    r.table(
        ["步骤", "实际操作与公式", "代码位置"],
        [
            ["读取与灰度化", "打开图片并转 RGB，再转灰度 `L`；`np.array(gray).T` 得到 (W,H)", "`Segmenter2D._attn_input`、`segment_2d`"],
            ["缩放", "双线性插值（`F.interpolate`，`align_corners=False`）放大/缩小至 256×256，并裁剪到 [0,255]", "`_resize`、`_attn_input`"],
            ["归一化", "实例级 min-max：`(a − min(a)) / max(max(a)−min(a), 1e-6)`，结果为 (W,H) 的 float32，作为单通道输入", "`_attn_input`"],
            ["左/右推理", "输入张量 (1,1,256,256)；左侧用 `model`、右侧用 `right_model`；分别取 `softmax(dim=1)[:,1]` 作为海马前景概率；无右侧权重时对水平翻转图像用同一模型推理后再翻回（镜像回退）", "`_predict_bilateral`"],
            ["概率还原", "将 (W,H) 概率转回 (H,W)，双线性缩放回原图尺寸 (w,h)；中间以 uint8（0–255）量化后再除以 255", "`_to_orig_prob`"],
            ["二值化与去碎点", "阈值 0.5 得到每侧掩膜；`_clean_mask`：保留最大连通域、闭运算、填孔、丢弃小碎片；若两侧重叠按概率高者保留；若较小一侧 < max(12 px, 12%×较大侧) 则整侧视为噪声清零", "`_clean_mask`、`_predict_bilateral`"],
            ["融合输出", "前景概率 `prob = max(prob_l, prob_r)`；输出二值掩膜 `mask = (mask_l | mask_r)`，uint8", "`_predict_bilateral`"],
            ["结果保存与指标", "`mask.png`（0/255）、`prob.npy`、`overlay.png`（红半透明叠加，α=0.55）；调用 `analyze_2d(mask, prob)` 计算 2D 指标", "`jobs._process`、`morphology.analyze_2d`"],
        ],
        widths=[2.2, 10.0, 4.1],
        font_size=8.4,
        first_col_bold=True,
        caption="表 2-3　二维分割预处理、推理与后处理实现",
    )
    r.p("在 4 张 ADNI 冠状位示例切片上的功能核验（`tests/check_user_cases.py`）：系统对每张切片均输出左右成对掩膜，例如某示例切片 657 像素（连通域 344/313）、某切片 575 像素（336/239）、另两张分别为 527 像素（311/216）与 130 像素（79/51）；与单层人工标注对照的切片级 Dice 约 0.67–0.70（仅作功能核验，样本极少，不构成性能评测）。")

    r.h3("2.2.3 右侧专用模型的训练与对比评测")
    r.p("右侧海马专用模型是本系统在工程上的一个补充设计：直接复用左侧模型推理右侧时，形态与位置差异导致性能明显下降；因此在同一 Attention U-Net 结构上以右侧数据微调得到 `attnunet_2d_right.pth`。本次核查使用 `tests/eval_right_cmp.py` 在验证集（132 例）与测试集（173 例）上对比了“水平翻转镜像基线”与“右侧专用模型”的 Dice：")
    r.table(
        ["数据划分", "样本数", "镜像基线 Dice", "右侧专用模型 Dice", "提升"],
        [
            ["验证集（val）", "132", "0.4336", "0.7277", "+0.2941"],
            ["测试集（test）", "173", "0.4531", "0.7193", "+0.2662"],
        ],
        widths=[3.1, 1.8, 3.4, 4.0, 3.0],
        font_size=8.8,
        align_center_cols=(0, 1, 2, 3, 4),
        caption="表 2-4　右侧海马：镜像基线 vs 右侧专用模型（Dice，本次实测）",
    )
    r.p("训练日志 `packaging/train_right3.log` 记录的最优验证 Dice 为 0.7277、测试 hard 指标 0.7193、soft 指标 0.6918，与本次独立复评一致。这一提升可以写入第五章作为“双侧专用建模”的工程优化依据，但应说明它是二维切片级 Dice，样本来源为 ADNI 相关数据，不等同于三维体积精度。")

    r.h3("2.2.4 二维输出类别与保存形式")
    r.p("2D 输出为单通道二值掩膜（前景=1，背景=0），左右海马在掩膜上合并为“前景”，不保存左右标签图。结果目录 `results/<id>/` 包含 `mask.png`（前景 255）、`prob.npy`（float32 前景概率）、`overlay.png`（红色叠加）。2D 的聚合指标写入 `metrics_json`（面积像素、周长、长短轴、圆形度、质心、包围盒、平均概率），不分别存储左右指标；抑郁智问模块在需要时会按 x 坐标质心把连通域分成左右两侧再计算面积比（见 4.2）。")
    r.callout("2D 小节结论", [
        "系统 2D 分割链路完整、可运行，右侧专用模型显著优于镜像基线；但实际模型是 Attention U-Net 体系，而不是论文第三章的 BEA-UNet。",
        "若第五章希望体现“第三、四章算法均被系统集成”，至少需要在论文中明确区分“已集成并启用（3D RAB-UNet）”“仓库保留但未启用（BEA-UNet v5）”“工程补充（右侧微调模型）”，或者补齐 BEA-UNet 的接入与 ADNI 数据评测后再表述为集成。"])


def section2_3(r: Report):
    r.h2("2.3 三维分割模型集成核查")

    r.h3("2.3.1 权重、网络结构与训练配置")
    r.p("系统三维分割默认模型为 3D RAB-UNet，权重 `hipseg/weights/rabunet3d_f1.pth` 与原工程 `3D RAB-UNet/weights/f1_rabunet3d_best.pth` 的 SHA-1 完全一致（前 8 位 `b27fdad3`），即论文第四章所用模型的原权重，未经过再训练或蒸馏。核查信息如下：")
    r.table(
        ["项目", "实际配置 / 数值", "依据"],
        [
            ["权重键 / 文件", "`3d_rabunet` → `rabunet3d_f1.pth`；`3d_unet` → `unet3d_fallback.pth`", "`config.WEIGHTS`"],
            ["参数规模", "3D RAB-UNet 约 10.70 M 参数；3D U-Net 降级权重约 5.89 M", "权重张量统计"],
            ["checkpoint", "epoch 49，`val_dice = 0.8786`；原运行日志 `3D RAB-UNet/outputs/f1_rabunet3d.run.log`", "checkpoint 字段与日志"],
            ["训练配置", "输入通道 1；`channels=[16,32,64,128]`、bottleneck 256；RAB 位于编码器 2/3/4 级（`rab_levels=[2,3,4]`）；DM 位于 bottleneck；epochs 50、batch 2、lr 3e-4；数据划分 54 训练 / 13 验证 / 19 测试", "原工程训练日志"],
            ["网络结构", "`networks3d.UNet3D`：编码器 4 级 + bottleneck，解码器 4 级，跳跃连接拼接；`rabunet3d` 由 `build_model` 内部强制 `block=\"res\"`、`use_rab=True`、`use_dm=True`，RAB 为残差通道-空间注意力块，DM 为多尺度扩张卷积模块", "`networks3d.py:29–110`、`blocks.py:106–160`"],
            ["加载方式", "`Segmenter3D._load` 调用 `build_model(\"rabunet3d\", nclass=3, ch=(16,32,64,128), bottleneck=256, use_rab=False, use_dm=False, use_gate=False)`；注意 `build_model` 对 `rabunet3d` 会弹出并忽略这三个开关，实际仍按完整 RAB+DM 构建；`load_state_dict(strict=True)` 通过（116 个张量）", "`infer3d.py:103–121`、`networks3d.py:106–109`"],
            ["与原始工程关系", "网络主体与原始工程同源；系统侧为推理封装做了整理并统一了标签约定（0 背景 / 1 左 / 2 右，原始网格写回 17/53）；`strict=True` 加载成功可作为权重与结构一一对应的直接证据", "代码比对与加载日志"],
            ["设备", "`cuda` 可用则用 GPU，否则 CPU；本次测试环境无可用 CUDA，实际全部为 CPU 推理", "`Segmenter3D.__init__`"],
        ],
        widths=[2.25, 9.65, 4.4],
        font_size=8.3,
        first_col_bold=True,
        caption="表 2-5　三维分割模型与权重核查",
    )
    r.p("需要说明的是，`3d_unet` 作为“基础方案”在 `/api/models` 中可选，但其权重对应的训练配置与性能本次未独立复评；论文若仅围绕第四章 RAB-UNet 展开，可只把 3D U-Net 作为系统内置的降级/对照选项简要提及。")

    r.h3("2.3.2 ROI 裁剪、预处理与空间信息保存")
    r.p("三维输入为整脑 T1 加权 NIfTI（或原工程预处理缓存 NPZ）。`infer3d.load_volume` 的预处理与训练口径保持一致：")
    r.numbered([
        "**读取与间距**：用 nibabel 读取数据为 float32，`spacing = header.get_zooms()[:3]`（实测为 0.8×0.8×0.8 mm），同时保存 affine、原始 shape 与 header 副本到 meta，用于后续空间还原。",
        "**固定 ROI 裁剪**：`config.ROI = (slice(39,167), slice(66,194), slice(95,223))`，裁剪后形状为 128×128×128。若某个维度长度小于 ROI 的上界，则改为从 0 开始并在两侧居中补零到至少 ROI 长度；meta 记录 `roi_offset` 与 `pads`。",
        "**强度归一化**：仅统计前景（`img > 0`）体素（若前景少于 100 个则退回全体素），取 1% 与 99% 分位数进行裁剪（`clip`），再对前景做 z-score：`(x − mean) / (std + 1e-6)`，输出 float32。",
        "**NPZ 缓存**：若输入为 `.npz`，原工程缓存已经归一化，系统直接使用并跳过再次归一化（`already_normalized=True`），spacing 读取缓存中的 `spacing`，默认 0.8 mm。",
    ], size=10)

    r.h3("2.3.3 滑窗推理、融合与后处理")
    r.bullets([
        "**滑窗参数**：`config.PATCH_3D = 64`、`config.STRIDE_3D = 32`；在 128³ ROI 上每个轴有 3 个起始位置，共 27 个 64³ 窗口；`inference3d._sliding_once` 会先把体积按需补齐，使 `(边长 − patch)` 能被 stride 整除、最后一个窗口贴边。",
        "**概率融合**：每个窗口经模型得到 logits → `softmax(dim=1)` 得到 3 类概率，乘以三维高斯权重窗（`gaussian_window`，sigma_scale=0.125，最小权重 1e-3）后累加到 `acc`，同时累加权重 `wsum`；最终 `prob = acc / max(wsum, 1e-6)` 并裁回原 ROI 形状。",
        "**TTA**：`sliding_window_prob(..., tta=False)` 默认关闭；代码支持 8 折翻转 TTA（左右翻转时同步交换 1/2 类），但生产流程未启用，因此实测耗时为单次滑窗。",
        "**标签生成**：`prob_to_label` 对 3 类概率取 `argmax(0)` 得 0/1/2 标签。",
        "**后处理**：`postprocess_label(lab, nclass=3, fill_holes=True)` 对每一类（1、2）只保留最大连通域（去除远端假阳性团块），并用 `binary_fill_holes` 填内部空洞；不改变 ROI 尺寸与 spacing。",
        "**保存**：`jobs._process` 将 ROI 标签保存为 `results/<id>/label.npy`（0/1/2），同时用 `save_prediction_nifti` 写回原始网格：先把 ROI 标签放进 padded 网格再把 1→17、2→53，裁回原始 shape，保留 affine 与原 header，数据类型 uint8，保存为 `segmentation.nii.gz`。",
    ])

    r.h3("2.3.4 空间还原与实测输出")
    r.p("实测病例（`sub-718211.nii.gz`，原始网格 208×300×320，体素间距 0.8 mm）经系统 3D 分割后：`segmentation.nii.gz` 形状 (208, 300, 320)、uint8、zooms 0.8 mm；标签统计为背景 19,950,923 体素、左海马（17）8,475 体素、右海马（53）8,602 体素；ROI 内 `label.npy` 的 1/2 体素数与之相同，说明 ROI 裁剪→预测→还原过程没有引入额外形变或越界。该结果同时用于形态量化（见 3.5）与三维网格生成（见 3.3）。")
    r.p("空间还原的正确性来自三处：保留原 `affine` 与 `header`、按记录在 meta 中的 `pads` 逆向裁剪、以及标签值 1/2→17/53 的映射；系统不对原始影像做重采样或重定向，输出 NIfTI 可直接叠加回原检查。")

    r.h2("2.4 模型选择机制与输出类别差异")
    r.p("接口 `GET /api/models` 返回的可用模型随版本实际为：2D 仅 `2d_bilateral`（显示名“双侧海马分割网络（左右专用，默认）”）；3D 为 `3d_rabunet`（“3D RAB-UNet（本文方法，推荐）”）与 `3d_unet`（“3D U-Net（基础方案）”）。前端默认选中 3D RAB-UNet 与 2D 双侧网络。用户只能对 3D 模型进行切换；2D 模型无选择项。这与论文写作时“用户可选模型”的表述必须一致：**系统支持选择不同的三维模型；二维模型固定为双侧 Attention U-Net 方案**。")
    r.table(
        ["维度", "输入", "输出标签 / 文件", "左右处理方式", "结果目录主要文件"],
        [
            ["2D", "单张灰度化切片（PNG/JPG/TIF 等），缩放 256×256", "二值前景掩膜（0/1），不区分左右标签；`mask.png`、`prob.npy`、`overlay.png`", "左右分别由独立网络预测后取并集；2D 指标为整体聚合，智问模块再按质心分左右", "`mask.png`、`prob.npy`、`overlay.png`、`report.html`、`report.pdf`"],
            ["3D", "整脑 T1 NIfTI / NPZ，ROI 裁剪 128³", "ROI 标签 `label.npy`（0/1/2）；原始网格 `segmentation.nii.gz`（0/17/53，保留 affine/header）", "单一网络同时输出 1=左、2=右（3 类分割）", "`label.npy`、`segmentation.nii.gz`、`triplanar.png`、`mesh.json`（v3）、`report.html`、`report.pdf`"],
        ],
        widths=[1.15, 3.45, 5.0, 4.05, 2.65],
        font_size=8.3,
        first_col_bold=True,
        align_center_cols=(0,),
        caption="表 2-6　二维与三维分割的输入输出差异",
    )

    r.h2("2.5 模型集成状态清单")
    r.table(
        ["模型 / 事项", "状态", "依据", "论文写作建议"],
        [
            ["第四章 3D RAB-UNet", "【已验证】已集成并默认启用", "权重 SHA-1 一致；32 层/116 张量 strict 加载；ROI/滑窗/后处理/空间还原均走通；实测输出体素数一致", "可作为“系统集成第四章算法”的核心证据"],
            ["第三章 BEA-UNet", "【未实现】未在生产流程启用", "`jobs._process` 强制 `2d_bilateral`；`/api/models` 不列出；`2d_bea5` 在 ADNI 切片上几乎无输出", "只能写“代码与权重保留、尚未启用/适配”，不能写“已集成并验证”；如需写入，须先完成接入与 ADNI 复测"],
            ["Attention U-Net 2D 基线与右侧专用模型", "【已验证】实际 2D 模型", "左侧权重与原 `best_model.pth` 一致；右侧模型 val/test Dice 0.7277/0.7193；页面与权重命名、报告文字一致", "如实写明这是系统实际部署的二维模型及工程补充，不要张冠李戴为 BEA-UNet"],
            ["3D U-Net 降级模型", "【未验证】可选但未评测", "权重存在，`/api/models` 暴露", "仅作为系统备选/降级选项简要提及，不报告性能"],
        ],
        widths=[3.25, 3.0, 6.2, 3.85],
        font_size=8.4,
        status_cols=(1,),
        first_col_bold=True,
        caption="表 2-7　模型集成状态与写作口径",
    )
    r.page_break()


def section3(r: Report):
    r.h1("三、可视化与形态量化")

    r.h2("3.1 二维结果可视化")
    r.p("2D 结果由 `visualization.overlay_2d` 生成：将原切片转为灰度并复制为三通道作为底图，对掩膜前景按 α=0.55 与红色（RGB 0.94, 0.16, 0.20）混合，输出 `overlay.png`。结果页展示该叠加图与任务信息（文件名、模态、模型名、分割时间）及下载按钮；2D 不提供三视图或三维交互模型。叠加显示的目的是核验分割区域是否落在内侧颞叶/海马走形上，不改变掩膜与指标。")

    r.h2("3.2 三维三视图")
    r.p("三维结果由 `visualization.triplanar_3d` 生成 `triplanar.png`：对轴状（axis 0）、冠状（axis 1）、矢状（axis 2）三个方向，分别统计标签前景在各层切片上的体素和，取前景体素最多的层作为展示层；底图灰度按 1%–99% 分位拉伸，左海马用红色（`#ff4d4f`）、右海马用蓝色（`#40a9ff`）半透明叠加，三个子图并排输出。它提供的是“该病例海马显示最充分的三组切面”的快速总览，适合论文截图与结果核对；层号不在图上标注，交互查看由 3.3 的切片滑块承担。")

    r.h2("3.3 三维重建与交互可视化")
    r.h3("3.3.1 网格生成实现（mesh3d，v3）")
    r.p("`mesh3d.export_brain_mesh(volume, label, out_path)` 从原始 T1 与原始网格分割标签生成四个三角网格并写成 JSON（`v:3`），前端 `viewer3d.html` 使用 three.js 渲染。生成过程为：")
    r.bullets([
        "**标签归一化与降采样**：`_norm_labels` 将 17/53 转为 1/2；为了控制网格规模与生成耗时，头部与大脑在 2× 降采样尺度上提取，海马在局部裁剪区域内提取。",
        "**头部（`head`）**：基于体积强度阈值（约 p99×0.055）生成前景掩膜，经高斯平滑（σ=0.8）、开运算/闭运算、填孔、保留最大连通域，再经 σ=0.9 平滑后按步长 2 做等值面提取（`_extract`），用于体现头颅轮廓与外部参考。",
        "**大脑（`brain`）**：以头部掩膜的距离变换为核心（`distance_transform_edt(head) > 6`），减去下部 20% 区域并保留最大连通域，再以 σ=1.3 平滑提取，作为半透明脑实质参考。",
        "**左右海马**：从标签中分别取左、右海马区域，在局部裁剪框内提取（σ=1.1），保留高精度局部细节。",
        "**量化与写入**：顶点坐标按 `int16`、缩放因子 `q=32767` 量化写入 JSON，同时保存各部件边界盒与变换参数；坐标轴映射为 three.js 的 x=左右、y=上下（S）、z=前后（A），便于 OrbitControls 的自然视角。",
    ])
    r.p("实测 `mesh.json` 约 2.16 MB（v3），四部件规模如下表。需要强调：**头与大脑网格是阈值+morphology+smoothing 的近似表面重建，仅用于三维形态示意和空间定位，不是解剖级脑区分割，也不能用于体积测量**；海马网格来自分割标签本身，与量化共用同一体素数据。")
    r.table(
        ["部件", "含义", "提取依据（摘要）", "顶点数", "三角面数"],
        [
            ["head", "头部外壳", "强度阈值 p99×0.055 + 平滑 + 开闭/填孔 + 最大连通域；2× 降采样", "21,211", "42,286"],
            ["brain", "大脑轮廓", "距头部表面 >6 体素 + 去除下部 20% + 最大连通域 + 平滑", "15,478", "30,952"],
            ["hipp_left", "左侧海马", "标签左海马局部裁剪 + σ=1.1 平滑", "4,612", "9,220"],
            ["hipp_right", "右侧海马", "标签右海马局部裁剪 + σ=1.1 平滑", "4,564", "9,124"],
        ],
        widths=[1.8, 2.2, 7.1, 2.4, 2.4],
        font_size=8.6,
        align_center_cols=(0, 3, 4),
        first_col_bold=True,
        caption="表 3-1　三维网格四部件与实测规模（`mesh.json`，2.16 MB）",
    )

    r.h3("3.3.2 WebGL 交互查看器")
    r.p("`viewer3d.html` 基于 three.js r128 与 OrbitControls：相机初始位于 (0, 0.12, 3.35)，带阻尼（damping 0.09），支持左键旋转、滚轮缩放、右键平移；默认自动旋转，拖动时暂停，松手约 700 ms 后恢复，“暂停自动旋转/复位”按钮可控制；复选框可分别显隐头部、大脑、左海马、右海马。材质为 `MeshPhongMaterial`：头部浅肤色 `0xf0d0b0`（opacity 0.20）、大脑浅灰蓝 `0xb7c3d4`（opacity 0.24），两者 `depthWrite=false` 并按 renderOrder 1/2 渲染，左右海马为不透明红/蓝；场景由 Hemisphere 与三盏方向光照明。结果页通过 `iframe` 嵌入 `/static/viewer3d.html?mesh=/api/cases/{id}/mesh` 展示（图 5-10、5-11）。")
    r.p("切片浏览由结果页的三轴滑块驱动：查看器元数据接口 `/api/cases/{cid}/viewer` 返回体积形状与各轴“海马最集中层”的 focus 索引，前端据此初始化滑块并请求 `/api/cases/{cid}/slice?axis=&index=` 获取 PNG，前端做内存缓存；服务端对体积数组与渲染 PNG 均设有 LRU 缓存（`_vol_cache` 最多 3 个病例、`_png_cache` 最多 360 张，按病例 id、文件 mtime 与大小失效）。本次实测切片耗时：首个切片约 870 ms（首次装载体积并建立缓存），之后未命中缓存约 27–56 ms，命中缓存约 10–39 ms。")

    r.h2("3.4 形态量化指标：公式、单位与实现")
    r.p("所有量化指标集中在 `hipseg/core/morphology.py`，由 `jobs._process` 在分割后调用并写入 `metrics_json`。以下逐项给出定义、公式、单位、代码位置与实际运行情况。")

    r.h3("3.4.1 二维形态指标（analyze_2d）")
    r.table(
        ["指标（字段）", "公式 / 定义", "单位", "实现位置", "实际运行情况"],
        [
            ["前景计数 `voxel_count` / `area_px`", "掩膜前景像素个数 n", "px / 像素", "`analyze_2d:17–42`", "【已验证】实际输出（示例 575）"],
            ["面积 `area_mm2`", "`n × spacing_xy[0] × spacing_xy[1]`（仅当传入 spacing_xy）", "mm²", "`analyze_2d:43`", "【有缺陷】`jobs` 调用 `analyze_2d(mask, prob)` 未传 spacing，流水线中恒为 `null`"],
            ["周长 `perimeter_px`", "3×3 结构元腐蚀，取 `mask & ~eroded` 的像素数（边界像素计数）", "px", "`analyze_2d:30–31`", "【已验证】"],
            ["长轴/短轴 `major_axis_px` / `minor_axis_px`", "对前景像素坐标 (x,y) 求 2×2 协方差，特征值 λ1≥λ2；轴长 = `2·√λ × 2`（近似 95% 区间）", "px", "`analyze_2d:33–38`", "【已验证】为近似主轴尺度，非严格解剖长径"],
            ["圆形度 `circularity`", "`min(1, 4πn / p²)`，p=0 时为 0", "无量纲", "`analyze_2d:39, 46`", "【已验证】"],
            ["质心 `centroid_px`", "前景像素坐标均值 [mean(x), mean(y)]", "px", "`analyze_2d:47`", "【已验证】"],
            ["包围盒 `bbox_px`", "[xmin, ymin, xmax, ymax]", "px", "`analyze_2d:26, 48`", "【已验证】"],
            ["平均概率 `mean_probability`", "掩膜内概率图均值", "0–1", "`analyze_2d:50–51`", "【已验证】"],
            ["Dice / IoU", "`2·|M∩G| / (|M|+|G|)`、`|M∩G| / |M∪G|`", "无量纲", "`analyze_2d:52–56`", "【未验证】仅当传入 gt 时计算，系统无 gt 入口"],
        ],
        widths=[3.45, 6.3, 1.35, 2.35, 2.85],
        font_size=8.2,
        first_col_bold=True,
        caption="表 3-2　二维形态指标定义与实现核查",
    )

    r.h3("3.4.2 三维形态指标（analyze_3d）")
    r.table(
        ["指标（字段）", "公式 / 定义", "单位", "实现位置", "实际运行情况"],
        [
            ["单侧体素数 `voxel_count`", "该侧标签（1 或 2）的前景体素个数 n", "voxel", "`analyze_3d:114–120`", "【已验证】"],
            ["单侧体积 `volume_mm3` / `volume_ml`", "`V = n × sx × sy × sz`；mL = mm³/1000", "mm³ / mL", "`analyze_3d:110, 117, 119–121`", "【已验证】spacing 取 NIfTI header zooms，实测 0.8³"],
            ["表面积 `surface_area_mm2`", "统计每个前景体素暴露于背景的 6 个面，按面对应面积求和：x 面 `sy·sz`、y 面 `sx·sz`、z 面 `sx·sy`", "mm²", "`morphology._surface_area:61–74`", "【已验证】面计数法（阶梯近似，较光滑曲面略偏高）"],
            ["三轴径 `extent_x/y/z_mm`", "(该轴最大索引 − 最小索引 + 1) × 对应 spacing", "mm", "`_extents:77–87`", "【已验证】包围盒尺度，非主轴方向"],
            ["质心 `centroid_voxel` / `centroid_mm`", "`scipy.ndimage.center_of_mass`；mm 坐标为体素坐标×spacing", "voxel / mm", "`analyze_3d:125–128`", "【已验证】"],
            ["总体积 `total_volume_mm3` / `_ml`", "`VL + VR`", "mm³ / mL", "`analyze_3d:144–147`", "【已验证】"],
            ["不对称指数 `asymmetry_index`", "`|VL − VR| / (VL + VR)`（左右对称指数），范围 [0,1)", "无量纲（比例）", "`analyze_3d:148–150`", "【已验证】注意分母为总体积，不是均值"],
            ["左右比 `left_right_ratio`", "`VL / VR`（右为 0 时以 1e-6 兜底）", "倍", "`analyze_3d:150`", "【已验证】"],
            ["Dice / IoU", "逐侧 `2·|M∩G| / (|M|+|G|)`、`|M∩G| / |M∪G|`", "无量纲", "`analyze_3d:131–135`", "【未验证】需 gt，系统未提供入口，结果页显示“—”"],
            ["敏感性 / 精确率 `sensitivity` / `precision`", "`|M∩G|/|G|`、`|M∩G|/|M|`", "无量纲", "`analyze_3d:136–140`", "【未验证】需 gt"],
            ["HD95 / ASSD（mm）", "预测边界与金标准边界双向距离：HD95 取双向距离并集 95% 分位；ASSD 取两个方向平均距离的均值；距离变换采样 spacing", "mm", "`morphology._distance_metrics:90–105`", "【未验证】代码已实现，但无 gt 时返回 None 并显示“—”"],
        ],
        widths=[3.6, 6.35, 1.55, 2.25, 2.55],
        font_size=8.0,
        first_col_bold=True,
        caption="表 3-3　三维形态指标定义与实现核查",
    )
    r.callout("关于单位与“真实体积”的核查结论", [
        "三维体积不是用仿射矩阵行列式估算的，也不是把 ROI 重采样到各向同性后再数出来的；它直接统计原始网格上 ROI 标签的体素数，再乘以 NIfTI header 中记录的体素间距（`get_zooms()[:3]`，实测 0.8×0.8×0.8 mm）。只要原始影像的 header spacing 正确，得到的就是物理体积；affine 仅用于保存/导出时保持空间定位。",
        "如果 header spacing 与实际扫描不符，体积会等比例偏差；若原始影像存在裁剪、插值或重采样，间距也可能被改变。系统没有提供手动输入 spacing 的界面，也没有体模校准流程。",
        "表面积采用“暴露面计数 × 面元面积”的离散近似，不含曲面重建与网格光顺，通常比 marching-cubes 类平滑表面积偏大；论文中应写明该计算口径与单位，避免与文献中的 FreeSurfer 表面积直接比较。",
        "2D `area_mm2` 在系统流程中为 `null`，原因是二维切片（JPG/PNG）没有可靠 spacing，`jobs` 也没有向 `analyze_2d` 传间距；论文只能引用像素级 2D 指标，或说明毫米面积需额外的 DICOM/NIfTI 元数据支持（当前未实现）。"])

    r.h2("3.5 实测形态量化结果")
    r.h3("3.5.1 三维病例实测")
    r.p("以下为安装版 v1.2.0 对 3D 示例病例（`sub-718211.nii.gz`，spacing 0.8×0.8×0.8 mm）的实际量化输出（取自 `metrics_json` 与接口返回）：")
    r.table(
        ["指标", "左侧海马（label=1/17）", "右侧海马（label=2/53）", "总体 / 备注"],
        [
            ["体素数（voxel）", "8,475", "8,602", "—"],
            ["体积（mm³）", "4,339.20", "4,404.22", "8,743.42"],
            ["体积（mL）", "4.3392", "4.4042", "8.7434"],
            ["表面积（mm²）", "3,099.52", "3,048.96", "面计数法，未合并"],
            ["三轴径（mm）", "25.6 × 42.4 × 25.6", "24.8 × 40.8 × 24.8", "包围盒尺度"],
            ["质心（体素）", "[37.95, 61.35, 76.52]", "—（见 `metrics_json`）", "ROI 128³ 坐标系"],
            ["不对称指数", "—", "—", "0.0074（0.74%）→ 基本对称（<5%）"],
            ["左右比（L/R）", "—", "—", "0.9852（左侧略小 1.5%）"],
            ["Dice / HD95 / ASSD", "—", "—", "无金标准，未计算，界面显示“—”"],
            ["参考值 z 分（仅智问模块）", "内置参考 4.10±0.45 mL，z = +0.53（偏差 +5.8%）", "内置参考 4.22±0.45 mL，z = +0.41（偏差 +4.4%）", "均为“未见明显萎缩”；未做年龄/性别/头围校正"],
        ],
        widths=[3.5, 4.6, 4.4, 3.8],
        font_size=8.3,
        caption="表 3-4　三维病例实测形态指标（安装版 v1.2.0，`packaging/audit_probe.log`）",
    )
    r.p("对应“形态量化分析”页面会以表格展示上述指标，并用柱状图对比左右体积；该病例的页面截图见图 5-12。")

    r.h3("3.5.2 二维切片实测")
    r.table(
        ["指标", "实测值", "说明"],
        [
            ["`voxel_count` / `area_px`", "575 px", "掩膜前景像素总数，分为两个连通域（336 / 239）"],
            ["`area_mm2`", "null", "未传入 spacing，未计算毫米面积"],
            ["`perimeter_px`", "163 px", "3×3 腐蚀边界计数"],
            ["`major_axis_px` / `minor_axis_px`", "111.807 / 23.36 px", "PCA 协方差近似主轴尺度"],
            ["`circularity`", "0.272", "4πn/p²，细长形态对应低圆形度"],
            ["`centroid_px`", "[94.0, 114.15]", "原图像素坐标"],
            ["`bbox_px`", "[63, 98, 135, 125]", "xmin, ymin, xmax, ymax"],
            ["`mean_probability`", "0.9145", "掩膜内平均前景概率"],
            ["Dice / IoU", "未输出", "无金标准输入"],
        ],
        widths=[4.5, 4.2, 7.6],
        font_size=8.4,
        first_col_bold=True,
        caption="表 3-5　二维切片实测形态指标（安装版 v1.2.0，`packaging/audit_probe2.log`）",
    )

    r.h2("3.6 导出、报告与历史查询")
    r.h3("3.6.1 导出与报告")
    r.p("病例完成后系统自动生成 HTML 与 PDF 报告；结果页提供“下载分割 NIfTI”“下载掩膜文件”“查看 PDF 报告”“HTML 报告”等入口。报告模块 `hipseg/core/report.py` 使用固定模板（不调用大模型），根据 `metrics` 与 `figures` 生成：第 1 页为标题、病例元信息（病例名、模态、模型、生成时间、系统版本）、分割方法说明、量化指标表格与说明；后续每页嵌入一幅图（2D 为叠加图，3D 为三视图）。PDF 由 matplotlib `PdfPages` 生成，中文字体使用 Microsoft YaHei/SimHei 回退；本次实测 3D 报告为 2 页、0.21 MB，中文与表格、图像均正常。PDF 第 1、2 页渲染见 图 5-14、图 5-15。")
    r.callout("报告环节的已知缺陷（D1）", [
        "`report.html` 由 `build_html_report` 生成，但模板把图片路径写成了相对 `figures/<文件名>`（`report.py:45–49`），而实际图片与 `report.html` 同处 `results/<id>/` 目录，并不存在 `figures/` 子目录。因此直接用浏览器打开 HTML 报告时图片无法显示，仅有表格与文字；PDF 报告不受影响，因为图片是按绝对路径直接嵌入 PDF 的。",
        "论文中不应把 HTML 报告截图/链接作为“已验证”的成果展示，若需要展示请使用 PDF 报告；该缺陷的修复只需把模板路径改为同目录文件名（本次核查按用户要求未修改代码）。"])
    r.table(
        ["产物", "路径 / 入口", "实测情况", "状态"],
        [
            ["PDF 报告", "`results/<id>/report.pdf`；结果页“查看 PDF 报告”", "3D 病例 2 页 0.21 MB，量化表、说明与三视图正常；数值与 `metrics_json` 一致", "【已验证】"],
            ["HTML 报告", "`results/<id>/report.html`", "文件可生成，但图片引用 `figures/` 不存在，图片不显示", "【有缺陷】"],
            ["分割 NIfTI", "`results/<id>/segmentation.nii.gz`；结果页下载", "原始网格 (208,300,320) uint8，标签 0/17/53，含 affine/header", "【已验证】"],
            ["2D 掩膜 / 概率", "`mask.png`、`prob.npy`、`overlay.png`", "文件生成正常；结果页展示叠加图", "【已验证】"],
            ["三维网格 / 三视图", "`mesh.json`、`triplanar.png`", "网格 2.16 MB；三视图与查看器正常渲染", "【已验证】"],
        ],
        widths=[2.8, 4.9, 6.2, 2.4],
        font_size=8.4,
        first_col_bold=True,
        status_cols=(3,),
        caption="表 3-6　导出与报告产物核查",
    )

    r.h3("3.6.2 历史查询与数据持久化")
    r.p("系统没有独立的“分析历史/随访记录”表。每次上传都会在 SQLite 的 `cases` 表中留下一条病例记录，保存名称、模态、文件路径、分割状态与进度、所用模型 key 与名称、结果文件路径、`metrics_json`、报告路径、错误信息、备注与受试者字段、创建/更新时间；因此“历史查询”目前等价于：在数据管理页或通过 `GET /api/cases`、`GET /api/cases/{id}`、`GET /api/stats` 查看既有病例及其量化 JSON，并可按状态筛选。系统**不支持**同一受试者多次检查的时间序列登记、趋势图、随访对比或专用统计报表；需要纵向比较时应手工导出各次结果另行分析。报告与量化结果也不在病例之间复用。")
    r.page_break()
