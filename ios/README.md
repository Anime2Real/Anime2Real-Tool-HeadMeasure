# HeadMeasure iOS App (v0.1 / v0.2 预览)

SwiftUI + ARKit / AVFoundation 的 kigurumi 头壳尺寸测量 App。测量核心与 Python 参考实现共用
`docs/measurement-spec.md` 与 `schema/*.schema.json`。v0.2 预览新增「拍摄」页：采集 36–80 张
头部照片、写 `manifest.json`、导出 zip，供桌面 COLMAP 重建。

## 构建

在仓库根目录运行：

```bash
xcodebuild -project ios/HeadMeasure.xcodeproj -scheme HeadMeasure \
  -destination 'generic/platform=iOS Simulator' build CODE_SIGNING_ALLOWED=NO
```

也可以在 `ios/` 下运行 Makefile 目标（等价于 `cd ios` 后执行上面的 xcodebuild）：

```bash
make ios-build
```

模拟器构建不需要签名。若要在真机上验证拍摄或面部追踪，请在 Xcode 中为 `HeadMeasure` target 选择
开发团队（Signing & Capabilities），首次启动时允许相机权限。

### 最近一次构建结果

- 日期：2026-11-30
- 环境：Xcode 27.0（Build 27A266a）、Swift 6.4、iOS Simulator SDK 27.0
- 部署目标：iOS 17.0，`SWIFT_VERSION = 6.0`（Swift 6 语言模式）
- 命令：上面的 `xcodebuild -project ios/HeadMeasure.xcodeproj ...`
- 结果：退出码 `0`，`0` 个 error，`0` 个源码 warning，`** BUILD SUCCEEDED **`
- 覆盖范围：clean build 包含 `Capture/PhotoCapture*` 拍摄页源码（`PhotoCaptureView`、`PhotoCaptureModel`、`PhotoCaptureSession`、`PhotoCamera`）。
- 备注：首次全量构建时 Xcode 的 `appintentsmetadataprocessor` 输出过 1 条“未链接 AppIntents”工具提示，不影响产物；后续增量构建为 0 warnings。
- `HeadMeasure` target 与 shared scheme 均可被 `xcodebuild -project ios/HeadMeasure.xcodeproj -list` 识别。

## 目录

```text
ios/
├── HeadMeasure.xcodeproj/
│   ├── project.pbxproj
│   └── xcshareddata/xcschemes/HeadMeasure.xcscheme
└── HeadMeasure/
    ├── App/            # @main、TabView、AppModel、About、通用 UI
    ├── Core/           # Vector3、Mesh、OBJLoader、Landmarks、MeasurementEngine、Report
    ├── Import/         # OBJ + landmarks 文件选择、单位、计算
    ├── Capture/        # 拍摄页（PhotoCapture*）、ARFaceTrackingConfiguration 面部追踪与降级页
    ├── Report/         # 六项测量表格、warnings、ShareLink 导出
    └── Resources/      # Info.plist、Demo/（内置合成示例 OBJ + landmarks）
```

## 功能

- **导入**：`fileImporter` 选择 ASCII OBJ 与 landmarks JSON；显示顶点/三角面/水密状态；
  单位默认采用 landmarks JSON 的声明值，可手动覆盖并同时换算网格与 landmarks；
  计算在后台任务执行，成功后自动切到报告页。
- **3D 网格预览**：「导入」页在载入 OBJ 后、以及「报告」页在测量成功后，显示
  SceneKit 交互预览：单指旋转、双指缩放，显示 X 左 / Y 上 / Z 前方向；卡片右上角可全屏
  查看（无外层滚动干扰，适合精细旋转）。预览只显示最终网格，landmarks 数值见报告；
  预览不修改网格，也不参与测量。
- **内置示例**：「导入」页的「载入内置示例」按钮从 App 包内的 `Demo/demo_head.obj`
  与 `Demo/demo_landmarks.json` 读取 MakeHuman 头部示例（CC0 1.0，已裁剪为头+眼球并缩放到 mm；见
  `ios/HeadMeasure/Resources/Demo/SOURCE.md`），自动计算六项并跳转报告；
  用于没有扫描文件时验证 UI/测量链路，**不是真人扫描**，landmarks 为演示近似点，
  不能用于头壳下单或精度判断。
- **拍摄（v0.2 预览）**：第 2 个 tab，默认助手模式（最低 36、推荐 44 张），可切换转椅模式
  （最低 44、推荐 80 张）；页面显示「已拍 N / 推荐 R」，达到最低张数后才能「完成并导出」。
  首张拍摄后模式锁定；备注只写入 manifest，不改变照片。
  使用 `AVCaptureSession` + `AVCapturePhotoOutput`，后置广角 1×、仅竖屏；照片从
  `photo_0001.jpg` 起写入 `Documents/Captures/<session-id>/`，`manifest.json` 与照片同目录，
  记录 `schema_version`、`app_version`、模式、张数、设备型号、可选备注（≤200 字）与文件列表。
  导出时用 `NSFileCoordinator`
  打包为 `Documents/Exports/<session-id>.zip`，经 `ShareLink` 分享；照片保留，可再次导出或
  删除整个会话与已导出的 zip（删除前二次确认）。模拟器或无相机设备显示说明页，不启动 session，不崩溃。
  **手机端不运行 COLMAP、不计算头围、不上传、不写系统相册。**
- **面部追踪检查**：在带 TrueDepth 相机的真机上运行 `ARFaceTrackingConfiguration`，显示面部是否
  被跟踪与 AR 相机追踪状态；先检查相机权限。模拟器或没有 TrueDepth 的设备显示说明页，
  不启动 ARSession，不崩溃。v0.1 不保存面部网格、不生成测量值；该页只做设备追踪能力检查，
  不参与「拍摄」页的照片采集。
- **报告**：六项测量按固定顺序显示数值、`method` 与置信度；展示 warnings、来源文件、
  生成时间与免责声明；通过 `ShareLink` 导出 JSON 与 Markdown（临时文件在 App 沙盒内）。
- **关于**：六项定义、限制与置信度说明、隐私说明、版本与许可。

## 拍摄后：桌面重建

「完成并导出」得到 `<session-id>.zip`，zip 内通常为 `Captures/<session-id>/`（照片 + `manifest.json`）。
在 Mac 上不要手工解压；先用 `capture inspect` 校验清单，再用 `capture unpack` 安全解包：

```bash
.venv/bin/python -m headmeasure capture inspect ~/Downloads/20261130-093000.zip
.venv/bin/python -m headmeasure capture unpack ~/Downloads/20261130-093000.zip \
  --out photos/session
```

命令会打印 `images_dir`（如 `photos/session/Captures/20261130-093000`），把它交给 `reconstruct`：

```bash
.venv/bin/python -m headmeasure reconstruct \
  photos/session/Captures/20261130-093000 \
  --workspace work/head_colmap --out work/head_raw.ply --min-images 36
```

`capture unpack` 只校验 manifest 与目录结构并安全解包，不运行 COLMAP、不做重建、不做精度验证；
`--min-images` 请使用该模式的 `min_required`（助手 36、转椅 44）。随后按
[`docs/reconstruction.md`](../docs/reconstruction.md) 用刚性标尺 `scale`、标注
landmarks、`measure`。手机端不运行 COLMAP；拍摄和重建效果需在桌面检查，**未做真人精度验证**。

## 测量契约实现

- 六项：`head_circumference`、`head_width`、`head_height`、`eye_height`、`ipd`、`head_depth`。
- 头围：过 glabella 与 opisthocranion 的平面截线；端点按
  `max(1e-3 * bbox_diagonal, 0.01 mm)` 拼接；取投影面积最大的闭合环；无闭合环时使用
  所有交线段总长并把置信度乘 `0.6`、写 warning。没有交线时按 0 长度 + warning 处理，
  与 Python 参考实现一致。
- 头宽：同时有左右 euryon 时用两点距离（`euryon_landmarks`，置信度 `0.95`）；否则用
  vertex/menton 定义耳上带，取带内顶点 x 跨度（`tragus_band_vertex_span`，置信度 `0.85`）。
- 头高、瞳高、瞳距、头深均按规格使用直线距离。
- 置信度：水密 `0.9` / 非水密 `0.75`；每个远离表面的 head landmark 对相关测量各乘
  `0.8`（pupil 不检查）；最终裁剪到 `[0, 1]` 并保留 2 位小数。数值保留 0.1 mm。
- 报告 JSON 字段与 `schema/report.schema.json` 一致，`unit` 固定 `mm`，`generated_at`
  为 UTC ISO 8601，`coordinate_system` 固定 `subject_left/up/forward`。
- landmarks JSON 按 `schema/landmarks.schema.json` 校验：`schema_version` 必须为 `1.0`，
  单位仅 `mm/cm/m/in`，8 个必填点、euryon 可选，拒绝未知字段、非三维数组、布尔/非有限坐标。
- OBJ 支持 ASCII `v` / `f`，兼容 `v/vt`、`v//vn`、`v/vt/vn`、负索引和多边形扇形三角化；
  载入后焊接完全重复的顶点，使水密判断反映表面拓扑。

### 与 Python 参考实现的一致性

用 `headmeasure.synthetic.make_synthetic_head()` 生成同一组合成头 OBJ 与 landmarks，分别跑
Python CLI 与 Swift Core，六项测量值、`method`、置信度与 warnings 完全一致：

| 项目 | Python (mm) | Swift (mm) | 置信度 |
|---|---:|---:|---:|
| 头围 | 535.0 | 535.0 | 0.90 |
| 头宽（euryon） | 150.0 | 150.0 | 0.95 |
| 头高 | 190.0 | 190.0 | 0.90 |
| 瞳高 | 139.2 | 139.2 | 0.90 |
| 瞳距 | 64.0 | 64.0 | 0.90 |
| 头深 | 190.0 | 190.0 | 0.90 |

另外核对了无 euryon 的耳上带（148.2 mm、置信度 0.85）与两个远 landmark 同时降权
（头围/头深置信度 0.58）的场景，结果与 Python 一致。Swift Core 也用合成球/椭球检查了
球截面周长 ≤0.5%、椭球截面周长 ≤1%、单位换算与报告 JSON/Markdown 结构。

这些验证使用临时 Swift harness 完成（不随项目保留）；iOS 工程本身没有添加 XCTest target。

## 限制与风险

- **拍摄页需要真机**：需要 iOS 17+ iPhone 的后置相机。无相机真机可用时，拍摄路径（≥3 张、
  计数、`manifest.json`、zip）只做编译级验证，**未实测**；模拟器只能验证构建与启动。
- **手机端不重建**：拍摄页只保存照片并导出 zip；COLMAP、`scale`、landmark 标注与测量都在
  桌面按 [`docs/reconstruction.md`](../docs/reconstruction.md) 执行。App 只统计张数，不判断
  覆盖、清晰度或标尺是否合格，也不做真人精度验证。
- **ARKit 只覆盖面部**：`ARFaceTrackingConfiguration` 不含后脑与头顶，因此头围/头宽/头高
  必须导入全头网格；面部页不会生成测量报告。v0.1 不做全头重建、GNM/FLAME 拟合或自动
  landmark。
- 头围是平面截线近似，不是软尺测地线；置信度是启发式指标，不是精度保证。
- 只支持 ASCII OBJ（PLY/STL 不在 v0.1 范围）；大网格的最近表面距离计算是 O(landmarks ×
  triangles)，在旧设备上可能需要数秒，计算在后台任务中执行。
- 报告 `source` 使用文件名而非完整路径，减少泄露本地路径；导出前仍应检查文件名。
- 本次验证覆盖构建与模拟器启动（确认 5 个 tab）；拍摄页与无相机降级说明尚未实际点击
  走查，真机拍摄也未实测。文件选择器、ShareLink 的完整交互同样未走查。
- 未针对 iPad 单独适配（`TARGETED_DEVICE_FAMILY = 1`，仅竖屏）。

## 隐私

所有解析、测量与导出文件生成都在设备本地完成；App 不发起网络请求、不做账号或分析。
拍摄页会把你主动拍摄的照片、`manifest.json` 与 zip 保存在 App 沙盒，只有你通过系统分享面板
导出时才离开设备；不自动上传、不写系统相册、不请求照片库权限。面部追踪页不保存 ARKit 相机帧
或面部网格。导出的 JSON / Markdown / zip 由用户决定去向；报告包含文件名与头型尺寸，分享前
请自行确认接收方。
