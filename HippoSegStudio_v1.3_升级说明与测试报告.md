# HippoSeg Studio v1.3 三维脑影像建模与可视化升级说明及测试报告

> 适用对象：硕士学位论文第五章“海马体分割与形态量化分析系统设计与实现”撰写  
> 升级范围：仅升级三维脑影像建模、三维交互可视化、MRI 三视图与量化联动；保留原有系统架构、2D/3D 分割模型、形态量化、大语言模型辅助分析（抑郁智问）与报告生成功能。

---

## 一、升级内容概览

| 需求 | 实现结果 |
| --- | --- |
| 1. 真实大脑三维建模 | 基于**当前受试者原始 T1 影像**重建：deepbet 全脑提取 → 脑包络内自适应组织阈值（近似软脑膜/脑实质掩膜）→ Marching Cubes → 网格抽稀 → Taubin 平滑；保留 T1 可分辨的脑沟、脑回；左右海马单独网格；四部分共用同一物理坐标空间（RAS，0.8 mm）。未使用任何通用/模板大脑模型；界面与元数据中明确标注为“近似脑组织表面（非 FreeSurfer 皮层重建）”。 |
| 2. 三维交互可视化 | 四窗口查看器（轴状位/冠状位/矢状位/三维模型）：完整大脑、半透明大脑（默认 42%）、双侧海马独立显示三种模式；大脑透明度滑块（0–100%）；左/右海马、大脑、头皮外壳（默认隐藏）、掩膜叠加、十字定位线独立开关；前/后/左/右/俯视标准视角与复位；左键旋转、滚轮缩放、右键平移、自动旋转、全屏；低高光角反射的哑光医学风格材质。 |
| 3. MRI 三视图 | 依据 NIfTI affine 统一到 RAS 规范空间；放射学视角显示；每个平面标注 R/L、A/P、S/I；十字定位线跨平面联动、点击/滚轮切换层面；MRI 与分割掩膜叠加并可调透明度；三视图与三维模型颜色统一（左海马红 `#E53B3C`、右海马蓝 `#2F8FF2`）；静态三视图重生成并修复中文字体与方向标识。 |
| 4. 与形态量化的联系 | 查看器右侧展示实际计算的左/右海马体积（mL、mm³）、体素数、表面积、轴长、双侧总体积、左右体积比、不对称指数、体素间距；点击指标卡或三维视口中的海马体可高亮对应结构并使另一侧变淡，三视图自动定位到该侧海马峰值层。全部指标由**原始分割掩膜与真实体素间距**计算，与显示网格完全解耦。 |
| 5. 性能与验证 | 网格按病例磁盘缓存（sha1 签名含算法版本与影像/标签 mtime），首次生成约 10–20 s，命中约 70–135 ms；网格约 3.34 MB（大脑 99,998 面、左海马 9,504 面、右海马 9,404 面、头皮 20,000 面）；已完成源码级、打包冻结版与静默安装版的自动化功能与回归验证，并重新打包 v1.3 安装程序与便携版。 |

---

## 二、修改与新增文件清单

### 修改的代码文件

| 文件 | 主要改动 |
| --- | --- |
| `hipseg/config.py` | `APP_VERSION = "1.3.0"`；新增 `HIPSEG_DATA_ROOT` 环境变量覆盖数据目录（用于测试隔离）；`WEIGHTS` 增加 `deepbet_model.pt` / `deepbet_bbox.pt`。 |
| `hipseg/core/mesh3d.py` | 整体重写为 v4 网格管线：`MESH_VERSION=4`、`MESH_ALGO="t1-deepbet-iso-v4"`；`_deepbet_mask`（deepbet T1 全脑提取，失败自动降级 `_approx_envelope` 并标记 `approx_surface=True`）；`extract_brain_envelope`；`tissue_mask_from_t1`（包络内 38% 分位自适应阈值 + 形态学清理）；`_surface_from_mask`（高斯平滑 → Marching Cubes level=0.5 → 物理间距缩放 → fast_simplification 抽稀 → Taubin 平滑 λ=0.5/μ=-0.53）；`_to_three_mm`（体中心为原点，X=左+、Y=上+、Z=前+ 右手系）；`_pack`（全局归一化 int16 量化 + 面绕序反转使法线朝外）；`_hipp_mesh`（左右海马独立网格）；`export_brain_mesh` 输出 `v/algo/sig/parts/meta/space`，默认 `target_brain_faces=100000, target_hipp_faces=10000, include_head=True`，并写出 `brain_mask.nii.gz`。 |
| `hipseg/core/sliceview.py`（新增） | 方位感知三视图核心：`load_ras_volume` / `load_ras_label`（`nib.as_closest_canonical` 统一 RAS；网格不一致时 `resample_from_to` 最近邻）；`PLANE_LABELS`（R/L/A/P/S/I 标签映射）；`plane_slice`（放射学视角转置）；`window_range`（全卷 p2–p99.5 窗）；`gray_image` / `mask_rgba` / `overlay_image`（透明底 RGBA 掩膜，左红右蓝）；`label_focus`（各平面双侧海马计数最大层）；`side_focus`（左右海马各自峰值层）。 |
| `hipseg/core/visualization.py` | `norm_labels` 复用 `sliceview`；`triplanar_3d` 改为基于 RAS 规范空间的 matplotlib 三视图：Chinese 字体 `Microsoft YaHei` 修复方块、R/L/A/P/S/I 方向角标、标题含层面序号、副标题注明放射学视角；`slice_overlay_png` 兼容旧 `axis` 参数并改用 RAS 实现。 |
| `hipseg/core/jobs.py` | 3D 分割后不再预先计算网格（改为首次查看按需生成并缓存）；静态三视图改为从全脑 RAS 体积+标签重生成（ROI 预测按 `roi_offset` 放回全脑网格）；`analyze_3d` 指标计算保持不变。 |
| `hipseg/web/app.py` | 新增 `GET /api/cases/{cid}/slice`（plane/index/mode，兼容旧 `axis` 参数；PNG；LRU 缓存 420 项、RAS 体积缓存 3 例）；新增 `GET /api/cases/{cid}/viewer`（shape、focus、side_focus、planes 尺寸/方向标签、原始掩膜量化指标汇总、网格版本）；新增 `GET /api/cases/{cid}/mesh`（sha1 签名缓存校验，命中 `FileResponse` 直接返回，响应头 `X-Mesh-Cache: hit|miss`、`X-Mesh-Version`、`X-Mesh-Time-Ms`，未命中调用 `export_brain_mesh` 并回写 `mesh_json`）；其余路由保持不变。 |
| `hipseg/web/static/viewer3d.html` | 整体重写为 v1.3 深色医学风格四窗口查看器（2×2：轴状/冠状/矢状 canvas + three.js r128 WebGL 三维视口 + 右侧指标/控制/说明栏 + 状态栏）；包含三视图加载与十字定位线、点击/滚轮切层、三维加载与解码、材质与半透明深度写入优化、模式/视角/复位/自动旋转、Raycaster 点击海马拾取、指标卡高亮联动、窗口自适应、调试接口 `window.__hipsegViewer`。 |
| `hipseg/web/static/app.js` | `loadResult()` 重写：任务信息卡置顶，3D 病例内嵌 `viewer3d.html` iframe 查看器与图例说明，新增 `openViewer(id)` 全屏查看；2D 病例分支保持原叠加图 + 任务信息布局；删除旧版 `initViewer` 三维椭球代码。 |
| `hipseg/web/static/index.html` | 页脚、系统信息与上传说明更新为 v1.3：三维重建算法、四窗口联动与量化指标说明。 |

### 新增/更新的权重与文档

- `hipseg/weights/deepbet_model.pt`（约 8.7 MB）、`hipseg/weights/deepbet_bbox.pt`（约 8.7 MB）：deepbet 全脑提取模型权重（随包分发，运行时显式传入路径）。
- `使用说明.md`：第五、九节更新为 v1.3 三维建模/查看器/缓存机制与 deepbet 说明。
- `packaging/hipseg.spec`：`hiddenimports` 增加 `hipseg.core.sliceview`、`deepbet`、`deepbet.bet`、`deepbet.utils`、`fill_voids`、`cc3d`、`fast_simplification`、`scipy.sparse`、`skimage.transform`、`pandas`、`tqdm`。
- `packaging/installer.py`：`APP_VERSION = "1.3.0"`；`make_payload.py` / `make_portable.py` 指向 `dist/release7`。
- 测试脚本：`tests/v13_verify_viewer.py`（29 项交互验证）、`tests/v13_api_regression.py`（38 项 API/缓存/回归验证）、`tests/v13_frozen_smoke.py`（冻结/安装版 12 项冒烟）、`tests/v13_shot_viewer.py` / `tests/v13_shot_app.py`（截图脚本）。

### 未修改

`infer2d.py`、`infer3d.py`、`inference3d.py`、`networks3d.py`、`blocks.py`、`morphology.py`、`brain_llm.py`、`report.py`、`database.py`、`main.py`、`style.css`、现有全部模型权重（2D/3D 分割网络与抑郁智问逻辑均未改动）。

---

## 三、主要技术原理

### 3.1 真实 T1 脑组织表面重建（不使用通用脑模型）

1. **全脑提取**：使用 deepbet（预训练 3D U-Net，CPU 约 5 s）对偏置校正友好的 T1 体积做脑组织与背景的二分类，取最大连通域并填孔，得到**当前受试者**的全脑包络掩膜（含大脑、小脑、脑干）。
2. **近似软脑膜/脑实质表面**：仅用包络无法体现脑沟脑回。将 T1 高斯平滑（σ=1.4）后在包络内取相对强度分位阈值（本测试为第 38 百分位，阈值约 1924），高于阈值的脑实质体素构成组织掩膜（约 191 万体素）；脑沟内脑脊液低于阈值，从而在脑表面形成沟回凹陷。相比纯 T1 阈值分割，该策略排除了颅骨、眼眶、颈部、头皮等非脑组织；相比等值面，阈值分位法对个体强度差异更稳健。
3. **等值面提取与简化**：对体素掩膜做轻度高斯平滑（σ=0.75）后调用 `skimage.measure.marching_cubes(level=0.5)`，将顶点索引乘以真实体素间距（0.8 mm）得到毫米坐标；再用 `fast_simplification` 抽稀到约 10 万面（大脑），配合 Taubin 平滑（λ=0.5，μ=-0.53）在保持体积的同时抑制阶梯感。抽稀后将三角形绕序反转，使法线朝外（有向体积为正）。
4. **左右海马网格**：由原始分割标签分别提取左侧（标签 17/1）与右侧（标签 53/2）体素，经掩膜平滑、Marching Cubes 与抽稀生成独立网格（各约 1 万面），与大脑表面处于同一坐标空间。
5. **头皮外壳**：可选参考层，由 T1 皮肤界面近似阈值生成（2× 降采样，2 万面），默认隐藏。
6. **限制声明**：该表面是“近似脑组织表面重建”，并非 FreeSurfer 等皮层重建/软脑膜表面重建算法结果。元数据 `meta.surface_note`、界面“模型说明”与 `approx_surface` 标记均如实说明，仅用于形态展示，不参与量化。

### 3.2 统一物理坐标空间

- `sliceview` 通过 `nibabel.as_closest_canonical` 将 T1 与标签统一到 RAS 规范空间（数组轴 0/1/2 分别指向 +R、+A、+S）。
- 网格映射为体中心原点的物理毫米坐标并转为 three.js 右手系：`X = -(R - c_R)`（+X=患者左侧）、`Y = S - c_S`（+Y=头侧）、`Z = A - c_A`（+Z=前侧）。
- 大脑、左海马、右海马、头皮使用同一映射与同一全局归一化比例（`scale=1/max|v|`，int16 量化 `q=32767`），保证相对位置与比例严格一致。
- 校验结果：左右海马顶点包围盒完全落在大脑包围盒内；左海马质心 X 为正（`+0.313`）、右海马质心 X 为负（`-0.336`），左右符号正确。

### 3.3 方位感知三视图（RAS + 放射学视角）

- 轴状位（固定 S）：画面 上=A、下=P、左=R、右=L；冠状位（固定 A）：上=S、下=I、左=R、右=L；矢状位（固定 R）：上=S、下=I、左=A、右=P。
- 显示采用放射学惯例，患者右侧位于画面左侧，与常见医学影像阅片习惯一致；掩膜左海马为红色、右海马为蓝色，与三维模型颜色一致。
- 十字定位线位置由三个平面的当前层号共同决定；点击任一切片或拖动滑块/滚轮都会更新共享状态 `idx={sagittal,coronal,axial}` 并重绘三个平面，同时更新状态栏“体素 R/A/S”。

### 3.4 三维交互与量化联动

- Three.js r128 + OrbitControls；半球光 + 主光/补光/轮廓光/底光四向低强度方向光；`MeshPhongMaterial` 低 `specular`、`shininess 7`，避免塑料感与镜面高光。
- 半透明大脑采用 `transparent=true` 且保持 `depthWrite=true`，只混合最外层表面，解决半透明多层面片叠加导致的“毛刺/碎片”观感；当大脑不透明度 < 75% 时，海马材质 `depthTest=false`，使被包埋的海马始终可见；大脑不透明时恢复真实遮挡关系。
- 点击三维海马拾取：通过 `Raycaster` 在屏幕射线与左右海马网格间求交（位移 < 5 px 且时长 < 600 ms 判为点击），点击后高亮对应侧（`emissive` 提亮，另一侧不透明度降至 0.30），并与指标卡、三视图定位（`side_focus`：左 `[73,138,170]`、右 `[132,141,169]`）双向联动。
- 视角切换保持以 `viewCenter + dir * camDist` 重定位；海马独立模式将视点对准双侧海马包围盒中心并拉近；俯视模式显式设置 `camera.up=(0,0,1)`，使前侧朝上且避免默认上方向与视线退化。
- **量化与可视化解耦**：指标由 `morphology.analyze_3d` 基于原始分割掩膜与 NIfTI 体素间距计算（体积=体素数×体素体积；表面积由暴露体素面计数；轴长由包围盒跨度），查看器仅通过 `/viewer` 接口读取这些数值用于展示，网格只承担显示职责。

### 3.5 按需生成与缓存

- `/mesh` 请求携带 `sig = sha1(f"{MESH_VERSION}|{MESH_ALGO}|mtime_size(T1)|mtime_size(label)")[:16]`。
- 若 `results/<cid>/mesh.json` 存在且 JSON 头部包含相同版本与签名，则直接 `FileResponse` 返回（不重新执行 deepbet/Marching Cubes），响应头 `X-Mesh-Cache: hit` 与耗时；否则生成并覆盖写入（`miss`），同时更新数据库 `mesh_json` 字段。
- 切片接口维护 `_vol_cache`（最多 3 例的 RAS 体积与标签）、全局窗缓存与 `_png_cache`（LRU 420 张 PNG），同一层重复访问直接返回缓存字节。
- 网格采用全局归一化 + int16 量化顶点、int32 索引，文件约 3.34 MB/例，便于浏览器快速加载。

---

## 四、测试结果

测试环境：Windows 11，Intel Core Ultra 9 285H，32 GB 内存，纯 CPU；Python 3.10 虚拟环境；测试 T1 数据 `sub-718211.nii.gz`（208×300×320，0.8 mm 各向同性，RAS），分割标签值 {0,17,53}。

### 4.1 三维网格与性能

| 指标 | 结果 |
| --- | --- |
| 脑提取方法 | deepbet T1 全脑提取（`meta.brain_method`） |
| 组织阈值（38% 分位） | 1924.42（`meta.tissue_threshold`） |
| 大脑表面 | 99,998 面 / 49,954 顶点 |
| 左海马 / 右海马 | 9,504 面 / 4,754 顶点；9,404 面 / 4,704 顶点 |
| 头皮外壳（默认隐藏） | 20,000 面 / 10,044 顶点 |
| 网格 JSON 体积 | 3.34 MB（3,505,856 字节） |
| 首次生成耗时 | 源码版约 15.0–17.1 s；冻结/安装版在机器高负载下约 9.8–20.2 s |
| 缓存命中耗时 | 源码版约 71–82 ms（HTTP 响应含 3.34 MB 传输）；冻结版约 77–135 ms |
| 切片接口耗时 | 首次 overlay 约 31 ms（66 KB），灰度约 38 KB，RGBA 掩膜约 0.6 KB；命中缓存约 12 ms |
| 查看器页面就绪（缓存命中） | 约 1.1–1.8 s（网格请求约 0.1 s、viewer 信息约 0.75 s） |
| 交互帧率（无头 Chrome，SwiftShader 软件渲染，1500×940 视口） | 约 5–18 fps（56–194 ms/帧），随机器上同时运行的其它训练任务波动；场景约 12.6 万三角形，硬件 GPU 环境显著更高 |
| 空间一致性校验 | 左右海马包围盒均位于大脑包围盒内；左海马质心 X=+0.313，右海马质心 X=-0.336 |

### 4.2 自动化功能验证（无头 Chrome + CDP 交互测试，29/29 通过）

| 验证项 | 结果 |
| --- | --- |
| 页面无 JS 错误、查看器就绪 | 通过 |
| 默认半透明模式（42%）且默认隐藏头皮外壳 | 通过 |
| 三视图默认定位海马峰值层 `[132,141,169]` | 通过 |
| 指标面板数值（4.339 mL / 4.404 mL / 8.7434 mL / 0.9852 / 0.0074） | 通过 |
| 面数预算（脑 ≤100k、海马 ≤10k） | 通过 |
| 完整大脑模式（opaque，depthWrite） | 通过 |
| 双侧海马独立模式（隐藏大脑、相机方向保持、距离由约 3.0 拉近至 1.21） | 通过 |
| 切回半透明模式恢复 0.42 | 通过 |
| 大脑透明度滑块 → 材质 opacity 更新、模式标记为 custom | 通过 |
| 掩膜透明度滑块 | 通过 |
| 左/右海马复选框独立隐藏与恢复 | 通过 |
| 头皮外壳显示/隐藏开关 | 通过 |
| 掩膜叠加、十字定位线开关 | 通过 |
| 前/后/左/右/俯视五个标准视角方向向量 | 通过（[0,0,1]/[0,0,-1]/[1,0,0]/[-1,0,0]/[0,1,0]） |
| 复位到默认斜位 | 通过（方向 0.44,0.29,0.85） |
| 自动旋转启停与相机实际转动 | 通过 |
| 点击轴状位图像联动更新矢状/冠状层面与状态栏体素坐标 | 通过 |
| 滚轮切换切片层面 | 通过 |
| 左海马指标卡高亮：另一侧变淡、三视图跳到左侧峰值层 `[73,138,170]`、标签“已高亮：左海马” | 通过 |
| 右海马高亮与取消高亮 | 通过 |
| 三维视口点击海马体触发高亮（投影左海马中心到屏幕坐标 (972,725)，raycast 命中 `left`） | 通过 |

### 4.3 API 与缓存回归（38/38 通过）

- `/api/health` 返回版本 `1.3.0`。
- `/viewer` 返回 RAS 形状 `[208,300,320]`、三平面尺寸与方向标签（轴向 A/P/R/L、冠状 S/I/R/L、矢状 S/I/A/P）、`side_focus`、原始掩膜量化指标与网格版本字段。
- `/slice`：`overlay` 为 RGB PNG（轴 208×300、冠 208×320、矢 300×320）；`gray` 为单通道 L 模式；`mask` 为透明底 RGBA；轴状位首张焦点层统计：红（左海马）像素平均 x=130.3 位于画面右侧，蓝（右海马）平均 x=74.7 位于画面左侧，符合放射学视角；旧参数 `axis=2/1/0` 与 `plane=axial/coronal/sagittal` 返回字节完全一致；越界 index 自动夹取；非法 plane/mode、2D 病例返回 400；不存在病例返回 404。
- `/mesh`：缓存命中响应头 `X-Mesh-Cache: hit`；删除第 6 号病例缓存后重新请求得到 `miss`，耗时 15.3 s（`gen_seconds=15.0 s`），生成后 `brain_mask.nii.gz`（266,766 字节）落盘，二次请求命中缓存且两次字节完全一致；`approx_surface=false`，`surface_note` 明确说明“近似脑组织表面（非 FreeSurfer 皮层重建），形态量化仍由原始分割掩膜与体素间距计算”。
- 新上传 3D 病例（`sub_V13_verify.nii.gz`）分割状态 `segmented`，指标 total=8.7434 mL、asym=0.0074，与原始病例一致；`triplanar.png`、`segmentation.nii.gz`、`report.html`、`report.pdf` 齐全。
- 2D 回归：对未分割 2D 病例（`audit_demo_2d.jpg`）重新调用 `/api/segment`（`2d_bilateral`），2.1 s 完成，状态 `segmented`，生成掩膜、叠加图与 2D 形态指标（面积、周长、长轴、短轴、圆形度等）；2D 结果页仍显示“二维分割叠加图 + 任务信息 + PDF/HTML 报告按钮”。

### 4.4 打包版验证（v1.3 安装器与便携版重新构建）

| 产物 | 结果 |
| --- | --- |
| `dist/release7/HippoSegStudio`（onedir） | PyInstaller 6.22.3 构建成功（约 10 分钟，664 MB，静态资源与源码逐文件比对一致，包含 deepbet 权重） |
| `packaging/payload.zip` | 291.2 MB（5,305 个文件） |
| `dist/HippoSegStudio_Portable.zip` | 291.2 MB（免安装便携版） |
| `dist/HippoSegStudio_Setup.exe` | 297.3 MB（v1.3 安装器，静默安装至 `tests/install_v13` 成功，安装后冒烟 12/12 通过；测试安装目录已在验证后清理） |
| 冻结版冒烟（12/12 通过） | 版本 1.3.0；静态资源含新版查看器与 `camera.up` 俯视修正；`/viewer`、`/slice` 正常；**冻结环境下 deepbet 成功加载并完成网格生成**（缓存 miss 10.2–20.3 s，`brain_method=deepbet T1 全脑提取`）；命中缓存 77–135 ms；2D 结果与静态三视图下载正常 |
| 安装版冒烟（12/12 通过） | 静默安装后启动，`/api/health` 版本 1.3.0；缓存未命中生成耗时 20.6 s（`gen=20.2 s`）；其余接口与资源全部通过 |

---

## 五、实际运行截图清单（`tests/v13_shots/`）

所有截图均来自真实运行中的 HippoSeg Studio v1.3（源码版本，Chromium 无头模式实际访问本地服务截取），未使用任何生成式图像或合成示意图。

| 文件 | 内容 |
| --- | --- |
| `01_结果页_内嵌四窗口查看器.png` | 结果可视化页全页：任务信息卡 + 内嵌四窗口查看器（轴/冠/矢三视图 + 半透明大脑三维模型）+ 右侧量化指标与控制面板 |
| `02_半透明大脑与双侧海马_默认42%.png` | 查看器默认视图（大脑 42% 半透明，红=左海马、蓝=右海马，三视图定位海马层面并带方向标识） |
| `03_完整大脑_脑沟脑回表面.png` | “完整大脑”模式：不透明 T1 重建近似脑组织表面，脑沟、脑回清晰可辨 |
| `04_双侧海马独立显示.png` | “双侧海马”模式：隐藏大脑、相机拉近，左右海马独立网格 |
| `05_左海马高亮_三视图联动.png` | 点击左海马指标卡：左海马高亮、右海马变淡，三视图自动跳到左侧海马峰值层（轴 170 / 冠 138 / 矢 73） |
| `06_结果页_左海马高亮联动.png` | 结果页内嵌查看器中触发左海马高亮后的截图 |
| `07_俯视视角.png` | 点击“俯视”后的顶视图（前侧朝上） |
| `08_十字定位线联动_切面点击.png` | 点击轴状位图像后十字定位线与层面联动 |
| `09_大脑透明度70%_自定义.png` | 拖动大脑透明度滑块至 70% 的自定义模式 |
| `10_2D结果页回归.png` | 2D 病例结果页（回归验证原有 2D 展示正常） |
| `11_静态三视图_方向标识.png` | 3D 分割后生成的静态三视图（中文字体与 R/L、A/P、S/I 方向角标修复） |

---

## 六、已知限制与如实声明

1. **脑表面为近似重建**：当前脑组织表面是“deepbet 全脑包络 + 包络内自适应组织阈值 + Marching Cubes”的近似软脑膜/脑实质表面，受 T1 分辨率与阈值假设限制，不等同于 FreeSurfer 等基于皮层厚度模型的重建结果；局部（尤其脑沟深部、颅底区域）存在少量悬浮线状/碎片小网格，在正常观察距离下不可见，但未做严格的拓扑连通性清理。
2. **未使用通用模板**：大脑轮廓、脑沟回起伏均来源于当前受试者 T1；但当 deepbet 权重缺失或推理失败时会降级为几何近似包络，并在元数据 `approx_surface=true` 与界面文字中显式标记。
3. **头皮外壳为近似层**：仅作为可选参考，默认隐藏，不代表精确头皮分割。
4. **依赖第三方预训练模型**：deepbet 权重（约 17.4 MB）随安装包分发，仅用于 T1 脑提取；离线 CPU 可运行。
5. **交互性能与测试环境**：所有测试在无独立 GPU 的 CPU 环境下完成；查看器渲染帧率的数据来自无头 Chromium 的软件光栅化（SwiftShader），且测试期间机器同时运行其它模型训练/评测任务，帧率仅作保守下界参考，未在有硬件 GPU 的桌面浏览器中实测帧率。
6. **三维拾取范围**：射线拾取仅针对左右海马网格，不包含大脑表面点选与任意结构测量。
7. **量化可靠性**：形态量化始终由原始分割掩膜与真实体素间距计算，不受显示网格平滑、抽稀影响；相关指标与 v1.2 保持一致（同一测试数据 total=8.7434 mL、asym=0.0074）。
8. 上一轮技术核查报告中记录的既有缺陷（如 HTML 报告图片相对路径、`/api/segment` 非法 ids 处理等）不在本次升级范围内，未做改动。

---

## 七、复现与测试命令

```bash
# 1) 启动开发服务（使用测试数据目录）
set HIPSEG_DATA_ROOT=D:\Grade two master\hipseg-system\tests\dev_data
python -m uvicorn hipseg.web.app:app --host 127.0.0.1 --port 8781

# 2) 查看器交互自动化验证（29 项）
python tests/v13_verify_viewer.py 2 9341

# 3) API 回归、缓存与 2D 回归（38 项）
python tests/v13_api_regression.py

# 4) 截图
python tests/v13_verify_viewer.py 2 9351     # 查看器各状态截图
python tests/v13_shot_app.py 2 9371          # 结果页 3D 截图
python tests/v13_shot_app.py 4 9373          # 结果页 2D 回归截图

# 5) 打包版冒烟（先将 tests/dev_data 复制为测试数据目录并把 settings.json 端口改为 8782）
python tests/v13_frozen_smoke.py
```

---

*报告生成日期：2026-12-18。所有功能与数据均来自实际运行验证，未完成或未验证的内容已在第六节如实说明。*
