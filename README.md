<div align="center">
  <h1>Anime2Real-Tool-HeadMeasure</h1>
  <p><b>为 kigurumi 头壳定制而做的头部尺寸测量工具</b></p>
  <p>输入头部网格与 landmarks，输出头围、头宽、头高、瞳高、瞳距、头深，以及带方法、置信度和 warning 的 JSON / Markdown 报告。</p>
  <p>
    <a href="https://github.com/Anime2Real/Anime2Real-Tool-HeadMeasure"><img alt="GitHub" src="https://img.shields.io/badge/GitHub-Anime2Real--Tool--HeadMeasure-181717?logo=github"></a>
    <a href="LICENSE"><img alt="Code: PolyForm NC 1.0.0" src="https://img.shields.io/badge/Code-PolyForm%20NC%201.0.0-orange.svg"></a>
    <a href="LICENSE-DOCS"><img alt="Docs: CC BY-NC-SA 4.0" src="https://img.shields.io/badge/Docs-CC%20BY--NC--SA%204.0-lightgrey.svg"></a>
    <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-blue.svg">
    <img alt="iOS 17+" src="https://img.shields.io/badge/iOS-17%2B-black.svg">
    <img alt="Status: v0.1 alpha" src="https://img.shields.io/badge/Status-v0.1%20alpha-yellow.svg">
  </p>
</div>

> ⚠️ **v0.1 状态**：开发中的几何参考实现。**不是医疗设备**，**未做真人精度验证**，不构成医疗、工业计量或头壳合身承诺。测量定义以 [`docs/measurement-spec.md`](docs/measurement-spec.md) 为唯一权威。v0.2 预览新增 iOS「拍摄」页（拍 36–80 张头部照片、写 manifest、导出 zip）、拍摄归档校验/解包（`capture inspect/unpack`）、COLMAP 照片重建适配器、刚性标尺尺度工具与网格预清理（`prepare`，见 [`docs/reconstruction.md`](docs/reconstruction.md) 与 [`docs/prepare.md`](docs/prepare.md)）；`prepare` 只移除不连通组件/退化面/重复顶点，不补洞、不重拓扑、不缩放；手机端不重建、不上传，端上孔洞修复/重拓扑与真人精度结论仍未完成。

## 🎯 项目简介

Kigurumi 头壳是定制件。远程下单通常需要头围、头宽、头高、瞳高、瞳距等尺寸，但软尺路径、头发厚度、耳宽和照片比例都会带来偏差。本项目把「采集 → 网格 + landmarks → 测量 → 报告」标准化，让定制者和店家使用同一套可复现的数值、方法和置信度。

```text
拍摄（iOS「拍摄」页 / 相机 / 扫描仪，按 docs/capture-protocol.md）
        │  iOS：照片 + manifest → zip；手机端不重建、不上传
        ▼
照片集 ── v0.2 预览：reconstruct（COLMAP）→ scale（刚性标尺）
        ▼
头部网格（OBJ / PLY / STL）
        │  可选：prepare（移除不连通碎片/退化面；不缩放）
        ▼
头部网格 + landmarks（JSON）
        │
        ▼
headmeasure（Python 参考实现 / iOS App）
        │  同一套 docs/measurement-spec.md + schema/
        ▼
report.json + report.md
```

- 六项固定测量，单位 mm，保留 0.1 mm，带 `method`、`confidence`、`warnings`。
- v0.1 / v0.2 预览都只在本地处理，不联网、不登录、无分析埋点。
- 合成数据 demo 可复现；真人验证是 v0.4 的门槛，**当前没有真人精度结论**。

## 📌 版本范围与边界

| 部分 | 内容 |
|---|---|
| 测量规格 | 坐标系、8 个必填 + 2 个可选 landmarks、六项定义、置信度、报告格式 |
| 数据契约 | [`schema/landmarks.schema.json`](schema/landmarks.schema.json)、[`schema/report.schema.json`](schema/report.schema.json) |
| Python 参考实现 | 网格 / landmarks 读取、六项测量、JSON / Markdown、CLI、合成椭球 demo |
| iOS App | v0.1：ARKit 面部追踪检查（不保存网格/不生成测量）、OBJ + landmarks 导入、报告展示与分享；v0.2 预览：照片拍摄页（AVFoundation，助手/转椅模式、manifest、zip 导出） |
| 采集协议 | 助手模式、转椅模式、正面自拍；紧身帽、光线、照片数量、尺度参考 |
| 验证 | 合成数据容差；25–30 人真人验证计划（≥20 可分析，v0.4，尚未执行） |
| **v0.2 预览（iOS 拍摄 + 归档校验/解包 + COLMAP 适配器 + 尺度 + 网格预清理）** | **iOS 拍摄页（助手 36/44、转椅 44/80 → manifest → zip）+ 拍摄归档检查/安全解包（`capture inspect` / `capture unpack`）+ COLMAP 照片重建适配器（`reconstruct`）+ 刚性标尺尺度工具（`scale`）+ 网格预清理（`prepare`：移除不连通背景碎片/退化面/重复顶点，不补洞/重拓扑/缩放）**；`capture unpack` 只做 manifest/归档校验与解包，不做重建或精度验证；手机端重建、端上孔洞修复/重拓扑、自动标尺识别与真人精度结论未完成 |

当前分支仍在开发：Python 测试与 iOS 构建以实际运行结果为准；示例数据仅用于联调。v0.2 预览覆盖「iOS 拍摄 → 归档校验/解包 → 照片 → 带尺度的网格 →（可选）`prepare` 预清理」；默认重建输出仍可能有破洞、相连背景与噪声，`prepare` 只做有限清理，不补洞、不重拓扑。

v0.1 **不做**（v0.2 预览已部分覆盖第一项）：

- 全头自动重建的产品化（v0.2 预览已提供 iOS 照片采集、拍摄归档校验/解包、COLMAP 适配器与有限网格预清理；手机端重建、端上孔洞修复/重拓扑与真人精度结论未完成）；
- GNM / FLAME 自动 landmark；
- 真人精度结论或医疗 / 工业计量认证；
- 头壳 CAD、放量、开模；
- 云账户、支付、社交；
- Android / Web；
- 面部识别或身份验证。

## 🚀 快速开始

### Python CLI

要求 Python 3.10+；推荐用 [uv](https://docs.astral.sh/uv/) 配合仓库的 `Makefile`。

```bash
make setup     # uv venv .venv --python 3.12 + editable install
make demo      # 生成合成椭球头、landmarks 与 JSON/Markdown 报告到 examples/
make test      # pytest
```

已有 `.venv` 时可跳过 `make setup`；若 `headmeasure` 未安装，运行 `uv pip install --python .venv/bin/python -e ".[dev]"`。

`make demo` 等价于：

```bash
.venv/bin/python -m headmeasure demo --out-dir examples
```

生成（报告文件名以命令输出为准）：

```text
examples/demo_head.obj          # 合成头部网格
examples/demo_landmarks.json    # 合成 landmarks
examples/demo_report.json       # 测量报告（JSON）
examples/demo_report.md         # 测量报告（Markdown）
```

不使用 `uv` 时：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m headmeasure demo --out-dir examples
.venv/bin/python -m pytest
```

CLI 入口为 `headmeasure` 或 `python -m headmeasure`：

```bash
.venv/bin/python -m headmeasure --help

# 测量自己的网格（默认 mm；cm/m/in 用 --unit 声明）
.venv/bin/python -m headmeasure measure head.obj \
  --landmarks landmarks.json \
  --json report.json --md report.md
```

`measure` 的网格是位置参数，`--landmarks` 必填；不写 `--json` / `--md` 时把 Markdown 报告打印到 stdout。`inspect` 可查看网格 bbox、水密性和 landmark 到表面的距离。

### iOS zip → capture unpack → reconstruct（v0.2 预览）

如果照片来自 iOS「拍摄」页，先校验归档并安全解包；不要手工解压或只取部分照片。`capture unpack` 只校验 `manifest.json` 与目录结构并解包，**不做重建、不做尺度换算、不做精度验证**。

```bash
# 1) 查看清单，不解包
.venv/bin/python -m headmeasure capture inspect ~/Downloads/20261130-093000.zip

# 2) 安全解包；成功后会打印 images_dir
.venv/bin/python -m headmeasure capture unpack ~/Downloads/20261130-093000.zip \
  --out photos/session
```

把打印的 `images_dir`（例如 `photos/session/Captures/20261130-093000`）作为下面 `reconstruct` 的 `IMAGES_DIR`。manifest 的 `min_required` 不会自动传给 `reconstruct --min-images`：助手模式至少 36、转椅模式至少 44。字段、安全限制与错误见 [`docs/reconstruction.md`](docs/reconstruction.md) §5 和 [`docs/capture-archive-spec.md`](docs/capture-archive-spec.md)。

### 照片重建与尺度（v0.2 预览）

COLMAP 需另行安装（macOS `brew install colmap`，Ubuntu `apt install colmap`，Windows 见[官方安装文档](https://colmap.github.io/install.html)）。完整流程、标尺坐标读法与限制见 [`docs/reconstruction.md`](docs/reconstruction.md)。

```bash
# 1) 只打印 COLMAP 命令，不执行（无需已安装 COLMAP）
.venv/bin/python -m headmeasure reconstruct photos/head \
  --workspace work/head_colmap --out work/head_raw.ply --dry-run

# 2) 正式重建（照片数、覆盖与标尺要求见采集协议）
.venv/bin/python -m headmeasure reconstruct photos/head \
  --workspace work/head_colmap --out work/head_raw.ply \
  --matcher exhaustive --quality high --mesher poisson

# 3) 用标尺两端 3D 坐标与已知长度缩放到 mm（坐标为示例，替换为实测值）
.venv/bin/python -m headmeasure scale work/head_raw.ply \
  --p1 0.128 0.442 0.031 --p2 0.481 0.439 0.028 \
  --known-mm 150.0 --out work/head_mm.obj
```

缩放后照常运行 `measure`。`reconstruct` 默认至少 24 张照片；推荐数量、紧身帽、光线和刚性标尺要求见 [`docs/capture-protocol.md`](docs/capture-protocol.md)。

### 网格预清理（v0.2 预览）

COLMAP/扫描仪的原始网格常含悬浮碎片、桌面残留和退化面。`prepare` 可移除与主网格不连通的组件（默认只保留面数最多者）、退化面和重复顶点；它**不补洞、不重拓扑、不平滑、不缩放/旋转/平移**。

```bash
# 在完成 scale 之后清理毫米网格；坐标与尺度不变
.venv/bin/python -m headmeasure prepare work/head_mm.obj \
  --out work/head_clean.obj --report work/prepare.json

# 或保留所有 ≥ 100 面的组件（独立标尺面数也需 ≥ 100）
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --no-keep-largest --min-component-faces 100 \
  --out work/head_clean.ply
```

默认 `--keep-largest` 可能把独立标尺当作小碎片删除：如果还没读标尺坐标，请先 `scale` 或在原始网格记录两端坐标。参数、JSON/Markdown 报告字段、组件/背景处理与限制见 [`docs/prepare.md`](docs/prepare.md)。

也可以直接使用公共 API（与 `docs/architecture.md` 一致）：

```python
from headmeasure import load_mesh, load_landmarks, measure_head, write_json, write_markdown

mesh = load_mesh("head.obj", unit="mm")
landmarks = load_landmarks("landmarks.json")
result = measure_head(mesh, landmarks)

source = {"mesh": "head.obj", "landmarks": "landmarks.json"}
write_json(result, "report.json", source=source)
write_markdown(result, "report.md", source=source)
```

网格与 landmarks 必须在同一坐标系、同一单位；v0.1 不做自动配准。坐标定义见 [`docs/measurement-spec.md`](docs/measurement-spec.md) §1。

### iOS

要求 Xcode 16+、iOS 17+、Swift 6。

```bash
open ios/HeadMeasure.xcodeproj
# 或仅构建模拟器
make ios-build
```

- 「拍摄」页需要带后置相机的真机；模拟器没有相机，只显示降级说明，可构建但不能拍摄。当前没有带相机真机，拍摄路径只做编译级验证、**未实测**。
- ARKit 面部追踪检查需要带 TrueDepth 前摄的真机；模拟器同样只显示说明页。
- 拍摄页只负责拍照、计数、写 `manifest.json` 和打包 zip；照片保存在 App 沙盒，导出由用户通过系统分享面板触发，App 不自动上传。
- 「导入」页与「报告」页提供 **3D 网格预览**：SceneKit 可旋转/缩放查看最终用于测量的 OBJ，并显示 X 左 / Y 上 / Z 前坐标方向；landmarks 数值见报告，当前预览不叠加标记；卡片右上角可全屏查看。
- 「导入」页提供 **「载入内置示例」**：使用 App 内置的 MakeHuman 头部示例 `demo_head.obj`（CC0 1.0，已裁剪为头+眼球并缩放到 mm）与 `demo_landmarks.json`，一键跑通六项测量、置信度与报告导出；示例不是真人扫描，landmarks 为演示近似点，不能用于头壳下单或精度判断。来源见 [`ios/HeadMeasure/Resources/Demo/SOURCE.md`](ios/HeadMeasure/Resources/Demo/SOURCE.md)。
- v0.1 的面部追踪**只覆盖面部**，无法生成头围、头宽、头高、头深所需的全头网格；这些尺寸请导入外部全头 OBJ + landmarks。
- 报告可通过系统分享面板导出 JSON / Markdown。

#### 拍摄 → 导出 → 桌面重建

1. 打开「拍摄」tab，选择模式：
   - **助手模式**：最低 36 张，推荐 44 张（平视/俯视/仰视各 12 张 + 头顶/后颈补拍）；
   - **转椅模式**：最低 44 张，推荐 80 张（每 10° 一张，两圈 + 头顶 8 张）。

   按 [`docs/capture-protocol.md`](docs/capture-protocol.md) 完成摆位、布光、紧身帽和刚性标尺准备。App 只统计张数，不判断覆盖、清晰度或标尺是否合格。
2. 达到最低张数后点「完成并导出」。照片与 `manifest.json` 位于 App 沙盒的 `Documents/Captures/<session-id>/`，导出的 `<session-id>.zip` 通过系统分享面板发到 Mac。
3. 在 Mac 上先校验并安全解包；不要手工解压或只取部分照片：

```bash
.venv/bin/python -m headmeasure capture inspect ~/Downloads/20261130-093000.zip
.venv/bin/python -m headmeasure capture unpack ~/Downloads/20261130-093000.zip \
  --out photos/session
```

命令会打印 `images_dir`（如 `photos/session/Captures/20261130-093000`）。用它运行（`--min-images` 使用该模式的 `min_required`：助手 36、转椅 44）：

```bash
.venv/bin/python -m headmeasure reconstruct \
  photos/session/Captures/20261130-093000 \
  --workspace work/20261130-093000_colmap \
  --out work/20261130-093000_raw.ply \
  --quality high --min-images 36
```

`capture unpack` 只校验 manifest/目录结构并解包，不运行 COLMAP、不验证照片质量或真人精度；覆盖、清晰度与标尺仍需人工检查。

再按 [`docs/reconstruction.md`](docs/reconstruction.md) 用刚性标尺 `scale`、标注 landmarks、`measure`。

手机端**不运行 COLMAP、不计算头围、不做网格修复、不上传照片**；拍摄和重建效果需要在桌面检查，**未做真人精度验证**。

## 📊 测量项

所有输出单位为 mm，保留 0.1 mm。坐标系：`+X` = 受试者左侧，`+Y` = 上，`+Z` = 面部朝向。

| 键 | 项目 | 定义 | 备注 |
|---|---|---|---|
| `head_circumference` | 头围 | 过 `glabella` 与 `opisthocranion` 的平面与头部表面交线的周长 | 软尺绕头一周的平面近似；无闭合环时取线段总长并写 warning |
| `head_width` | 头宽 | 正面最宽处，不含耳朵 | 优先 `left_euryon`–`right_euryon` 距离；否则取耳上带（较高耳屏上方 0.10H 至头顶下方 0.05H） |
| `head_height` | 头高 | `vertex`–`menton` 直线距离 | 不是弧长 |
| `eye_height` | 瞳高 | 双瞳孔中点–`menton` 直线距离 | — |
| `ipd` | 瞳距 | `left_pupil`–`right_pupil` 距离 | — |
| `head_depth` | 头深 | `glabella`–`opisthocranion` 直线距离 | 辅助核对，不作为头壳主尺寸 |

头宽耳上带中的 `H = vertex.y - menton.y`；带宽和取点规则以 `docs/measurement-spec.md` §3.2 为准。

Landmarks：必填 `vertex`、`menton`、`glabella`、`opisthocranion`、`left_pupil`、`right_pupil`、`left_tragus`、`right_tragus`；可选 `left_euryon`、`right_euryon`。缺少必填点会拒绝测量。

置信度是 0–1 的启发式质量分，不是「数值正确的概率」：水密网格基础 0.90，非水密 0.75；landmark 离表面过远、头围无闭合环会降分并写 warning；头宽用 euryon 为 0.95，用耳上带为 0.85。

## 🗂 目录结构

```text
Anime2Real-Tool-HeadMeasure/
├── README.md
├── pyproject.toml / Makefile
├── AGENTS.md / CONTRIBUTING.md
├── LICENSE / LICENSE-DOCS / NOTICE / COMMERCIAL.md / ASSETS.md
├── docs/
│   ├── measurement-spec.md   # 权威测量定义
│   ├── architecture.md       # 模块边界与公共 API
│   ├── reconstruction-spec.md # reconstruct / scale 开发契约（v0.2 预览）
│   ├── reconstruction.md     # 照片→COLMAP→尺度→测量用户指南
│   ├── prepare-spec.md       # prepare 开发契约（v0.2 预览）
│   ├── prepare.md            # COLMAP 原始网格→预清理→landmark/测量用户指南
│   ├── requirements.md       # 用户故事、范围、精度目标、隐私
│   ├── capture-protocol.md   # 助手/转椅/自拍、紧身帽、光线、尺度
│   ├── capture-archive-spec.md # capture inspect/unpack 开发契约（v0.2 预览）
│   ├── ios-photo-capture-spec.md # iOS 拍摄页契约（manifest / zip）
│   ├── validation.md         # 真人验证计划与验收标准
│   └── roadmap.md            # v0.1 → v1.0
├── schema/
│   ├── landmarks.schema.json
│   └── report.schema.json
├── src/headmeasure/          # Python 参考实现
│   ├── ...
│   ├── capture.py            # iOS zip/会话目录校验与安全解包（v0.2 预览）
│   ├── reconstruct.py        # COLMAP 适配器（v0.2 预览）
│   ├── prepare.py            # 网格预清理（v0.2 预览）
│   └── scale.py              # 刚性标尺尺度工具（v0.2 预览）
├── tests/                    # pytest，仅合成数据
├── ios/                      # iOS 17+ / SwiftUI / ARKit / AVFoundation
│   └── HeadMeasure/
│       ├── Capture/          # 拍摄页（PhotoCapture*）、ARKit 面部追踪
│       └── App/ Import/ Report/ Core/
├── examples/                 # make demo 生成的示例
├── tools/                    # compare_tape.py 等辅助脚本
└── .github/workflows/ci.yml  # Python 3.12 + pytest
```

## ⚠️ 精度与免责声明

**合成数据验收（v0.1）**

| 项目 | 容差 |
|---|---|
| 球体截面周长 vs `2πr` | 相对误差 ≤ 0.5% |
| 椭球截面周长 vs Ramanujan | 相对误差 ≤ 1% |
| 头宽 / 头高 / 头深 / 瞳距 / 瞳高 | 绝对误差 ≤ 0.5 mm |
| 单位换算（cm / m / in） | 误差 ≤ 0.1 mm |

**真人数据：未验证。** v0.1 与 v0.2 预览都没有真人精度结论，不能把合成测试通过当作真人准确。25–30 人（≥20 可分析）、软尺/卡尺真值、Bland-Altman 与 ICC 的验收标准见 [`docs/validation.md`](docs/validation.md)；在验证通过并发布报告前，README、App 和宣传材料都不会宣称「达到 X mm 精度」或「与软尺一致」。

其他限制：

- 头围是平面截线，不是曲面测地线；真实软尺路径可能不同，必须校准后再比较。
- 头发、紧身帽厚度、landmark 标注、尺度标定和拍摄覆盖对结果影响很大；请按 [`docs/capture-protocol.md`](docs/capture-protocol.md) 采集。
- 头壳合身还取决于店家放量、内衬、发网和开合结构；本工具只输出头部尺寸，不输出壳体尺寸，也不保证合身。
- 置信度是启发式分数，不是概率；低置信度应人工复核或重拍。
- 本工具不是医疗设备，不用于诊断、治疗、手术规划或工业计量。

## 🧪 验证与工具

- [`docs/validation.md`](docs/validation.md)：真人验证计划，包含样本量、真值设备、Bland-Altman、ICC 和验收门槛；**当前状态为计划，未执行**。
- `tools/compare_tape.py`：把单份报告与软尺 CSV 做配对比较，输出每项 `n`、bias、SD 和 95% LoA；用于试点自查，不替代完整验证。
- `tools/selftest_compare_tape.py`：上述工具的自测，只使用合成数据。

```bash
.venv/bin/python tools/compare_tape.py report.json tools/sample_tape.csv
.venv/bin/python tools/selftest_compare_tape.py
```

仓库不包含真人照片、扫描网格、`prepare` 报告、landmarks 或测量报告；测试和示例只使用 `headmeasure.synthetic` 生成的合成数据。

## 📄 文档

| 文档 | 内容 |
|---|---|
| [`docs/measurement-spec.md`](docs/measurement-spec.md) | 坐标系、landmarks、六项算法、置信度、报告格式、合成容差（权威） |
| [`docs/architecture.md`](docs/architecture.md) | Python / iOS 模块边界、公共 API、失败模式、未来扩展 |
| [`docs/reconstruction.md`](docs/reconstruction.md) | iOS zip 校验/解包 → COLMAP → 尺度 → 测量完整工作流、COLMAP 安装、标尺读点、限制与隐私 |
| [`docs/reconstruction-spec.md`](docs/reconstruction-spec.md) | `reconstruct` / `scale` 开发契约（v0.2 预览） |
| [`docs/prepare.md`](docs/prepare.md) | COLMAP 原始网格 → `prepare` 预清理 → landmark/测量：命令、参数、报告、组件/背景处理与限制 |
| [`docs/prepare-spec.md`](docs/prepare-spec.md) | `prepare` 开发契约：配置、算法、报告字段、CLI 与测试要求（v0.2 预览） |
| [`docs/requirements.md`](docs/requirements.md) | 用户故事、范围与非目标、精度目标、设备与隐私 |
| [`docs/capture-protocol.md`](docs/capture-protocol.md) | 助手/转椅/正面自拍、紧身帽、光线、照片数量、尺度参考、iOS 拍摄页 |
| [`docs/capture-archive-spec.md`](docs/capture-archive-spec.md) | `capture inspect` / `capture unpack` 开发契约：manifest 校验、安全解包、CLI 与错误 |
| [`docs/ios-photo-capture-spec.md`](docs/ios-photo-capture-spec.md) | iOS 拍摄页契约：模式与张数、会话目录、`manifest.json`、zip 导出、隐私 |
| [`docs/validation.md`](docs/validation.md) | 25–30 人（≥20 可分析）真人验证、软尺/卡尺真值、Bland-Altman、ICC、验收标准 |
| [`docs/roadmap.md`](docs/roadmap.md) | v0.1 → v1.0 里程碑与退出条件 |

## ⚖️ 许可

- **代码**：[PolyForm Noncommercial License 1.0.0](LICENSE)，仅限非商业用途。
- **文档**：[CC BY-NC-SA 4.0](LICENSE-DOCS)。
- **商业使用**：需 Anime2Real 书面商业许可，见 [`COMMERCIAL.md`](COMMERCIAL.md)。
- **贡献**：提交 PR 前需签署 CLA，见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。
- 第三方组件与角色 IP 不适用上述许可，见 [`NOTICE`](NOTICE) / [`ASSETS.md`](ASSETS.md)。

本仓库是 **source-available + 严格非商用**，不是 OSI 开源。

---

如果这个项目对你有帮助，欢迎在 [GitHub](https://github.com/Anime2Real/Anime2Real-Tool-HeadMeasure) 点个 Star。
