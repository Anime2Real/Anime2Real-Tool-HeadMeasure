# 头壳尺寸测量报告

- 生成时间（UTC）：2026-11-30T12:30:20Z
- 单位：mm
- 坐标系：+X = 被测者左侧，+Y = 上，+Z = 面部朝向
- 网格：`examples/demo_head.obj`
- Landmarks：`examples/demo_landmarks.json`

| 项目 | 数值 (mm) | 方法 | 置信度 |
|---|---:|---|---:|
| 头围 | 535.0 | plane_section_glabella_opisthocranion | 0.90 |
| 头宽 | 150.0 | euryon_landmarks | 0.95 |
| 头高 | 190.0 | vertex_menton_distance | 0.90 |
| 瞳高 | 139.2 | pupil_midpoint_menton_distance | 0.90 |
| 瞳距 | 64.0 | pupil_distance | 0.90 |
| 头深 | 190.0 | glabella_opisthocranion_distance | 0.90 |

## 警告

- 无。

## 免责声明

v0.1 为几何参考实现，未经过真人精度验证，不构成医疗或工业测量结论。
