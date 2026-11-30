# 网格预处理规格（v0.2 预览）

本文档是 `headmeasure prepare` 的开发契约。目标：把 COLMAP/扫描仪输出的原始三角网格做最小化清理，移除背景与碎片组件，输出可继续用于 landmark 标注与测量的网格。它不做孔洞修复、重拓扑、平滑或坐标对齐。

## 1. 输入输出

- 输入：OBJ / PLY / STL 三角网格（`load_mesh` 支持）。
- 输出：`.obj` / `.ply` / `.stl`，后缀决定格式；默认保留输入坐标与尺度（不做缩放/旋转/平移）。
- 可选 `--report JSON`：写出预处理统计。

## 2. 配置

`PrepareConfig`：

| 字段 | 默认 | 说明 |
|---|---|---|
| `keep_largest` | `True` | 只保留面数最多的连通组件 |
| `min_component_faces` | `100` | 丢弃面数低于该值的组件 |
| `remove_degenerate` | `True` | 移除退化面（零面积/重复顶点） |
| `merge_vertices` | `True` | 焊接重复顶点 |

约束：

- `min_component_faces` 为正整数。
- `keep_largest=True` 时，先按 `min_component_faces` 过滤，再取最大组件；若最大组件也被过滤（全部低于阈值）→ 报错。
- `keep_largest=False` 时，保留所有 ≥ 阈值的组件；若没有 → 报错。
- 只有一个组件且 ≥ 阈值：原样返回（仅做退化面/顶点清理）。

## 3. 算法

1. `mesh = input.copy()`；若 `merge_vertices`，`mesh.merge_vertices()`。
2. 若 `remove_degenerate`，移除退化面/重复面（使用 trimesh 的 `nondegenerate_faces`/`remove_duplicate_faces` 等可用 API）；若清理后无面 → 报错。
3. `components = mesh.split(only_watertight=False)`。
4. 统计每个组件的面数，过滤 `< min_component_faces`。
5. `keep_largest=True`：保留面数最大的组件；其余组件（包括 ≥ 阈值的）被移除，并写 warning。
6. `keep_largest=False`：保留所有过滤后的组件。
7. 合并保留组件为一个 `trimesh.Trimesh`（`trimesh.util.concatenate`）。
8. 返回清理后的网格与 `PrepareReport`。

## 4. PrepareReport

JSON：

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

- 字段名固定；数值为整数。
- `watertight` 为布尔。
- `removed_large` 是 `keep_largest=True` 时因非最大而被移除的 ≥ 阈值组件数。
- warnings 为字符串列表。

Markdown 报告（`--report` 后缀为 `.md` 时）包含输入/输出统计、组件过滤、warnings、免责声明。

## 5. CLI

```bash
headmeasure prepare MESH --out CLEAN.obj \
  [--keep-largest/--no-keep-largest] \
  [--min-component-faces 100] \
  [--no-remove-degenerate] [--no-merge-vertices] \
  [--report report.json|report.md]
```

- `--keep-largest` 默认开启；`--no-keep-largest` 保留所有 ≥ 阈值的组件。
- 成功打印输入/输出面数、保留/移除组件数与输出路径。
- 空网格、无面、所有组件低于阈值、输出格式不支持 → 非零退出并打印可读错误。
- 不修改输入文件；不缩放、不旋转、不平移、不补洞。

## 6. 测试要求

- 两个不连通球体（大 + 小）：默认只保留大球；`keep_largest=False` 保留两个（都 ≥ 阈值）；低阈值过滤。
- 全部组件低于阈值 → 报错。
- `remove_degenerate=True` 移除退化面；`False` 保留（若 trimesh 可加载）。
- 输出 OBJ/PLY/STL 可重新加载，顶点/面数与报告一致。
- 报告 JSON 字段与数值；Markdown 含统计/免责声明。
- CLI smoke：`prepare` 输出文件、打印统计、`--report` 写出；非法输入非零。
- 不改变坐标/尺度：输入与输出 bbox 在清理组件后应一致（单组件场景）。
