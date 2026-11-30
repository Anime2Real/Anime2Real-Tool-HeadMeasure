# 示例数据

本目录是 `Anime2Real-Tool-HeadMeasure` v0.1 的合成示例，由 `headmeasure.synthetic` 生成，仅用于演示、联调和测试。所有数据都是解析几何，**不包含任何真人照片、扫描网格或测量数据**。

## 文件

| 文件 | 说明 |
|---|---|
| `demo_head.obj` | 合成椭球头表面网格，ASCII OBJ（仅 `v` / `f`），水密 |
| `demo_landmarks.json` | 与网格同单位的 landmarks，共 10 个点（8 个必填 + 左右 `euryon`） |
| `demo_report.json` | v0.1 报告 JSON（`schema/report.schema.json` 契约） |
| `demo_report.md` | 同一结果的人读 Markdown 报告 |

## 合成头参数

- 坐标系：`+X` = 被测者左侧，`+Y` = 上，`+Z` = 面部朝向
- 单位：mm
- 椭球半轴：X = 75，Y = 95，Z = 95；对应头宽 150、头高 190、头深 190
- 网格：正二十面体球细分 3 级（icosphere），642 顶点、1280 三角面，水密
- landmarks：`glabella` / `opisthocranion` 位于 Z 轴两端，头围截面为 Y = 0 平面上的椭圆
- 瞳孔：`±32, 19, 79.8`；耳屏：`±69.75, -9.5, 0`；euryon：`±75, 0, 0`

## 报告摘要

| 项目 | 数值 (mm) | 方法 | 置信度 |
|---|---:|---|---:|
| 头围 | 535.0 | `plane_section_glabella_opisthocranion` | 0.90 |
| 头宽 | 150.0 | `euryon_landmarks` | 0.95 |
| 头高 | 190.0 | `vertex_menton_distance` | 0.90 |
| 瞳高 | 139.2 | `pupil_midpoint_menton_distance` | 0.90 |
| 瞳距 | 64.0 | `pupil_distance` | 0.90 |
| 头深 | 190.0 | `glabella_opisthocranion_distance` | 0.90 |

头围是平面截线近似软尺路径：本网格的截面折线总长为 535.0 mm，对应椭圆（半轴 75 / 95）的 Ramanujan 近似为 535.9 mm，相对误差约 0.17%。这只是几何参考，不代表真人头围或软尺读数。

## 重新生成

在仓库根目录运行：

```bash
make demo
# 等价于
.venv/bin/python -m headmeasure demo --out-dir examples
```

`demo` 会按 `headmeasure.synthetic` 的当前参数重新生成同名 OBJ、landmarks 与报告；若参数调整，报告数值会随之变化。测试会独立生成临时合成数据，不依赖本目录内容。

## 免责声明

v0.1 为几何参考实现，未经过真人精度验证，不构成医疗或工业测量结论。本目录中的合成头不能用于头壳下单或任何真人尺寸判断。
