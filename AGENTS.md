# AGENTS.md

本文件面向在本仓库工作的 AI 编码代理。`Anime2Real-Tool-HeadMeasure` 是 kigurumi 头壳定制的头部尺寸测量工具，包含 Python 参考实现与 iOS App，两端共享同一套 JSON 契约。v0.2 预览新增 iOS「拍摄」页（照片 + `manifest.json` + zip 导出）、拍摄归档校验/解包（`capture inspect/unpack`）、COLMAP 照片重建适配器（`reconstruct`）、刚性标尺尺度工具（`scale`）与网格预清理（`prepare`），详见 `docs/ios-photo-capture-spec.md`、`docs/capture-archive-spec.md`、`docs/reconstruction-spec.md`、`docs/reconstruction.md`、`docs/prepare-spec.md` 与 `docs/prepare.md`。

## 项目命令

```bash
make setup      # uv venv .venv --python 3.12 + uv pip install --python .venv/bin/python -e '.[dev]'
make test       # .venv/bin/python -m pytest
make demo       # 生成合成头示例与报告到 examples/
make ios-build  # 仅 macOS + Xcode
```

不使用 make 时：

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e '.[dev]'
.venv/bin/python -m pytest
.venv/bin/python -m headmeasure --help
.venv/bin/python -m headmeasure capture --help
.venv/bin/python -m headmeasure capture inspect --help
.venv/bin/python -m headmeasure capture unpack --help
.venv/bin/python -m headmeasure reconstruct --help
.venv/bin/python -m headmeasure prepare --help
.venv/bin/python -m headmeasure scale --help
```

- Python 要求 `>=3.10`（见 `pyproject.toml`），CI 固定 3.12；不要使用 3.11+ 才有的语法。
- CI 配置在 `.github/workflows/ci.yml`：ubuntu-latest、Python 3.12、`uv pip install --python .venv/bin/python -e '.[dev]'`、pytest。
- 不新增运行时依赖，除非任务明确需要；新增时写入 `pyproject.toml` 并说明原因。
- 提交前至少运行 `.venv/bin/python -m pytest`；失败、跳过或未执行都不能算通过。
- 本机不要求安装 COLMAP；reconstruct 的测试与验证必须能在没有 COLMAP 的环境通过，使用 `--dry-run`、缺失二进制和假二进制路径，不要安装系统包。

## 目录边界

| 路径 | 职责 | 约束 |
|---|---|---|
| `docs/measurement-spec.md` | 测量定义唯一来源 | 未经明确要求不得修改；修改须同步两端实现、schema 与测试 |
| `docs/capture-archive-spec.md` | `capture inspect` / `capture unpack` 开发契约（v0.2 预览） | 未经明确要求不得修改；改动须同步实现、CLI、测试与用户文档 |
| `docs/reconstruction-spec.md` | `reconstruct` / `scale` 开发契约（v0.2 预览） | 未经明确要求不得修改；改动须同步 CLI、模块、测试与 `docs/reconstruction.md` |
| `docs/reconstruction.md` | 拍摄归档 → 照片 → COLMAP → 尺度 → 测量用户指南 | 与实现和 spec 同步；不写未验证的精度结论 |
| `docs/prepare-spec.md` | `prepare` 网格预清理开发契约（v0.2 预览） | 未经明确要求不得修改；改动须同步 CLI、模块、测试与 `docs/prepare.md` |
| `docs/prepare.md` | COLMAP/扫描仪原始网格 → `prepare` → landmark/测量用户指南 | 与实现和 spec 同步；说明组件/背景处理、限制与隐私 |
| `docs/architecture.md` | 模块边界与公共 API | 不要擅自改变公共 API 或目录结构 |
| `schema/*.schema.json` | landmarks / report JSON 契约 | 字段只能追加，不能重命名；两端实现必须一致 |
| `src/headmeasure/` | Python 参考实现（io / landmarks / measurements / report / cli / synthetic / capture / reconstruct / prepare / scale） | 保持 `headmeasure` 公共 API 稳定 |
| `src/headmeasure/capture.py` | iOS 拍摄归档校验与安全解包 | 只读 inspect / 安全 unpack；不运行 COLMAP、不做重建/尺度/测量；不信任 zip 路径 |
| `src/headmeasure/reconstruct.py` | COLMAP 适配器 | 导入时不得要求 COLMAP；dry-run 不建目录、不执行；测试用假二进制 |
| `src/headmeasure/prepare.py` | 网格预清理（组件/退化面/重复顶点） | 只做最小化几何清理；不补洞、不重拓扑、不平滑、不缩放/旋转/平移；保持坐标与尺度 |
| `src/headmeasure/scale.py` | 刚性标尺尺度工具 | 只做等比缩放；不改测量定义 |
| `tests/` | pytest 测试 | 只用合成数据；不要为通过而删除或放宽测试；capture 测试只用合成 zip/目录，reconstruct 测试不得依赖本机 COLMAP，prepare 测试只用合成网格 |
| `ios/` | SwiftUI + ARKit / AVFoundation App | 与 Python 共用契约；只能在 macOS 构建 |
| `ios/HeadMeasure/Capture/` | iOS 拍摄页（`PhotoCaptureView` / `PhotoCaptureModel` / `PhotoCaptureSession` / `PhotoCamera`）与 ARKit 面部追踪 | 只拍照与打包；不在端上重建/上传；拍摄的照片不得入库 |
| `examples/` | `make demo` 生成的示例 | 生成物，不要放真人数据 |
| `tools/` | 辅助脚本 | 不影响运行时公共 API |
| `.github/workflows/ci.yml` | CI | 保持 ubuntu + Python 3.12 的安装与 pytest 流程 |
| `LICENSE` / `LICENSE-DOCS` / `NOTICE` / `COMMERCIAL.md` / `ASSETS.md` | 授权与第三方声明 | 不要改许可文本或移除声明 |

## 拍摄归档、重建、尺度与网格预清理（v0.2 预览）

- `docs/ios-photo-capture-spec.md` 是 iOS 拍摄页的唯一开发契约。拍摄页只拍照、写 `manifest.json`、导出 zip；不做端上重建/上传，不写系统相册，不请求照片库权限。
- `docs/capture-archive-spec.md` 是 `capture inspect` / `capture unpack` 的唯一开发契约；用户指南见 `docs/reconstruction.md` §5 与 `ios/README.md`。
- `capture inspect` 只读，不解包、不跑 COLMAP；`capture unpack` 只校验 manifest 并安全解包，不做重建、尺度或精度验证。不要把解包成功说成照片合格或重建成功。
- zip 条目不可信：拒绝绝对路径、`..`、反斜杠、符号链接、非文件条目与超限（单文件 ≤ 200 MiB、总计 ≤ 4 GiB、条目 ≤ 5000）；`--force` 只覆盖同名文件，不删除其他文件。
- `capture unpack` 输出的 `images_dir` 直接作为 `reconstruct` 的 `IMAGES_DIR`；manifest 的 `min_required` 不自动传给 `reconstruct --min-images`，文档中应按模式（助手 36 / 转椅 44）提示。
- `docs/reconstruction-spec.md` 是 `reconstruct` / `scale` 的唯一开发契约；用户指南是 `docs/reconstruction.md`。
- COLMAP 是外部依赖，不安装、不随包分发；测试与 CI 不得要求本机 COLMAP，用 `--dry-run`、缺失二进制、假二进制路径覆盖。
- `reconstruct --dry-run` 只打印 shell 引用后的命令，不创建 workspace、不检查二进制；正式执行才检查照片数与可执行文件。
- 照片集默认 `min_images=24`；不足时产生 warning，未 `force` 时拒绝。不要用 `--force` 掩盖覆盖不足。
- `scale` 只做等比缩放：`factor = known_mm / ||p2 - p1||`；不做旋转、平移、landmark 缩放或自动标尺识别。
- `docs/prepare-spec.md` 是 `prepare` 的唯一开发契约；用户指南是 `docs/prepare.md`。
- `prepare` 只做最小化几何清理：按连通组件/面数过滤、移除退化面/重复面、焊接重复顶点；默认 `keep_largest=True` 只保留最大组件。不补洞、不重拓扑、不平滑、不缩放/旋转/平移、不做语义去背景、不判断合身。
- `--keep-largest` 可能把独立标尺当作小碎片删除，也可能在背景更大时保留错对象；文档必须提示先 `scale`/记录标尺坐标，并用 `inspect` 或建模软件检查输出。
- `prepare` 保持输入坐标与尺度；COLMAP 原始网格仍无物理单位，`prepare` 不能替代 `scale`。
- 不做 COLMAP 版本探测、孔洞修复/重拓扑、语义去背景或自动 landmark；`prepare` 只做有限的组件/退化面清理，不要把这些扩展能力说成已实现。
- 六项测量定义、`method`、置信度和报告字段仍以 `docs/measurement-spec.md` 为准，重建流程不得修改。

## 测量契约（不可随意改）

v0.1 固定六项测量：`head_circumference`、`head_width`、`head_height`、`eye_height`、`ipd`、`head_depth`。

- 不得自行修改测量定义、算法、单位、坐标系、`method` 字符串、置信度规则、输出字段名或精度。
- 确需调整时，先改 `docs/measurement-spec.md`，再同步 `schema/`、Python、iOS 与测试；报告 schema 只能追加字段。
- 输出单位为 mm，数值保留 0.1 mm；置信度保留 2 位小数并裁剪到 `[0, 1]`；`generated_at` 用 UTC ISO 8601。
- 失败与警告行为按规格执行：缺少必填 landmark、空网格、头宽搜索带为空必须报错；头围无闭合环、landmark 离表面过远要写 warning 并降低置信度。
- v0.1 是几何参考实现，未经真人精度验证；不得宣称与软尺一致或构成医疗/工业测量结论。

## 数据与隐私

禁止提交真人照片、视频、面部/头部扫描网格（含 `prepare` 清理后的网格）、ARKit 采集数据、真人 landmarks、`prepare` 报告、测量报告或其他可识别个人身份的信息。iOS 导出的 zip、`capture unpack` 解包目录与 `manifest.json` 同样包含照片和设备信息，按原始照片处理。测试和示例只用 `headmeasure.synthetic` 生成的合成数据或明确授权并匿名化的数据；报告中的 `source` 路径可能含用户名，对外粘贴前要清理。COLMAP workspace（含 `dense/images` 去畸变照片）与 `prepare` 的输入/输出网格同样属于敏感数据，不要提交或外传。

## 授权

代码使用 PolyForm Noncommercial 1.0.0，文档使用 CC BY-NC-SA 4.0，商业使用需 Anime2Real 书面许可（见 `COMMERCIAL.md`）。贡献需要签署 CLA（见 `CONTRIBUTING.md`）。不要移除版权声明、`NOTICE` 或第三方许可文本，也不要引入无权提交的第三方素材。

## 修改与验证

- 动手前先读 `docs/measurement-spec.md`、`docs/architecture.md`、相关 schema 与测试；拍摄归档改动还要读 `docs/capture-archive-spec.md`，重建/尺度改动还要读 `docs/reconstruction-spec.md`，网格预清理改动还要读 `docs/prepare-spec.md`。
- 只改与任务相关的路径，保持最小改动，不顺手重构无关代码。
- 行为变更要补测试；除 pytest 外，按真实场景运行 CLI（如 `python -m headmeasure demo`）验证输出。拍摄归档改动要用合成 zip/目录跑 `capture inspect` 与 `capture unpack`，覆盖路径穿越、符号链接、超限与非空目标等错误；重建/尺度改动还要跑 `reconstruct --dry-run` 和合成网格的 `scale` smoke；网格预清理改动要用合成网格跑 `prepare`，覆盖组件过滤、输出重载与 JSON/Markdown 报告；没有 COLMAP 时用缺失二进制/假二进制覆盖，不要跳过。
- 完成后检查 diff，确认没有无关或意外变更，并报告改了哪些文件、运行了哪些命令、结果如何。
