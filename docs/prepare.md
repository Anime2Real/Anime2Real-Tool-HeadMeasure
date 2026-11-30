# 网格预清理（`headmeasure prepare`，v0.2 预览）

- 版本：v0.2 预览
- 日期：2026-11-30
- 状态：预览功能；只做几何清理，未做真人精度验证
- 开发契约：[`prepare-spec.md`](prepare-spec.md)
- 上游流程：[`reconstruction.md`](reconstruction.md)
- 测量定义：[`measurement-spec.md`](measurement-spec.md)（唯一权威）

`headmeasure prepare` 把 COLMAP、扫描仪或建模软件导出的原始三角网格做**最小化几何清理**：移除与主网格不连通的背景/碎片组件、退化面和重复顶点，输出一个更适合 landmark 标注与 `measure` 的网格。

它**不是**网格修复工具。COLMAP 网格常见的破洞、长条三角形、噪声、过度平滑和纹理拉伸不会因此消失；与头部连在一起的大片背景、肩颈或支架也不会被删除。

> ⚠️ v0.2 预览：`prepare` 不补洞、不重拓扑、不平滑、不缩放、不旋转、不平移、不做坐标轴对齐，也不判断头壳合身。清理后的网格仍可能不水密，`measure` 仍可能给出 warning 或较低置信度。

## 1. 能做什么，不能做什么

| 能力 | v0.2 预览 | 说明 |
|---|---|---|
| 移除不连通的小碎片 | ✅ | 按面数阈值过滤连通组件 |
| 只保留面数最多的组件 | ✅ | 默认 `--keep-largest` |
| 移除退化面/重复面 | ✅ | 零面积面、重复面等 |
| 焊接重复顶点 | ✅ | 让连通性与水密性判断更接近真实拓扑 |
| 移除语义上的「背景」 | ❌ | 只按连通性和面数，不理解画面内容 |
| 移除与头相连的背景/肩颈/支架 | ❌ | 它们属于同一个连通组件 |
| 自动判断哪个组件是头 | ❌ | 只选面数最多的组件 |
| 补洞/重拓扑/平滑 | ❌ | 需在 MeshLab / Blender / CloudCompare 中手动处理 |
| 缩放/旋转/平移/坐标轴对齐 | ❌ | 坐标原样保留 |
| 单位换算/写出 mm 尺度 | ❌ | COLMAP 网格仍需 `scale` 标定 |
| 自动标尺识别/landmark | ❌ | 仍需人工读点与标注 |
| 头壳合身判断 | ❌ | 只清理几何，不输出壳体尺寸或放量 |
| 真人精度结论 | ❌ | 只有合成数据测试 |

## 2. 前置条件

- 已按 README 的「快速开始」安装 `.venv` 与 `headmeasure`；`prepare` 只依赖 `numpy` / `trimesh`，**不需要 COLMAP**。
- 输入是三角网格，支持 `.obj`、`.ply`、`.stl`（`load_mesh` 支持的格式）。
- 输入可以来自：
  - `headmeasure reconstruct` 的 `--out` 网格；
  - 扫描仪或建模软件导出的 OBJ/PLY/STL；
  - 已经手工裁剪过、但仍含碎片或退化面的网格。
- COLMAP 原始网格**没有物理单位**；`prepare` 不会改变这一点。要得到毫米网格，仍需按 [`reconstruction.md`](reconstruction.md) §7–8 用刚性标尺运行 `scale`。
- `prepare` 不解释输入单位，也不做单位换算：顶点坐标数值原样保留。若文件实际使用 cm / m / in，请确保下游 `inspect` / `measure` 以同一套单位解释。

## 3. 推荐工作流

```text
reconstruct --out work/head_raw.ply（无尺度，含背景/碎片）
        │
        │  1. 按 reconstruction.md §7 在原始网格读取标尺两端坐标
        │  2. scale --p1 ... --p2 ... --known-mm ... --out work/head_mm.obj
        ▼
work/head_mm.obj（毫米，仍含背景/碎片）
        │
        │  prepare --out work/head_clean.obj --report work/prepare.json
        ▼
work/head_clean.obj（毫米，已清理组件/退化面）
        │
        │  在建模软件中对齐坐标轴，并标注 landmarks
        ▼
headmeasure measure → report.json / report.md
```

对应命令（坐标与长度是占位值，请替换为实测）：

```bash
# 1) 可选：先看原始网格的面数、bbox 与水密性
.venv/bin/python -m headmeasure inspect work/head_raw.ply

# 2) 先完成尺度（读点方法见 reconstruction.md §7）
.venv/bin/python -m headmeasure scale work/head_raw.ply \
  --p1 0.128 0.442 0.031 \
  --p2 0.481 0.439 0.028 \
  --known-mm 150.0 \
  --out work/head_mm.obj

# 3) 清理毫米网格；坐标与尺度保持不变
.venv/bin/python -m headmeasure prepare work/head_mm.obj \
  --out work/head_clean.obj \
  --report work/prepare.json

# 4) 检查清理结果，再标注 landmarks
.venv/bin/python -m headmeasure inspect work/head_clean.obj
```

### 3.1 与 `scale` 的先后顺序

`prepare` 不缩放、不旋转、不平移，只删除或焊接顶点和面，因此清理前后**同一位置的坐标数值不变**。这带来两种可行顺序：

| 顺序 | 做法 | 适用 | 注意 |
|---|---|---|---|
| 先 `scale`，再 `prepare`（推荐） | 在原始网格上读标尺两端并缩放，再清理毫米网格 | 标准 COLMAP 流程 | 可先在缩放后的网格上复核标尺距离；默认 `--keep-largest` 可能把独立标尺当作小碎片删除，所以先完成缩放 |
| 先 `prepare`，再 `scale` | 先在原始网格记录 `p1` / `p2`，清理后用同一坐标缩放 | 想先缩小网格、先去掉背景 | 标尺组件被删除后无法再从清理网格读点；必须保留原始网格或提前记录坐标 |
| 先 `prepare --no-keep-largest`，再读点/`scale` | 保留所有 ≥ 阈值的组件，包括独立标尺 | 标尺是独立组件且必须保留 | 阈值必须低于标尺面数；背景组件也可能被保留，清理效果变差，需要人工检查 |

如果标尺与头连在同一个组件中，`--keep-largest` 通常不会删除它；仍建议先 `scale`，便于在原始网格上复核标尺长度。

## 4. 命令与参数

### 4.1 基本命令

```bash
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --out work/head_clean.ply \
  --report work/prepare.json
```

也可以使用已安装的入口：

```bash
.venv/bin/headmeasure prepare work/head_raw.ply --out work/head_clean.ply
```

默认行为：

- 焊接重复顶点；
- 移除退化面/重复面；
- 按连通性拆分组件；
- 丢弃面数 `< 100` 的组件；
- 只保留面数最多的组件；
- 输出到 `--out`，后缀决定格式。

成功后会打印输入/输出面数、保留/移除组件数与输出路径。输入文件不会被原地修改；`--out` 不能与输入 `MESH` 相同，工具会拒绝原地覆盖。建议始终输出到新文件，并保留原始网格。

### 4.2 常用变体

```bash
# 保留所有 ≥ 500 面的组件（阈值必须低于要保留的标尺/部件面数）
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --no-keep-largest --min-component-faces 500 \
  --out work/head_clean.ply

# 只清理退化面/重复顶点，不做组件过滤
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --no-keep-largest --min-component-faces 1 \
  --out work/head_clean.ply

# 写出 Markdown 报告
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --out work/head_clean.ply --report work/prepare.md

# 仅用于排查：关闭退化面/顶点清理
.venv/bin/python -m headmeasure prepare work/head_raw.ply \
  --no-remove-degenerate --no-merge-vertices \
  --out work/head_debug.ply
```

关闭 `--merge-vertices` 会让重复顶点保留下来，可能让 `is_watertight` 误判为 false；关闭 `--remove-degenerate` 会保留零面积/重复面，可能影响后续测量。两者只建议用于对比排查。

### 4.3 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `MESH` | 必填 | 输入网格（`.obj` / `.ply` / `.stl`） |
| `--out` | 必填 | 输出网格；后缀决定格式（`.obj` / `.ply` / `.stl`） |
| `--keep-largest` | 开启 | 只保留面数最多的连通组件 |
| `--no-keep-largest` | — | 保留所有面数 ≥ `--min-component-faces` 的组件 |
| `--min-component-faces` | `100` | 丢弃面数低于该值的组件；必须是正整数 |
| `--no-remove-degenerate` | 关闭 | 保留退化面/重复面；默认会移除 |
| `--no-merge-vertices` | 关闭 | 不焊接重复顶点；默认会焊接 |
| `--report` | 无 | 写出统计报告；`.json` 为 JSON，`.md` 为 Markdown |

选择建议：

- **默认 `--keep-largest`**：适合「一个头 + 若干悬浮碎片」的干净扫描。若背景/桌面比头更大，最大组件可能是背景，默认会保留错对象；必须先 `inspect` 或打开模型确认。
- **`--no-keep-largest`**：适合标尺、支架或多个部件必须同时保留，或头因破洞裂成多个组件。它只按面数过滤，不会自动选出「头」。
- **`--min-component-faces`**：太低会留下噪声碎片，太高会误删标尺、耳朵附近的小扫描块或独立部件。先看报告中的组件面数，再调阈值。
- **输出格式**：需要保留顶点/面结构时优先 `.ply` 或 `.obj`；`.stl` 只有三角面，适合下游只做几何测量。

## 5. 报告字段

`--report report.json` 写出固定字段的 JSON：

```json
{
  "schema_version": "1.0",
  "input": {"vertices": 10000, "faces": 20000, "watertight": false},
  "output": {"vertices": 8000, "faces": 16000, "watertight": false},
  "components": {
    "total": 5,
    "kept": 1,
    "removed_small": 4,
    "removed_large": 0,
    "kept_face_counts": [16000],
    "removed_face_counts": [12, 8, 4, 2]
  },
  "config": {
    "keep_largest": true,
    "min_component_faces": 100,
    "remove_degenerate": true,
    "merge_vertices": true
  },
  "warnings": []
}
```

| 字段 | 含义 |
|---|---|
| `schema_version` | 固定为 `"1.0"` |
| `input` | 输入网格的顶点数、面数、`watertight`（布尔） |
| `output` | 输出网格的顶点数、面数、`watertight`（布尔） |
| `components.total` | 退化面清理后参与过滤的连通组件总数 |
| `components.kept` | 最终保留的组件数 |
| `components.removed_small` | 面数低于 `min_component_faces` 而被移除的组件数 |
| `components.removed_large` | 面数 ≥ 阈值、但因 `keep_largest=True` 不是最大组件而被移除的组件数 |
| `components.kept_face_counts` | 每个保留组件的面数 |
| `components.removed_face_counts` | 每个被移除组件的面数 |
| `config` | 本次运行的四项配置 |
| `warnings` | 字符串列表；例如 `keep_largest` 移除了其他 ≥ 阈值的组件 |

- 数值均为整数；`watertight` 为布尔。
- `--report report.md` 写出人读版 Markdown，包含输入/输出路径、输入/输出统计、组件过滤、warnings 和免责声明。
- 报告只描述本次清理，不证明网格适合测量，也不代表真人精度。

## 6. 组件与背景处理

`prepare` 的处理顺序：

1. 复制输入网格（不修改原文件）；
2. 若开启 `merge_vertices`，焊接重复顶点；
3. 若开启 `remove_degenerate`，移除退化面/重复面；清理后无面则报错；
4. 按共享边的连通性拆分组件（不要求组件水密）；
5. 丢弃面数 `< min_component_faces` 的组件；
6. `keep_largest=True` 时只保留面数最大的组件，其余组件被移除；其中 ≥ 阈值的组件会在 `warnings` 中记录；`keep_largest=False` 时保留所有过滤后的组件；
7. 合并保留组件为一个网格；CLI 再按 `--out` 后缀导出。

常见场景：

| 原始网格 | 默认 `--keep-largest` 的结果 | 建议 |
|---|---|---|
| 头 + 悬浮小碎片 | 保留头，移除小碎片 | 通常可直接用；检查耳朵、后脑有没有独立小块被误删 |
| 头 + 独立标尺 + 桌面碎片 | 保留头；标尺和桌面碎片可能被删除 | 先 `scale` 或先在原始网格记录标尺两端坐标 |
| 头与肩颈/支架/背景连成一片 | 只有一个组件，什么都不删 | `prepare` 无法按语义去背景；在 MeshLab / Blender 中手工裁剪 |
| 桌面/背景比头更大 | 可能保留背景、删除头 | 立即停止；用 `--no-keep-largest` + 阈值，或先手工裁剪 |
| 头因破洞/扫描缺口裂成多个组件 | 只保留最大的那块，其他块被删除 | 用 `--no-keep-largest` 保留所有 ≥ 阈值的块并检查；补洞仍需手工 |
| 所有组件都低于阈值 | 报错，不输出 | 降低 `--min-component-faces`，或检查输入是否为空/全是退化面 |
| 只有一个组件且 ≥ 阈值 | 原样返回（仅做退化面/顶点清理） | 组件过滤不会改变几何；检查 `output.watertight` |

`watertight` 只是 trimesh 的拓扑判断。移除碎片后它可能从 false 变成 true，也可能仍为 false；`prepare` **不会**为了水密而补洞。

## 7. 与 `inspect`、`scale`、landmarks、`measure` 的衔接

- **`inspect`**：清理前后都建议运行。清理后重点看 `faces`、`vertices`、`bounds_min_mm` / `bounds_max_mm`、`size_mm`、`watertight`，确认没有把头部组件删掉、尺度量级没有变化。
- **`scale`**：`prepare` 不缩放、不旋转、不平移，清理前后同一位置的坐标数值一致；在原始网格上读到的标尺两端坐标仍可用于清理后的网格。COLMAP 原始网格仍是无尺度的，`prepare` 不会补上单位。
- **landmarks**：应在清理后的网格上标注，或至少核对原 landmarks 是否落在保留下来的表面上。landmarks JSON 存的是三维坐标，不是顶点索引；删除组件不会移动坐标，但被删除的局部表面会让点悬空。
- **`measure`**：测量定义、`method`、置信度和报告字段不变。`prepare` 可能通过移除碎片改善拓扑，但不保证水密；头围无闭合环、landmark 离表面过远等 warning 仍可能出现。
- **留档**：建议把 `prepare.json` / `prepare.md` 与测量报告一起保存，记录清理了哪些组件、用了什么阈值，便于复现和排查。

## 8. 限制

- **不补洞**：破洞（尤其头顶、后颈、耳后）原样保留；头围仍可能无闭合环。
- **不重拓扑**：面数、三角形形状、非流形、自交和法线方向都不会被修复。
- **不平滑/不降噪**：扫描噪声、Poisson 过度平滑和纹理拉伸仍在。
- **不缩放/不旋转/不平移**：输出与输入同一坐标系、同一数值尺度；不做坐标轴对齐。COLMAP 网格仍需 `scale`，`+X/+Y/+Z` 仍需在建模软件中旋转对齐。
- **不做语义背景分割**：只按连通组件和面数过滤；与头相连的背景不会被移除，最大组件也不一定是头。
- **不判断合身**：不输出头壳内衬、放量、开合结构或佩戴间隙；清理后的尺寸仍只是头部几何测量。
- **不保证可测量**：输出可能仍不水密、仍有破洞或噪声；`measure` 可能报错、写 warning 或降低置信度。
- **不自动识别标尺/landmark**：标尺两端坐标和 8 + 2 个 landmark 仍需人工处理。
- **不做真人精度验证**：合成数据测试只覆盖清理逻辑与 CLI，不代表真人扫描效果。

## 9. 隐私与数据处理

原始网格、清理后的网格、`prepare` 报告和 landmarks 都属于生物特征相关数据，按 [`capture-protocol.md`](capture-protocol.md) §9 处理：

- **本地处理**：`prepare` 不联网、不登录、无分析埋点；不会上传网格或报告。
- **同样敏感**：清理后的网格仍是头部几何，不能因为「已去背景」就当作匿名数据；原始网格和清理网格都要按同一保留期限管理。
- **最小化保存**：确认测量完成后，按约定删除原始网格、清理网格、`prepare` 报告、landmarks、COLMAP workspace 和测量报告。
- **分享前清理**：终端输出、文件名和 Markdown 报告可能包含用户名或本地路径；对外发送日志、报告或截图前改为相对路径或占位符。JSON 报告只含统计字段，不含路径。
- **不要入库**：真人网格、`prepare` 报告、landmarks 和测量报告都不得提交到本仓库；测试和示例只用 `headmeasure.synthetic` 生成的合成数据。
- **禁止用途**：未经本人同意，不得把数据用于训练、公开发布、身份识别或再识别。

## 10. 失败排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 报错「所有组件低于阈值」/没有组件可保留 | `--min-component-faces` 太高，或输入只有极小碎片 | 降低阈值；用 `inspect` 确认输入有面；检查是否加载了错误文件 |
| 输出没有头，只剩背景/桌面 | 背景是面数最多的组件，`--keep-largest` 选错 | 用 `--no-keep-largest` + 合适阈值，或先在建模软件中手工裁剪背景 |
| 输出仍有大片背景/肩颈/支架 | 它们与头连通，属于同一组件 | `prepare` 不做语义分割；手工裁剪或重新扫描 |
| 标尺不见了，无法再读点/缩放 | 独立标尺被当作小碎片删除 | 先 `scale`；或先在原始网格记录 `p1`/`p2`；或 `--no-keep-largest` 并把阈值降到标尺面数以下 |
| 耳朵、后脑或某个部件缺失 | 该部分与主头不连通，被当作组件删除 | 降低阈值、用 `--no-keep-largest` 保留所有块，或手工补洞/合并 |
| 输出面数比预期少很多 | 顶点焊接、退化面移除或组件过滤 | 看 `prepare.json` 的 `input` / `output` / `components`；确认阈值是否过高 |
| 输出仍不水密，`measure` 置信度低 | `prepare` 不补洞 | 手工补洞或接受 warning；不要忽略低置信度 |
| 输出格式报错 | `--out` 后缀不是 `.obj` / `.ply` / `.stl` | 改用受支持的后缀 |
| 输入报错为空/无面 | 文件没有三角面、全是退化面或加载失败 | 用 MeshLab / Blender 打开确认；换一份有效网格 |
| 输入含 NaN/Inf 或越界面索引 | 网格损坏或导出异常 | 在建模软件中检查/重新导出；`prepare` 不会猜测修复 |
| `--out` 与输入 `MESH` 相同 | 工具拒绝原地修改 | 改用新的输出文件名；原始网格保留 |

## 11. 相关文档

| 文档 | 内容 |
|---|---|
| [`prepare-spec.md`](prepare-spec.md) | `prepare` 的开发契约：配置、算法、报告字段、CLI 与测试要求 |
| [`reconstruction.md`](reconstruction.md) | iOS zip → COLMAP → 尺度 → landmarks → 测量完整流程 |
| [`measurement-spec.md`](measurement-spec.md) | 坐标系、landmarks、六项测量、置信度与报告格式（权威） |
| [`architecture.md`](architecture.md) | Python 模块边界、公共 API、数据流与失败模式 |
| [`roadmap.md`](roadmap.md) | v0.2 范围、网格预清理进度与未完成项 |
| [`capture-protocol.md`](capture-protocol.md) | 拍摄、标尺、隐私与数据处理要求 |
