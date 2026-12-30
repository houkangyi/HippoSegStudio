# HippoSeg Studio · 海马体分割与形态量化分析系统

抑郁症脑影像研究辅助工具。集成 BEA-UNet 二维海马分割模型（MDD2 最终版 / v5 MDD，按数据域自动匹配）、ADNI 双侧 Attention U-Net、三维 3D RAB-UNet 与抑郁脑影像智能问答领域模型，提供影像导入、自动分割、二维/三维可视化、形态量化分析、抑郁智问与辅助报告生成。

> 所有分析结果仅供科研辅助参考，不作为临床诊断依据。

## 启动方式

- **源码运行**：`python run.py`，启动后访问 `http://127.0.0.1:8765/`
- **打包程序**：使用 `packaging/hipseg.spec` 与 `packaging/installer.py` 构建，详见 `packaging/` 与 `使用说明.md`

默认登录账号 `admin` / `123456`（可在运行目录 `user_data/settings.json` 中修改，端口默认 8765）。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `hipseg/main.py`、`run.py` | 程序入口 |
| `hipseg/config.py` | 路径、端口与模型配置 |
| `hipseg/core/` | 推理调度、形态量化、三维网格、数据库、报告与问答 |
| `hipseg/models/` | 2D / 3D 网络结构定义 |
| `hipseg/web/` | FastAPI / uvicorn Web 服务与页面 |
| `hipseg/weights/` | 模型权重（因体积较大未纳入本仓库，需单独放置） |
| `hipseg/data/` | 运行时数据库、设置与上传数据（未纳入本仓库） |
| `packaging/` | PyInstaller spec、安装器与打包脚本 |
| `tests/` | 验证与评估脚本（运行环境数据未纳入） |
| `docs/figures/` | 论文插图与架构图 |

## 使用说明与文档

- [使用说明.md](使用说明.md) — 安装、登录、上传、分割、三维查看与抑郁智问的完整操作说明
- [HippoSegStudio_v1.3_升级说明与测试报告.md](HippoSegStudio_v1.3_升级说明与测试报告.md) — v1.3 升级说明与测试记录
- [海马体分割与形态量化分析系统第五章技术核查报告.docx](海马体分割与形态量化分析系统第五章技术核查报告.docx) — 第五章技术核查报告
- `docs/figures/` — 系统架构与可视化配图

## 注意事项

模型权重、上传的脑影像及 `user_data/` 中的病例数据均通过 `.gitignore` 排除，不会随代码仓库上传。如需完整运行，请按 `使用说明.md` 将对应权重放入 `hipseg/weights/`。
