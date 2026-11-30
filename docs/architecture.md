# 架构（v0.1 / v0.2 预览）

## 1. 目标与边界

`Anime2Real-Tool-HeadMeasure` 是面向 kigurumi 头壳定制的头部尺寸测量工具。已交付：

- 一个可运行的 Python 参考实现：输入头部网格 + landmarks，输出头围、头宽、头高、瞳高、瞳距、头深。
- 一个 iOS App：照片拍摄（AVFoundation）+ ARKit 面部追踪检查 + OBJ/landmarks 导入 + 测量报告展示。
- 一套共享的测量规格、JSON schema、采集协议与验证计划。
- v0.2 预览：iOS 拍摄页（照片 + manifest → zip）、拍摄归档校验/解包（`capture inspect` / `capture unpack`）、COLMAP 照片重建适配器、刚性标尺尺度工具与网格预清理（`prepare`），把照片变成带 mm 尺度、可继续标注的网格。

v0.2 预览仍未包含：

- iOS 端上重建、自动标尺识别、孔洞修复/重拓扑/语义去背景；
- Object Capture / 扫描仪接入；
- GNM/FLAME 自动拟合；
- 真人精度验证结论；
- 医疗/工业计量认证。

## 2. 组件

```text
┌──────────────────────────────────┐
│ iOS App                          │
│  Photo capture (AVFoundation)    │
│   → photos + manifest → zip      │
│  Face check (ARKit)              │
│  Import (OBJ + landmarks)        │
│  Report (table / share)          │
└──────────────┬───────────────────┘
               │ 导入/报告：同一套 JSON 契约
               │ 拍摄：用户手动导出 zip（不上传）
┌──────────────▼───────────────────┐
│ Python reference / desktop       │
│  capture (inspect/unpack)        │
│  reconstruct (COLMAP) → scale    │
│  prepare (mesh cleanup)          │
│  io / landmarks / measure        │
│  report / cli / synthetic        │
└──────────────┬───────────────────┘
               │ 可选
┌──────────────▼───────────────────┐
│ External / Future                │
│  COLMAP 3.8+（外部可执行）       │
│  Object Capture / 扫描仪         │
│  GNM / FLAME fitting             │
└──────────────────────────────────┘
```

## 3. Python 包

```text
src/headmeasure/
├── __init__.py        # 公共 API
├── __main__.py        # python -m headmeasure
├── cli.py             # argparse 子命令
├── io.py              # OBJ/PLY/STL 加载、单位换算、bbox
├── landmarks.py       # landmarks JSON 读写与校验
├── measurements.py    # 六个测量项与置信度
├── report.py          # JSON + Markdown 输出
├── capture.py         # iOS 拍摄归档校验与安全解包（v0.2 预览）
├── reconstruct.py     # COLMAP 适配器（v0.2 预览）
├── prepare.py         # 网格预清理：组件/退化面/重复顶点（v0.2 预览）
├── scale.py           # 刚性标尺尺度工具（v0.2 预览）
└── synthetic.py       # 合成椭球头 + landmarks（测试/演示）
```

公共 API（测试与 iOS 文档共用）：

```python
from headmeasure import load_mesh, load_landmarks, measure_head, write_json, write_markdown

mesh = load_mesh("head.obj", unit="mm")
landmarks = load_landmarks("landmarks.json")
result = measure_head(mesh, landmarks)
write_json(result, "report.json", source={"mesh": "head.obj", "landmarks": "landmarks.json"})
write_markdown(result, "report.md", source={"mesh": "head.obj", "landmarks": "landmarks.json"})
```

`measure_head` 返回 `MeasurementResult`，包含 `measurements: dict[str, Measurement]` 与 `warnings: list[str]`。

v0.2 预览的拍摄归档 API 从包顶层导出（实现位于 `headmeasure.capture`）：

```python
from headmeasure import CaptureError, inspect_capture, unpack_capture

inspection = inspect_capture("20261130-093000.zip")   # 只读，不解包
bundle = unpack_capture("20261130-093000.zip", "photos/session")

print(bundle.images_dir)  # 直接作为 reconstruct 的 IMAGES_DIR
```

`inspect_capture` 返回 `CaptureInspection`（`source`、`kind`、`manifest`、`session_prefix`、`image_count`、`warnings`）；`unpack_capture` 返回 `CaptureBundle`（`root`、`images_dir`、`manifest`、`warnings`）。目录输入不复制，`destination` 被忽略。

v0.2 预览的重建/尺度 API 也从包顶层导出：

```python
from headmeasure import ColmapConfig, run_colmap, scale_mesh_file

config = ColmapConfig(matcher="exhaustive", quality="high")
result = run_colmap("photos/head", "work/colmap", "work/head_raw.ply", config=config)

# p1 / p2 为标尺两端在原始网格中的坐标；示例数值仅作占位
scaled = scale_mesh_file(
    "work/head_raw.ply", "work/head_mm.obj",
    p1=[0.0, 0.0, 0.0], p2=[0.0, 0.0, 0.5], known_mm=150.0,
)
```

v0.2 预览的网格预清理 API 位于 `headmeasure.prepare`：`PrepareConfig` 控制是否只保留最大组件、组件面数阈值、退化面清理与顶点焊接；`prepare_mesh(mesh, config)` 返回清理后的网格与 `PrepareReport`，`prepare_mesh_file` 负责加载、导出和写报告（报告字段见 [`prepare-spec.md`](prepare-spec.md)）。CLI 为 `headmeasure prepare`，用户指南见 [`prepare.md`](prepare.md)。

## 4. v0.2 预览：拍摄归档、重建、尺度与预清理

数据流：

```text
iOS zip / 已解压会话目录
  │ inspect_capture（只读；校验 manifest）
  │ unpack_capture（安全解包；不做重建或精度验证）
  ▼
images_dir
  │ inspect_photo_set（扩展名、数量、warning）
  ▼
build_colmap_commands（7 条 argv）
  │ run_colmap（可 dry-run）
  ▼
workspace/sparse/0 + workspace/dense/
  │ dense/meshed.ply
  ▼
--out 网格（无尺度）
  │ scale_mesh_file(p1, p2, known_mm)
  ▼
mm 网格
  │ prepare_mesh（可选；移除不连通组件/退化面/重复顶点，不改变坐标与尺度）
  ▼
清理后的网格 → landmarks → measure_head → report
```

模块职责：

- `capture.py`：`CaptureManifest`、`CaptureInspection`、`CaptureBundle`、`inspect_capture`、`unpack_capture`、`CaptureError`。`inspect_capture` 读取 zip 归档或会话目录，校验 manifest 与文件一致性但不解包；`unpack_capture` 对 zip 做安全解包（拒绝绝对路径、`..`、反斜杠、符号链接、非文件条目与超限归档），对目录直接返回。它不运行 COLMAP、不做尺度或测量，也不判断照片覆盖、清晰度或精度。
- `reconstruct.py`：`PhotoSetSummary`、`inspect_photo_set`、`ColmapConfig`、`build_colmap_commands`、`run_colmap`、`ReconstructionResult`。照片不足只产生 warning，`run_colmap` 在未 `force` 时拒绝；`dry_run` 不创建目录、不检查二进制、不执行命令；真实执行时逐条运行命令，非零退出即抛 `ReconstructionError`；成功后用 trimesh 从 `dense/meshed.ply` 导出 `--out`。
- `prepare.py`：`PrepareConfig`、`PrepareReport`、`prepare_mesh`、`prepare_mesh_file`（加载、导出与报告）。复制输入网格，按配置焊接重复顶点、移除退化面/重复面、拆分连通组件并按面数过滤；`keep_largest=True` 时只保留最大组件，否则保留所有 ≥ 阈值的组件；返回清理后的网格与统计报告。它不做孔洞修复、重拓扑、平滑、缩放/旋转/平移或语义背景分割。
- `scale.py`：`scale_mesh_to_reference` 校验两个三维有限点、非零距离和正的 `known_mm`，按 `known_mm / ||p2 - p1||` 复制并缩放网格；`scale_mesh_file` 负责加载（按 `unit` 换算到 mm）与导出。

边界：

- `capture.py` 只校验 manifest 与安全解包；不运行 COLMAP、不做重建/尺度/测量/精度判断，也不修改照片内容。
- zip 条目一律不可信：拒绝绝对路径、`..`、反斜杠、符号链接与非文件条目；单文件 ≤ 200 MiB、解压总计 ≤ 4 GiB、条目 ≤ 5000。
- `capture unpack` 打印的 `images_dir` 直接作为 `reconstruct` 的 `IMAGES_DIR`；`manifest.min_required` 不自动传给 `reconstruct --min-images`。
- COLMAP 是外部可执行，不随包分发；未安装时给出安装提示。
- 不做 COLMAP 版本探测；命令按 3.8+ 常用参数编写，版本差异由用户按报错调整。
- 不自动识别标尺、不自动标注 landmarks、不做孔洞修复/重拓扑；`prepare` 只做有限的组件与退化面清理，语义去背景和网格修复仍是人工步骤。
- `prepare` 只按连通组件和面数过滤，不识别「头」或「背景」；与头相连的背景/肩颈不会被移除，最大组件也可能是背景。
- `prepare` 保持输入坐标、尺度和朝向；移除组件或焊接顶点会改变顶点索引和文件拓扑，landmarks 应在清理后的网格上重新标注或核对。
- `--keep-largest` 可能把独立标尺当作小碎片删除；尺度应在清理前完成，或先在原始网格记录标尺两端坐标。
- 重建输出的坐标系由 COLMAP 决定；尺度工具只做等比缩放，不对齐 `+X/+Y/+Z`，对齐在建模软件中完成。
- 测试不得依赖本机 COLMAP：dry-run、缺失二进制和假二进制路径必须可用。

## 5. iOS App

```text
ios/
├── HeadMeasure.xcodeproj
└── HeadMeasure/
    ├── App/            # @main、TabView、About
    ├── Capture/        # 拍摄页（PhotoCapture*：AVFoundation、manifest、zip）与 ARKit 面部追踪
    ├── Import/         # 文件导入 OBJ + landmarks JSON
    ├── Core/           # Mesh、OBJLoader、Landmarks、MeasurementEngine、Report
    └── Resources/      # Assets、Info.plist 配置
```

- iOS 17+；Swift 6；SwiftUI。导航为导入 / 拍摄 / 面部 / 报告 / 关于五个 tab。
- 拍摄页（v0.2 预览）用 `AVCaptureSession` + `AVCapturePhotoOutput`，后置广角 1×、仅竖屏；助手模式最低 36、推荐 44 张，转椅模式最低 44、推荐 80 张。达到最低张数才能「完成并导出」。
- 照片与 `manifest.json` 写入 `Documents/Captures/<session-id>/`（`session-id` 为本地时间 `yyyyMMdd-HHmmss`，照片从 `photo_0001.jpg` 起编号）；导出用 `NSFileCoordinator` 打包为 `<session-id>.zip`，zip 内保持 `Captures/<session-id>/` 结构，经 `ShareLink` 交给用户。手机端不运行 COLMAP、不上传、不写系统相册、不请求照片库权限。
- `manifest.json` 是 App 本地拍摄清单（`schema_version` 固定 `1.0`、`app_version` 当前 `0.1.0`），字段见 `docs/ios-photo-capture-spec.md` §4；它不属于 `schema/` 下的测量数据契约。
- 桌面端用 `capture inspect` / `capture unpack` 校验并安全解包 zip，再把打印的 `images_dir` 交给 `reconstruct`；`capture` 不在手机上运行，也不改变 iOS 端契约。
- 模拟器或没有相机的设备显示说明页，不启动 capture session，不崩溃；本次没有带相机真机，拍摄路径未实测，正式使用前必须在真机验证。
- 面部追踪用 `ARFaceTrackingConfiguration`，仅能覆盖面部；v0.1 不保存网格，头围/头宽/头高需要导入全头网格。
- 测量核心与 Python 实现共用 `docs/measurement-spec.md`；Swift 端只实现 v0.1 的六个测量项。
- OBJ 导入支持 ASCII `v`/`f`；PLY/STL 不在 v0.1 范围。
- 报告可导出 JSON 与 Markdown（ShareLink）。

## 6. 数据契约

- `schema/landmarks.schema.json`：landmarks 输入。
- `schema/report.schema.json`：测量报告输出。
- `manifest.json`（拍摄会话）：App 本地清单，`schema_version` 固定 `1.0`，字段见 `docs/ios-photo-capture-spec.md` §4；不写入 `schema/`，也不参与测量。
- `prepare --report` JSON：网格清理统计，字段固定见 `docs/prepare-spec.md` §4；不写入 `schema/`，也不影响测量报告 schema。
- 两端实现必须以 schema 为准；新增字段只能追加，不能重命名。

## 7. 失败模式

| 情况 | 行为 |
|---|---|
| 缺少必填 landmark | 报错，不输出测量 |
| 网格为空/面数为 0 | 报错 |
| `prepare` 清理后无面，或所有组件低于 `min_component_faces` | 报错，不输出网格；提示降低阈值或检查输入 |
| `prepare --out` 后缀不是 `.obj` / `.ply` / `.stl` | 报错，不输出 |
| `prepare` 保留的最大组件不是头 | 不报错但输出错误对象；需人工检查并改用阈值/手工裁剪 |
| 头围截面无闭合环 | 输出总长 + warning，置信度 ×0.6 |
| landmark 离表面过远 | warning，置信度 ×0.8 |
| 头宽搜索带为空 | 报错，要求提供 euryon |
| 单位不明 | CLI 默认 mm；报告记录 unit |
| iOS 相机权限被拒绝 | 显示「打开设置」，不启动相机会话 |
| 模拟器 / 设备无相机 | 显示降级说明页，不启动 session，不崩溃 |
| 拍摄照片数 < 模式最低值 | 「完成并导出」禁用，继续计数 |
| 单张拍摄失败 | 显示可读错误，不增加计数 |
| `manifest.json` 写入失败 | 保留照片并提示，不生成空 zip |
| zip 生成或分享失败 | 提示错误；照片保留，可重试导出 |
| iOS zip/会话目录不存在，或既不是 zip 也不是目录 | 报错，提示检查路径 |
| manifest 字段缺失、版本错误、`mode` 非法或照片不一致 | 报错，提示重新从 App 导出；不做部分解包 |
| zip 含绝对路径、`..`、反斜杠、符号链接、非文件条目或超出大小/条目限制 | 报错，不写入目标目录 |
| `capture unpack --out` 非空且未 `--force` | 报错；`--force` 只覆盖同名文件，不删除其他文件 |
| manifest 的 `created_at` 无法解析、`notes` 过长或含未知字段 | warning，继续处理 |
| 照片数 < `min_images` 且未 `force` | 报错，提示补拍；`--force` 可继续但不推荐 |
| COLMAP 不在 `PATH` / 不可执行 | 报错，提示安装 COLMAP |
| COLMAP 子命令非零退出 | 报错，错误包含命令与退出码 |
| `dense/meshed.ply` 不存在 | 报错，提示检查稠密阶段与 workspace |
| 标尺两点非有限/重合，或 `known_mm <= 0` | 报错，不输出缩放网格 |

## 8. 未来扩展

1. **v0.2 全头采集**：iOS 照片采集、拍摄归档校验/解包、COLMAP 适配器 + 刚性标尺尺度工具 + 网格预清理（`prepare`：组件/退化面/重复顶点）已落地（预览）；端上重建、Object Capture/扫描仪接入、孔洞修复/重拓扑、自动标尺校验待完成。
2. **v0.3 自动 landmark**：GNM/FLAME 拟合 + MediaPipe/3DDFA 2D 关键点，减少手动标注。
3. **v0.4 验证**：25–30 名真人（≥20 可分析），软尺/卡尺/高精度扫描对比，发布误差报告。
4. **v1.0 产品化**：引导拍摄、头壳店家模板、PDF 报告、隐私与数据删除。
