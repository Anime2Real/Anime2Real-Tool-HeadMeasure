# 拍摄归档规格（v0.2 预览）

本文档是 `headmeasure capture inspect` / `headmeasure capture unpack` 的开发契约。目标：读取 iOS「拍摄」页导出的 zip（或已解压目录），校验 `manifest.json`，安全解包，输出可供 `headmeasure reconstruct` 使用的照片目录。

## 1. 输入形态

支持：

1. **iOS 导出的 zip**：`<session-id>.zip`，内部为 `Captures/<session-id>/photo_*.jpg` + `Captures/<session-id>/manifest.json`。
2. **已解压的会话目录**：`<session-id>/`，含 `manifest.json` 与照片。
3. **无 manifest 的旧照片目录/zip**：允许继续，但写 warning；只统计支持的图片，不做 manifest 校验。

## 2. manifest 契约

字段与 `docs/ios-photo-capture-spec.md` §4 一致：

```json
{
  "schema_version": "1.0",
  "app_version": "0.1.0",
  "created_at": "2026-11-30T09:30:00Z",
  "mode": "assistant",
  "photo_count": 44,
  "min_required": 36,
  "recommended": 44,
  "device_model": "iPhone17,1",
  "notes": "",
  "files": ["photo_0001.jpg", "photo_0002.jpg"]
}
```

校验：

- 必填字段齐全；`schema_version == "1.0"`。
- `mode` ∈ `assistant` / `turntable`。
- `photo_count`、`min_required`、`recommended` 为正整数（`photo_count` 可为 0，但导出应至少达到最低张数）。
- `files` 为字符串数组；每项必须是**纯文件名**，不含 `/`、`\`、`..`、绝对路径；扩展名在支持的图片集合内；不得重复。
- `photo_count == len(files)`；否则报错。
- `notes` 为字符串；> 200 字符时写 warning（不拒绝）。
- `created_at` 解析失败时写 warning（不拒绝）。
- 未知字段允许，写 warning；不因未来新增字段失败。

## 3. `inspect_capture(path)`

返回 `CaptureInspection`：

- `source`: 输入路径。
- `kind`: `"zip"` / `"directory"`。
- `manifest`: `CaptureManifest | None`。
- `session_prefix`: zip 内或目录内的会话相对路径（如 `Captures/20261130-093000`），无 manifest 时可为 `""`。
- `image_count`: 照片数。
- `warnings`: 字符串列表。

行为：

- 目录：优先找 `manifest.json`；没有则找唯一的 `Captures/*/manifest.json`；仍没有则视为旧照片目录。
- zip：不解包，直接读 zip 目录；优先找 `manifest.json` 或唯一的 `Captures/*/manifest.json`；没有则统计支持的图片。
- 不存在、不是目录/zip、空输入 → 抛 `CaptureError`。
- manifest 中 `files` 与实际 zip/目录不一致 → 抛 `CaptureError`。

## 4. `unpack_capture(path, destination, force=False)`

返回 `CaptureBundle`：

- `root`: 解包/选中的目录。
- `images_dir`: 含照片的目录（`root/session_prefix` 或 `root`）。
- `manifest`: `CaptureManifest | None`。
- `warnings`。

行为：

- 目录：不复制，直接返回该目录；`destination` 忽略（或要求等于目录？保持简单：忽略）。
- zip：安全解包到 `destination`。
  - `destination` 已存在且非空：未 `force` 时报错；`force` 时允许覆盖同名文件，但不删除其他文件（或要求空目录；明确为“允许覆盖同名文件”）。
  - 只解包 manifest 与 manifest 列出的照片；无 manifest 时只解包支持的图片。忽略其他条目并写 warning。
  - 保留 zip 内相对路径；`images_dir = destination/session_prefix`。
- 安全规则（必须全部满足）：
  - 拒绝绝对路径、`..`、空路径、反斜杠；
  - 拒绝符号链接（`external_attr` 的 file type 为 symlink）；
  - 拒绝目录条目以外的非文件条目；
  - 解包目标必须在 `destination` 内；
  - 单文件与总解压大小上限：单文件 ≤ 200 MiB，总计 ≤ 4 GiB，条目 ≤ 5000；超限报错。
- 解包后再次校验 manifest 与文件存在/数量；失败抛 `CaptureError`。

## 5. CLI

```bash
headmeasure capture inspect PATH [--json PATH]
headmeasure capture unpack PATH --out DIR [--force]
```

- `capture inspect`：打印 kind、session、mode、photo_count、min/recommended、device、warnings；`--json` 写 JSON。
- `capture unpack`：打印 `images_dir`、manifest 摘要与 warnings；退出码 0。
- 错误：不存在、manifest 无效、缺文件、zip 路径穿越/符号链接、目标非空且未 `--force`，均返回非零并打印可读错误。
- `--out` 必填；`--force` 允许覆盖同名文件。

## 6. 与 reconstruct 的衔接

```bash
headmeasure capture unpack ~/Downloads/20261130-093000.zip --out photos/session
headmeasure reconstruct photos/session/Captures/20261130-093000 \
  --workspace work/head_colmap --out work/head_raw.ply
```

`reconstruct` 本身不改；`capture unpack` 输出的 `images_dir` 直接作为其 `IMAGES_DIR`。manifest 的 `min_required` 不自动传给 `reconstruct --min-images`；用户应使用至少该值（或在文档中说明）。

## 7. 测试要求

- zip + manifest（根目录 / `Captures/<id>/`）：inspect 正确；unpack 后照片、manifest、`images_dir` 正确。
- 目录 + manifest：inspect/unpack 正确。
- 无 manifest 的 zip/目录：warning，仍可用。
- manifest 字段缺失、schema 版本错误、mode 非法、photo_count 与 files 不一致、重复文件名、绝对路径/`..`/反斜杠、未知扩展名：报错或 warning 按 §2。
- zip 路径穿越、绝对路径、反斜杠、符号链接、超限：报错。
- 目标目录非空且未 `--force`：报错；`--force` 成功。
- CLI inspect/unpack smoke；`--json` 输出可解析。
