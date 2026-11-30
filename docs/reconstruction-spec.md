# 重建与尺度工具规格（v0.2 预览）

本文档是 `headmeasure reconstruct` / `headmeasure scale` 的开发契约。用户指南见 `docs/reconstruction.md`。

## 1. 目标与边界

把按 `docs/capture-protocol.md` 拍摄的照片集，经 COLMAP 重建为三角网格，再用已知长度的刚性标尺把无尺度网格缩放到 mm。v0.2 预览只做 COLMAP 适配器与尺度工具；iOS 照片采集见 [`ios-photo-capture-spec.md`](ios-photo-capture-spec.md)，不包含 iOS 端重建、自动 landmark、网格修复或真人精度结论。

## 2. 照片集检查

`inspect_photo_set(images_dir, min_images=24)`：

- 递归收集扩展名 `.jpg`、`.jpeg`、`.png`、`.tif`、`.tiff`、`.heic`、`.heif` 的文件；大小写不敏感。
- 空目录/无图片：抛 `ReconstructionError`。
- 图片数 `< min_images`：返回 `warnings`，不直接报错；`run_colmap` 在未 `force=True` 时拒绝。
- 返回 `PhotoSetSummary(directory, image_count, extensions, warnings)`。

## 3. COLMAP 命令序列

`build_colmap_commands(images_dir, workspace, config)` 返回按顺序执行的 argv 列表：

```text
colmap feature_extractor
colmap <exhaustive_matcher|sequential_matcher>
colmap mapper
colmap image_undistorter
colmap patch_match_stereo
colmap stereo_fusion
colmap <poisson_mesher|delaunay_mesher>
```

关键参数：

- `feature_extractor`：`--ImageReader.camera_model <config.camera_model>`、`--ImageReader.single_camera 1`、`--SiftExtraction.use_gpu 0|1`。
- matcher：`--SiftMatching.use_gpu 0|1`。
- `mapper`：`--output_path <workspace>/sparse`。
- `image_undistorter`：`--input_path <workspace>/sparse/0`、`--output_path <workspace>/dense`、`--output_type COLMAP`、`--max_image_size <quality size or explicit>`。
- `patch_match_stereo`：`--workspace_path dense`、`--workspace_format COLMAP`、`--PatchMatchStereo.geom_consistency true`。
- `stereo_fusion`：`--workspace_path dense`、`--workspace_format COLMAP`、`--input_type geometric`、`--output_path dense/fused.ply`。
- mesher：输入 `dense/fused.ply`，输出 `dense/meshed.ply`。

`ColmapConfig`：

| 字段 | 默认 | 说明 |
|---|---|---|
| `colmap_bin` | `colmap` | 可执行文件路径 |
| `matcher` | `exhaustive` | `exhaustive` / `sequential` |
| `quality` | `medium` | `low`=1000、`medium`=2000、`high`=3200 像素 |
| `camera_model` | `OPENCV` | COLMAP 相机模型 |
| `use_gpu` | `True` | 关闭时给 SIFT 参数写 `0` |
| `max_image_size` | `None` | 覆盖 quality 的最大边长 |
| `mesher` | `poisson` | `poisson` / `delaunay` |

## 4. 执行

`run_colmap(images_dir, workspace, out_mesh, config=..., min_images=24, dry_run=False, force=False)`：

- `dry_run=True`：只返回 `ReconstructionResult`，不创建目录、不检查 COLMAP 二进制、不执行命令。
- 非 dry-run：检查 `config.colmap_bin` 可执行；缺失时抛 `ReconstructionError`，提示安装 COLMAP。
- 检查照片数；不足且未 `force` 时抛错。
- 创建 `workspace/sparse`、`workspace/dense`；逐条执行命令，非零退出码时抛 `ReconstructionError`，包含命令与退出码。
- 检查 `workspace/dense/meshed.ply` 存在；用 trimesh 加载并导出到 `out_mesh`（支持 `.obj`、`.ply`、`.stl`）。
- 返回 `ReconstructionResult(mesh_path, workspace, image_count, commands, warnings)`。

## 5. 尺度工具

COLMAP 输出是**无尺度**的。`scale_mesh_to_reference(mesh, p1, p2, known_mm)`：

- 校验 `p1`/`p2` 为三维有限数值，两点距离 > 0，`known_mm > 0`。
- `factor = known_mm / ||p2 - p1||`。
- 复制网格并 `apply_scale(factor)`；返回网格，`metadata["headmeasure_scale_factor"] = factor`。

`scale_mesh_file(input_path, output_path, p1, p2, known_mm, unit="mm")`：加载网格（按 `unit` 换算到 mm），调用上述函数并导出。

## 6. CLI

```bash
headmeasure reconstruct IMAGES_DIR \
  --workspace WORKDIR --out MESH.ply \
  [--engine colmap] [--colmap-bin PATH] \
  [--matcher exhaustive|sequential] \
  [--quality low|medium|high] [--camera-model OPENCV] \
  [--no-gpu] [--max-image-size N] [--mesher poisson|delaunay] \
  [--min-images 24] [--force] [--dry-run]

headmeasure scale MESH \
  --p1 X Y Z --p2 X Y Z --known-mm 150 \
  --out MESH_scaled.obj [--unit mm]
```

- `reconstruct --dry-run` 打印 shell 引用后的命令，退出码 0。
- 缺 COLMAP、照片不足、mesher 输出缺失均返回非零并打印可读错误。
- `scale` 输出后缀决定格式；成功后打印缩放因子。

## 7. 测试要求

- 照片集检查：空目录报错、少量图片 warning、递归计数、大小写扩展名。
- 命令序列：子命令顺序、matcher 选择、GPU 开关、quality 最大边长、mesher 选择、路径。
- dry-run：不要求 COLMAP、不创建 workspace。
- 缺 COLMAP：非 dry-run 抛 `ReconstructionError`。
- 尺度：合成网格已知距离缩放后误差 ≤ 1e-6；非法点/零距离/负 known_mm 报错。
- CLI：`reconstruct --dry-run`、`scale` 端到端 smoke。

## 8. 非目标

- 不自动识别标尺；用户需在 MeshLab/CloudCompare/Blender 中读取标尺两端的 3D 坐标。
- 不做 COLMAP 版本探测；命令按 COLMAP 3.8+ 的常用参数编写，版本差异由用户按错误信息调整。
- 不做网格修复、去背景、重新拓扑；这些留到 v0.2 正式版。
