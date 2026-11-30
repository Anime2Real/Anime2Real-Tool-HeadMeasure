# 照片重建、尺度与网格预清理（v0.2 预览）

- 版本：v0.2 预览
- 日期：2026-11-30
- 状态：预览功能；COLMAP 适配器 + 刚性标尺尺度工具 + 有限网格预清理（`prepare`）已实现，未做真人精度验证
- 开发契约：[`reconstruction-spec.md`](reconstruction-spec.md)
- 测量定义：[`measurement-spec.md`](measurement-spec.md)（唯一权威；本文不重复六项算法）

本文说明如何把按 [`capture-protocol.md`](capture-protocol.md) 拍摄的照片，经 COLMAP 重建为三角网格，再用已知长度的刚性标尺把**无尺度**网格缩放到毫米，可选地用 [`prepare.md`](prepare.md) 清理背景碎片与退化面，最后交给 v0.1 的 `measure` 输出报告。

> ⚠️ v0.2 预览只解决「照片 → 带尺度的网格 → 有限预清理」这一段。iOS「拍摄」页负责拍照片与导出 zip（见 [`ios-photo-capture-spec.md`](ios-photo-capture-spec.md)），但 iOS 端重建、自动标尺识别、自动 landmark、孔洞修复/重拓扑都**没有**包含；`prepare` 只移除不连通组件、退化面和重复顶点，不补洞、不重拓扑、不缩放/旋转/平移。重建网格通常有破洞、相连背景和噪声，测量置信度可能偏低；本流程不构成医疗、工业计量或头壳合身承诺。

## 1. 能做什么，不能做什么

| 能力 | v0.2 预览 |
|---|---|
| 拍摄归档检查/解包 | 读取 iOS 导出的 zip 或已解压会话目录，校验 `manifest.json`，安全解包并输出可直接交给 `reconstruct` 的 `images_dir`；只做校验与解包，不重建、不验证照片质量 |
| 照片集检查 | 递归统计 JPG/JPEG/PNG/TIF/TIFF/HEIC/HEIF；低于 24 张给 warning，正式运行未 `--force` 时拒绝重建 |
| COLMAP 重建 | 生成并执行 `feature_extractor` → matcher → `mapper` → `image_undistorter` → `patch_match_stereo` → `stereo_fusion` → mesher |
| 网格导出 | 从 `dense/meshed.ply` 导出 `.obj` / `.ply` / `.stl` |
| 尺度 | 用标尺两端 3D 坐标和已知长度，把网格整体缩放到 mm |
| 网格预清理 | 可选 `headmeasure prepare`：移除不连通的小组件/背景碎片、退化面和重复顶点；不改变坐标与尺度 |
| 后续测量 | 直接接 `headmeasure measure` 与现有 JSON / Markdown 报告 |
| 自动识别标尺 | ❌ 需用户在 MeshLab / CloudCompare / Blender 中读取两端坐标 |
| 孔洞修复/重拓扑 | ❌ `prepare` 不补洞、不重拓扑、不平滑；破洞和相连背景需自行在建模软件处理 |
| 自动 landmark | ❌ 仍需手动标注（v0.3） |
| COLMAP 版本探测 | ❌ 命令按 COLMAP 3.8+ 常用参数编写，版本差异由用户按报错调整 |
| 真人精度结论 | ❌ 只有合成数据测试；真人验证是 v0.4 |

## 2. 前置条件

### 2.1 Python 环境

仓库已提供 `.venv`（Python 3.12）。若尚未安装：

```bash
make setup
.venv/bin/python -m headmeasure --help
```

不使用 `make` 时见 README 的「快速开始」。

### 2.2 安装 COLMAP

COLMAP 是外部依赖，**不随本项目安装**。`headmeasure` 只负责拼命令、执行和导出网格。

| 系统 | 安装方式 |
|---|---|
| macOS | `brew install colmap` |
| Ubuntu / Debian | `sudo apt update && sudo apt install colmap` |
| Windows | 按 COLMAP 官方安装文档操作：<https://colmap.github.io/install.html>（官方也提供预编译包） |

安装后确认可执行文件在 `PATH` 中：

```bash
colmap -h
```

能打印帮助即可。`headmeasure` 默认调用 `PATH` 里的 `colmap`；若安装在非标准路径，可用 `--colmap-bin` 指定完整路径。

> GPU：`--no-gpu` 只关闭 SIFT 特征提取/匹配的 GPU（写 `--SiftExtraction.use_gpu 0` / `--SiftMatching.use_gpu 0`）。COLMAP 的稠密阶段 `patch_match_stereo` 在多数构建中依赖 CUDA；`--no-gpu` **不会**让稠密阶段变成纯 CPU。若稠密阶段报 CUDA 错误，请换用支持 CUDA 的 Linux 机器，或以你的 COLMAP 构建文档为准。

### 2.3 照片与标尺

完整要求以 [`capture-protocol.md`](capture-protocol.md) §2、§4、§5 为准。最低限度：

- **覆盖**：助手模式 36–48 张（推荐 44），转椅模式 44–80 张（推荐 80）；正面自拍 8–12 张不能替代全头，不能可靠得到头围/头宽/头高/头深。
- **头发**：薄紧身帽（≤ 1 mm），头发压平；耳朵、眉间、下巴、耳屏露出。不要厚帽、假发、盘发。
- **拍摄**：主摄 1×、锁定 AE/AF 与白平衡、关闭 HDR/人像/美颜/闪光灯；不裁剪、不旋转、不加滤镜；相邻照片重叠 ≥ 50%。
- **光线与背景**：均匀柔光，哑光纯色背景，无逆光、无镜子、无其他人。
- **标尺**：刚性、哑光、长度 ≥ 100 mm（建议 150–200 mm）；两端高对比度靶标，靶标中心距用卡尺量到 0.1 mm；放在头部同一深度平面附近（前后 ≤ 50 mm）；至少在 12 张照片、3 个拍摄方向中可见。

`reconstruct` 默认要求至少 24 张照片。这是**下限**，不是推荐值；低于采集协议的数量通常意味着覆盖不足。

支持的图片扩展名（大小写不敏感）：`.jpg`、`.jpeg`、`.png`、`.tif`、`.tiff`、`.heic`、`.heif`。COLMAP 自身对 HEIC 的支持取决于构建，**建议统一转成 JPEG** 再重建，避免部分照片被静默跳过。

## 3. 工作流总览

```text
iOS 导出 zip / 已解压会话目录（按 ios-photo-capture-spec.md）
        │
        │  capture inspect（只读校验 manifest）
        │  capture unpack（安全解包；不做重建或精度验证）
        ▼
images_dir（照片 + manifest.json）
        │
        │  按 capture-protocol.md 检查覆盖、光线与标尺
        ▼
headmeasure reconstruct
        │  COLMAP：特征 → 匹配 → 稀疏重建 → 去畸变 → 稠密 → 融合 → 网格
        ▼
无尺度网格（workspace/dense/meshed.ply → --out）
        │
        │  在 MeshLab / CloudCompare / Blender 中读取标尺两端 3D 坐标
        ▼
headmeasure scale --p1 --p2 --known-mm
        │
        ▼
毫米网格（--out）
        │
        │  可选：headmeasure prepare（去不连通碎片/退化面；不缩放）
        ▼
清理后的毫米网格
        │
        │  对齐坐标轴 + 手动标注 landmarks
        ▼
headmeasure measure → report.json / report.md
```

其中「读标尺坐标」「对齐坐标轴」「标注 landmarks」是人工步骤；`prepare` 是可选 CLI 步骤，v0.2 预览不自动补洞、重拓扑或判断合身。

## 4. 第一步：拍摄

按 [`capture-protocol.md`](capture-protocol.md) 执行，重点检查：

- [ ] 紧身帽薄而紧，头发没有从帽边或后颈露出；
- [ ] 耳朵、眉间、下巴、耳屏可见；
- [ ] 表情中性、闭口、眼睛自然睁开；
- [ ] 360° 覆盖，头顶、后脑、后颈都有照片；
- [ ] 标尺刚直、哑光、在头部同一深度平面，至少 12 张可见；
- [ ] 整组曝光/白平衡一致，照片未裁剪、未旋转、未美颜；
- [ ] 没有其他人、镜子、移动物体进入画面。

摄影测量依赖纹理。**纯色紧身帽可能纹理不足**，导致特征匹配失败；可在不改变头部轮廓的前提下换有细微织纹的薄帽，或用侧光让褶皱可见。不要为了纹理改用厚帽或假发，那会直接改变头围。

拍摄完成后：如果照片来自 iOS「拍摄」页，直接使用导出的 `<session-id>.zip` 进入下一节，不要手工解压或猜测目录层级；其他相机/扫描仪得到的照片目录可直接跳到第 6 节。

## 5. 第二步：iOS 导出 zip 的解包与校验（v0.2 预览）

如果照片来自 iOS「拍摄」页，拿到的是 `<session-id>.zip`。先运行 `capture inspect` 查看清单，再用 `capture unpack` 安全解包，得到可直接交给 `reconstruct` 的 `images_dir`。

`capture` 只做 **manifest 校验 + 安全解包**：不运行 COLMAP、不做重建、不做尺度换算，也不判断照片覆盖、清晰度、曝光或精度。拍摄质量与真人精度仍需按 [`capture-protocol.md`](capture-protocol.md) 自查，并在后续重建、尺度和测量中验证。

### 5.1 先 inspect，不解包

```bash
.venv/bin/python -m headmeasure capture inspect ~/Downloads/20261130-093000.zip
.venv/bin/python -m headmeasure capture inspect ~/Downloads/20261130-093000.zip \
  --json work/20261130-093000_capture.json
```

输出包含输入类型（zip / directory）、会话、模式、照片数、最低/推荐张数、设备型号与 warnings。`--json` 把同一份检查结果写成 JSON，便于留档或脚本处理。

输入也可以是已解压的会话目录：

```bash
.venv/bin/python -m headmeasure capture inspect photos/20261130-093000
```

zip 与目录使用同样的查找顺序：根目录 `manifest.json` → 唯一的 `Captures/*/manifest.json` → 无 manifest 的旧照片归档（warning，只统计支持的图片）。

`inspect` 不解包、不执行 COLMAP；除 `--json` 写出文件外不修改文件系统。路径不存在、既不是 zip 也不是目录、空输入、manifest 与照片不一致时返回非零并打印可读错误。

### 5.2 unpack，得到 images_dir

```bash
.venv/bin/python -m headmeasure capture unpack ~/Downloads/20261130-093000.zip \
  --out photos/20261130-093000
```

- `--out` 必填；对 zip 输入，目标目录已存在且非空时，未加 `--force` 会报错；`--force` 只覆盖同名文件，不删除目标目录里的其他文件。
- zip 内若保留 `Captures/<session-id>/`，解包后同样保留；命令会打印 `images_dir`、manifest 摘要与 warnings（例如 `photos/20261130-093000/Captures/20261130-093000`），`images_dir` 就是下一步 `reconstruct` 的 `IMAGES_DIR`。若 zip 根目录直接包含照片与 `manifest.json`，`images_dir` 就是 `--out` 本身。
- 已解压目录不需要再复制：`capture unpack <目录> --out <任意目录>` 直接使用该目录（或其下唯一的 `Captures/<session-id>/`）；CLI 仍要求传 `--out`，但其值被忽略。
- 解包只写入 manifest 与 manifest 列出的照片；没有 manifest 时只写入支持的图片。manifest 与照片集合不一致（缺文件或多出未列出的支持图片）会报错；其他非照片条目会被忽略并写 warning。

安全限制不满足时**报错**，而不是跳过或部分成功：

- 拒绝绝对路径、`..`、反斜杠、空路径和符号链接；
- 除目录条目外，只接受普通文件条目；
- 所有解包目标必须留在 `--out` 内；
- 单文件 ≤ 200 MiB、解压总量 ≤ 4 GiB、条目数 ≤ 5000。

解包后会再次核对 manifest 与文件存在/数量；不一致时返回非零。**成功解包不等于照片合格**：工具不检查模糊、失焦、覆盖、标尺可见性或隐私内容。

### 5.3 manifest 字段与常见错误

`manifest.json` 由 iOS「拍摄」页写入，字段定义见 [`ios-photo-capture-spec.md`](ios-photo-capture-spec.md) §4，`capture` 按 [`capture-archive-spec.md`](capture-archive-spec.md) §2 校验：

| 字段 | 类型 | 校验 |
|---|---|---|
| `schema_version` | string | 必须是 `"1.0"` |
| `app_version` | string | 必填 |
| `created_at` | string | 必填；UTC ISO 8601。解析失败只写 warning，不拒绝 |
| `mode` | string | `assistant` 或 `turntable` |
| `photo_count` | integer | ≥ 0，且必须等于 `files` 长度 |
| `min_required` | integer | > 0；该模式的拍摄下限 |
| `recommended` | integer | > 0；推荐张数 |
| `device_model` | string | 必填 |
| `notes` | string | 可选，默认空字符串；超过 200 字符写 warning，不拒绝 |
| `files` | string[] | 必填；纯文件名（不含 `/`、`\`、`..`）、扩展名受支持、不得重复，且必须在 zip/目录中真实存在 |

支持的图片扩展名：`.jpg`、`.jpeg`、`.png`、`.tif`、`.tiff`、`.heic`、`.heif`（大小写不敏感）。

报错（退出码非零）的典型情况：

- 必填字段缺失、`schema_version` 不是 `1.0`、`mode` 非法；
- `photo_count` 与 `files` 数量不一致、文件名重复，或出现绝对路径/`..`/反斜杠；
- manifest 列出的照片在 zip/目录中缺失，或存在 manifest 未列出的额外支持图片（`files` 与实际照片集合不一致）；
- zip 路径穿越、符号链接、非文件条目、超出大小/条目限制；
- `--out` 非空且没有 `--force`。

只写 warning、仍继续的情况：

- `created_at` 无法解析；
- `notes` 超过 200 字符；
- manifest 含未知字段（为未来版本保留）；
- zip/目录没有 manifest（旧的纯照片归档）：只统计支持的图片，不做 manifest 校验。

### 5.4 与 reconstruct 的衔接

```bash
.venv/bin/python -m headmeasure capture unpack ~/Downloads/20261130-093000.zip \
  --out photos/session

# images_dir 以上一步输出为准；下面按 zip 内保留 Captures/<session-id>/ 举例
.venv/bin/python -m headmeasure reconstruct \
  photos/session/Captures/20261130-093000 \
  --workspace work/20261130-093000_colmap \
  --out work/20261130-093000_raw.ply \
  --quality high --min-images 36
```

- `reconstruct` 本身不需要修改；它只接收照片目录。把 `capture unpack` 打印的 `images_dir` 原样传入即可。
- manifest 的 `min_required` **不会**自动传给 `reconstruct --min-images`。请按拍摄模式显式设置（助手模式至少 36，转椅模式至少 44）；`reconstruct` 默认的 24 张只是适配器下限，低于采集协议要求。
- 解包后仍建议先跑 `reconstruct --dry-run`，确认 `IMAGES_DIR`、照片数和命令参数。
- `capture unpack` 只校验归档结构与 manifest；照片是否覆盖头顶/后脑、标尺是否清晰、能否重建成功，都由后续步骤和人工检查决定，**不做精度验证**。

## 6. 第三步：COLMAP 重建

### 6.1 先 dry-run 看清命令

```bash
.venv/bin/python -m headmeasure reconstruct photos/head \
  --workspace work/head_colmap \
  --out work/head_raw.ply \
  --quality high \
  --dry-run
```

`--dry-run` 会按顺序打印 7 条 shell 引用后的 COLMAP 命令，退出码 0；它**不执行命令、不创建 workspace、也不检查 COLMAP 是否安装**。照片数低于阈值时仍会打印 warning。适合先确认路径、matcher、GPU 和 mesher 参数。

### 6.2 正式运行

```bash
.venv/bin/python -m headmeasure reconstruct photos/head \
  --workspace work/head_colmap \
  --out work/head_raw.ply \
  --matcher exhaustive \
  --quality high \
  --mesher poisson
```

也可以使用已安装的入口：

```bash
.venv/bin/headmeasure reconstruct photos/head \
  --workspace work/head_colmap --out work/head_raw.ply
```

正式运行会：

1. 检查 `colmap` 可执行；
2. 检查照片集；少于 `--min-images`（默认 24）且没有 `--force` 时报错；
3. 创建 `work/head_colmap/sparse`、`work/head_colmap/dense`；
4. 逐条执行命令；任一条非零退出即报错，错误中包含命令与退出码；
5. 检查 `dense/meshed.ply`，用 trimesh 加载并导出到 `--out`。

### 6.3 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--workspace` | 必填 | COLMAP 工作目录；包含稀疏/稠密结果与去畸变照片 |
| `--out` | 必填 | 导出网格路径；后缀决定格式（`.obj` / `.ply` / `.stl`），启动前检查 |
| `--engine` | `colmap` | 目前只有 `colmap` |
| `--colmap-bin` | `colmap` | COLMAP 可执行文件路径；非标准安装时使用 |
| `--matcher` | `exhaustive` | `exhaustive`（两两匹配）或 `sequential`（按文件名顺序） |
| `--quality` | `medium` | `low`=1000、`medium`=2000、`high`=3200 像素的最大边长 |
| `--camera-model` | `OPENCV` | COLMAP 相机模型；整组照片按**同一相机**处理（`single_camera 1`） |
| `--no-gpu` | 关闭 | 给 SIFT 提取/匹配写 `use_gpu 0`；不影响稠密阶段的 CUDA 依赖 |
| `--max-image-size` | 无 | 覆盖 `--quality` 的最大边长 |
| `--mesher` | `poisson` | `poisson` 或 `delaunay`；Poisson 通常更平滑，Delaunay 在部分构建中不可用 |
| `--min-images` | `24` | 低于该数量时的拒绝阈值 |
| `--force` | 关闭 | 照片不足时仍继续；不建议用于正式下单 |
| `--dry-run` | 关闭 | 只打印命令，不执行 |

选择建议：

- **matcher**：照片数不多（≤ 100）且顺序不可靠时用默认 `exhaustive`；照片多、文件名严格按绕头顺序排列时可用 `sequential`。顺序错乱会让 `sequential` 漏匹配。
- **quality**：先用 `medium` 跑通，再对最终版本用 `high`。`high` 更慢、更占内存。
- **camera model**：整组必须同机、同镜头、同焦距。混用手机/相机、1×/超广角、数码变焦会破坏 `single_camera` 假设，导致重建失败或畸变。
- **mesher**：优先 `poisson`；若你的 COLMAP 构建没有 `delaunay_mesher`，不要选 `delaunay`。

### 6.4 输出与 workspace

```text
work/head_colmap/
├── database.db            # COLMAP 特征/匹配数据库
├── sparse/
│   └── 0/                 # 相机、位姿、稀疏点云（cameras.bin / images.bin / points3D.bin）
└── dense/
    ├── images/            # 去畸变后的照片
    ├── fused.ply          # 稠密融合点云
    └── meshed.ply         # mesher 输出（重建成功标志）

work/head_raw.ply          # 导出的三角网格，仍是无尺度坐标
```

注意：

- workspace 可能达到数 GB，且 `dense/images` 是从原片生成的去畸变照片，**同样属于敏感数据**。
- 工具不会自动清理旧 workspace。重复重建请换新目录，或先手动删除旧结果；混用旧文件可能让 COLMAP 读到不一致的状态。
- 原始网格坐标没有物理单位，数值大小取决于 COLMAP 的任意尺度；下一步用标尺消除它。

### 6.5 时间与资源

耗时取决于照片数、分辨率、matcher、是否使用 GPU 和磁盘速度。特征提取和匹配通常是分钟级，稠密阶段可能是几十分钟到数小时。先 `--dry-run` 检查命令，再用 `--quality medium` 小规模试跑，确认流程和覆盖后再跑最终质量。

### 6.6 可选的网格预清理

COLMAP 的 `dense/meshed.ply` 和 `--out` 网格通常包含桌面、背景残留、悬浮碎片和退化面。若要在 landmark 标注前清理，可用 `headmeasure prepare`：

```bash
# 建议先完成第 7–8 节的标尺读点与 scale，再清理毫米网格
.venv/bin/python -m headmeasure prepare work/head_mm.obj \
  --out work/head_clean.obj --report work/prepare.json
```

如果还没缩放，也可以直接清理 `work/head_raw.ply`，但输出仍然没有物理尺度，后续仍需 `scale`。默认情况下，`prepare` 只会：

- 焊接重复顶点；
- 移除退化面/重复面；
- 按连通性拆分组件，丢弃面数 `< 100` 的组件并只保留面数最多的组件；
- 保持输入坐标、尺度和朝向不变。

它**不会**补洞、重拓扑、平滑、缩放、旋转、平移或判断合身；与头部连在一起的背景、肩颈或支架不会被删除。完整参数、JSON/Markdown 报告字段、组件处理与失败排查见 [`prepare.md`](prepare.md)。

> ⚠️ 默认 `--keep-largest` 可能把独立标尺当作小碎片删除。请先按第 7 节读取标尺两端坐标并完成 `scale`，再运行 `prepare`；如果必须先去背景再缩放，请先在原始网格记录 `p1` / `p2`（`prepare` 不移动顶点，坐标仍有效），或使用 `--no-keep-largest`（并把 `--min-component-faces` 降到标尺面数以下）保留标尺组件。若背景/桌面比头更大，最大组件可能是背景，务必用 `inspect` 或建模软件检查清理结果。

## 7. 第四步：读取标尺两端的 3D 坐标

打开 `--out` 导出的**同一个网格**，点击标尺两个靶标的中心，记录各自的 `X Y Z`。不要用另一份经过裁剪、重网格化或不同坐标系的副本。

### 7.1 MeshLab

1. `File > Import Mesh` 打开 `work/head_raw.ply`。
2. 选择工具栏的 **Get Info**（信息）工具，或使用 **Pick Points** 采点。
3. 点击标尺靶标中心；面板/弹窗显示该点的 `X`、`Y`、`Z`。
4. 分别记录两个靶标中心，顺序不限。

### 7.2 CloudCompare

1. 打开网格文件。
2. 选中网格，使用 **Point picking**（单点）或 **Point list picking**（多点列表）。
3. 点击两个靶标中心，列表显示每点的 `X`、`Y`、`Z`；可导出点列表备查。

### 7.3 Blender

1. `File > Import > Wavefront (.obj)`（或对应格式）导入网格。
2. 选中网格，`Tab` 进入编辑模式，点击靶标中心附近的顶点。
3. 按 `N` 打开侧栏，在 **Item > Vertex** 查看 `X`、`Y`、`Z`；两个点分别记录。

### 7.4 注意

- 点靶标**中心**，不是标尺边缘、刻度线或头发表面。
- 标尺在重建中弯曲、倾斜或离头太远，会让两点距离失真；这种误差不能靠缩放修正，只能重拍或换更刚直的标尺。
- 两点距离必须大于 0；顺序不影响结果。
- 记录的是网格文件的原始坐标。COLMAP 输出没有单位，下一步保持 `--unit mm` 的默认值即可。

## 8. 第五步：缩放

COLMAP 输出是**无尺度**的。`scale` 用标尺已知长度计算统一比例：

```text
factor = known_mm / ||p2 - p1||
```

示例（坐标是占位值，请替换为第 7 步实测）：

```bash
.venv/bin/python -m headmeasure scale work/head_raw.ply \
  --p1 0.128 0.442 0.031 \
  --p2 0.481 0.439 0.028 \
  --known-mm 150.0 \
  --out work/head_mm.obj
```

- `--p1` / `--p2`：标尺两端在**输入网格**中的 3D 坐标，各三个数。
- `--known-mm`：两靶标中心的真实距离，单位 mm；用卡尺实测，不要用标尺标称长度代替。
- `--out`：输出路径；后缀决定格式（`.obj` / `.ply` / `.stl`）。
- `--unit`：输入网格与 `--p1` / `--p2` 共同使用的单位，默认 `mm`；加载时网格和两个点都会乘同一换算系数。COLMAP 输出请保持默认 `mm`，并把建模软件里读到的原始坐标直接传入。若网格本身以 cm/m/in 存储，声明对应单位即可，但网格与两个点必须使用同一套文件坐标。
- 成功后会打印缩放因子。

`scale` 只做**等比缩放**，不旋转、不平移、不修改 landmarks。缩放后：

1. 重新打开输出网格，量同一对靶标中心，距离应等于 `--known-mm`（差异来自读点精度）。
2. 运行 `inspect` 检查整体尺寸：

   ```bash
   .venv/bin/python -m headmeasure inspect work/head_mm.obj
   ```

   若 `size_mm` 明显偏离真人头部量级（例如只有几十毫米或超过一米），多半是标尺点选错、单位重复换算或网格不是同一份。不要带着错误尺度继续标注。

3. 坐标轴仍未对齐。`+X` 应为受试者左侧、`+Y` 向上、`+Z` 面部朝向；在 Blender / MeshLab 中旋转对齐后再标注 landmarks。旋转是刚体变换，不会改变尺寸。

## 9. 第六步：landmarks 与测量

尺度正确、坐标轴对齐后，在缩放后的网格上标注 landmarks。必填点、可选点、坐标系与 JSON 格式见 [`measurement-spec.md`](measurement-spec.md) §1–2 和 [`schema/landmarks.schema.json`](../schema/landmarks.schema.json)。

- 先缩放、后标注；如果已经有在无尺度网格上标注的 landmarks，需要按同一 `factor` 缩放坐标，或重新标注。
- `left` / `right` 以受试者自身为准，不是观察者视角。
- 瞳孔点允许在眼球内、离表面数毫米；其余头面点应贴近表面。

运行测量：

```bash
.venv/bin/python -m headmeasure measure work/head_mm.obj \
  --landmarks work/head_landmarks.json \
  --json work/report.json \
  --md work/report.md
```

可先检查 landmark 到表面的距离：

```bash
.venv/bin/python -m headmeasure inspect work/head_mm.obj \
  --landmarks work/head_landmarks.json
```

报告中的 `method`、`confidence`、`warnings` 与 v0.1 完全一致；重建流程不会改变六项测量定义。

## 10. 限制与已知问题

### 10.1 没有尺度就没有毫米

摄影测量只能恢复相对形状。没有刚性标尺、标尺未在足够照片中清晰可见，或标尺弯曲时，输出不能用于下单。**不要**假设「成年人瞳距 = 63 mm」、用 A4 纸/硬币/照片里的软尺来缩放，也不要用已知头围反推尺度再用同一头围验证。

### 10.2 头发、帽子和轮廓

- 头发、厚帽、发网褶皱会被重建进轮廓，直接增大头围。
- 薄紧身帽也可能因为纹理不足导致匹配失败；这是「轮廓正确」和「特征足够」之间的取舍。
- 帽子滑动、耳朵被遮、头发从帽边露出，都需要补拍，而不是后期修网格。

### 10.3 网格质量

COLMAP/Poisson 输出常见问题：破洞（尤其头顶、后颈、耳后）、背景或肩膀残留、悬浮碎片、过度平滑、纹理拉伸。v0.2 预览的 `prepare` 只能移除**不连通**的小组件/碎片、退化面和重复顶点；与头相连的背景/肩颈、破洞、过度平滑和纹理拉伸仍需在 MeshLab / Blender / CloudCompare 中手动处理，并保留处理记录。`prepare` 不补洞、不重拓扑、不平滑，也不能保证水密。破洞会让头围无闭合环，报告会降置信度并写 warning。详见 [`prepare.md`](prepare.md)。

### 10.4 COLMAP 版本与参数差异

- 命令按 COLMAP 3.8+ 的常用参数编写，**不做版本探测**。
- 不同版本/构建可能重命名或移除选项（例如 SIFT 相关参数名、`delaunay_mesher` 是否存在）。报错时先运行 `colmap <子命令> -h` 查看该版本的实际参数，再手动调整命令。
- 稠密阶段依赖 CUDA 的构建在 macOS / 无 NVIDIA GPU 的机器上可能无法完成；`--no-gpu` 只影响 SIFT。
- HEIC 是否可读取决于 COLMAP 构建；统一转 JPEG 最稳。

### 10.5 精度

- 标尺校验目标见 [`capture-protocol.md`](capture-protocol.md) §4.4：误差 ≤ 0.5 mm 或相对误差 ≤ 0.2%（取较宽者）。这是**输入尺度**的目标，不是最终头围精度。
- 重建噪声、破洞、头发/帽子、landmark 标注误差会叠加到六项测量上。
- v0.1/v0.2 都没有真人精度结论；合成数据测试只覆盖测量算法，不覆盖摄影测量误差。不要宣称「达到 X mm 精度」或「与软尺一致」。

### 10.6 单相机假设

`reconstruct` 固定使用 `--ImageReader.single_camera 1`，即整组照片共享同一相机内参。混用设备、镜头、焦距或数码变焦会违反该假设；请按采集协议使用同一主摄、同一焦距拍摄。

## 11. 失败排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `capture inspect` 报 manifest 无效/照片不一致 | 必填字段缺失、`schema_version` 不是 `1.0`、`photo_count` 与 `files` 不符，或 zip/目录缺照片 | 重新从 iOS「拍摄」页导出完整 zip；不要手工改 manifest 或增删照片后继续 |
| `capture unpack` 报路径穿越、符号链接或超出大小限制 | 归档不是 App 正常导出的结构，或来源不可信 | 不要绕过安全限制；检查 zip 来源，重新导出 |
| `--out` 非空且未加 `--force` | 目标目录已有文件 | 换一个空目录；确认要覆盖同名文件时再加 `--force` |
| `colmap: command not found` / 找不到可执行文件 | 未安装或不在 `PATH` | 按 §2.2 安装；在终端确认 `colmap -h` 可用 |
| `feature_extractor` 找到 0 张图片 | 路径写错、扩展名不支持、HEIC 未被该构建支持 | 检查 `IMAGES_DIR`；把图片转成 JPEG；确认文件可读 |
| 照片数不足报错 | 少于 `--min-images`（默认 24） | 补拍；不要用 `--force` 掩盖覆盖不足 |
| `mapper` 报无法找到好的初始像对 / 重建失败 | 重叠不足、模糊、顺序错乱、纹理不足 | 补拍相邻角度；换 `--matcher exhaustive`；检查曝光与对焦 |
| `patch_match_stereo` 报 CUDA 错误 | 当前 COLMAP 构建无可用 CUDA | 换支持 CUDA 的机器；`--no-gpu` 不能解决稠密阶段 |
| 稠密结果为空 / `meshed.ply` 不存在 | 覆盖不足、纹理不足、融合失败、磁盘满 | 查看 `workspace/dense` 与命令输出；补拍；换 `poisson`；确认磁盘空间 |
| 导出的网格没有面 / 无法加载 | 融合或 mesher 输出异常 | 检查 `dense/meshed.ply` 是否有效；用 MeshLab 打开确认 |
| `prepare` 报所有组件低于阈值 | `--min-component-faces` 太高，或输入只剩小碎片 | 降低阈值；用 `inspect` 确认输入有面 |
| `prepare` 后没有头，或仍有大片背景 | 最大组件是背景，或背景与头连通 | 用 `--no-keep-largest` + 阈值，或先在建模软件中手工裁剪；`prepare` 不做语义分割 |
| `prepare` 后标尺消失，无法读点/缩放 | 独立标尺被当作小碎片删除 | 先 `scale` 再 `prepare`；或先在原始网格记录 `p1` / `p2`；或 `--no-keep-largest` 保留标尺 |
| 缩放因子异常大/小 | 标尺点选错、点到不同物体、单位重复换算 | 重新读两个靶标中心；保持默认 `--unit mm`；缩放后用 `inspect` 核对量级 |
| 缩放后标尺距离不等于已知长度 | 两点不是同一标尺、标尺弯曲、读点误差 | 重选靶标中心；换刚性标尺重拍 |
| 头围无闭合环 / 置信度低 | 破洞、后脑/头顶缺失、landmark 离表面远 | 修网格或补拍；按 warning 处理，不要忽略 |
| 头宽包含耳朵 | 未提供 euryon，耳上带扫到耳朵 | 标注 `left_euryon` / `right_euryon`；检查坐标轴与左右 |
| 所有尺寸等比例偏差 | 尺度错误（标尺弯曲、倾斜、点错） | 重新标定尺度，不要用后期缩放「修正」 |

命令失败时，错误信息会包含失败的命令与退出码。先单独复制该命令到终端重跑，通常能看到 COLMAP 的完整原因。

## 12. 隐私与数据处理

头部照片、重建网格、`prepare` 清理后的网格和 landmarks 属于生物特征相关数据，按 [`capture-protocol.md`](capture-protocol.md) §9 处理：

- **本地处理**：`headmeasure` 不联网、不登录、无分析埋点；COLMAP 也在本地运行。使用第三方 COLMAP 构建或其它软件前，确认其是否上传云端。
- **征得同意**：拍摄前说明用途、保存位置、分享对象和删除方式；未成年人需监护人同意。
- **最小化保存**：生成网格并确认可用后删除原始照片；订单完成后按约定删除原始网格、`prepare` 清理后的网格、workspace、`prepare` 报告和测量报告。`workspace/dense/images` 也是照片衍生物，不要遗漏。
- **分享前清理**：去除照片 EXIF/GPS；报告里的 `source` 路径可能包含用户名，对外发送前改为相对路径或占位符。
- **不要入库**：真人照片、视频、网格、landmarks、报告都不得提交到本仓库；示例和测试只用 `headmeasure.synthetic` 生成的合成数据。iOS 导出的 zip、`capture unpack` 解包目录和 `manifest.json` 同样包含照片与设备信息，按原始照片处理，不要入库或外传。
- **禁止用途**：未经本人同意，不得把数据用于训练、公开发布、身份识别或再识别。

## 13. 相关文档

| 文档 | 内容 |
|---|---|
| [`capture-protocol.md`](capture-protocol.md) | 拍摄模式、紧身帽、光线、照片数量、标尺与隐私 |
| [`ios-photo-capture-spec.md`](ios-photo-capture-spec.md) | iOS 拍摄页契约：模式与张数、会话目录、`manifest.json`、zip 导出、隐私 |
| [`capture-archive-spec.md`](capture-archive-spec.md) | `capture inspect` / `capture unpack` 开发契约：manifest 校验、安全解包、CLI 与错误 |
| [`reconstruction-spec.md`](reconstruction-spec.md) | `reconstruct` / `scale` 的开发契约、命令序列、参数与测试要求 |
| [`prepare.md`](prepare.md) | COLMAP 原始网格 → `prepare` 预清理 → landmark/测量：命令、参数、报告、组件/背景处理与限制 |
| [`prepare-spec.md`](prepare-spec.md) | `prepare` 的开发契约：配置、算法、报告字段、CLI 与测试要求 |
| [`measurement-spec.md`](measurement-spec.md) | 坐标系、landmarks、六项测量、置信度与报告格式（权威） |
| [`architecture.md`](architecture.md) | Python 模块边界、数据流与失败模式 |
| [`roadmap.md`](roadmap.md) | v0.2 范围、未完成项与后续版本 |
| [`validation.md`](validation.md) | 真人验证计划与验收标准（尚未执行） |
