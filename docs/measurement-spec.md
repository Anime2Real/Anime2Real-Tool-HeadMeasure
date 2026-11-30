# 头壳测量规格 v0.1

本文档是 Python 参考实现、iOS App、测试与报告的共同契约。任何实现不得自行改变测量定义；如需调整，先改本文档并同步两端。

## 1. 坐标系与单位

- 右手坐标系：`+X` = 被测者左侧，`+Y` = 上，`+Z` = 面部朝向（前方）。
- 单位：毫米（mm）。输入网格与 landmarks 必须使用同一单位；加载时允许通过 `--unit` 声明 `mm`、`cm`、`m`、`in`，内部统一换算为 mm。
- 网格应为头部表面（含后脑、头顶；可含颈部）。不要求水密，但破洞会影响周长与置信度。

## 2. Landmarks

landmarks 是由用户在网格上标注或由算法估计的解剖点。v0.1 的必填点：

| 键 | 含义 | 位置要求 |
|---|---|---|
| `vertex` | 头顶最高点（发旋附近） | 头皮表面 |
| `menton` | 下巴最低点 | 下颌表面 |
| `glabella` | 眉间最前点 | 额头表面 |
| `opisthocranion` | 后脑最突出点 | 后脑表面 |
| `left_pupil` | 左瞳孔中心 | 眼球内，允许离表面数毫米 |
| `right_pupil` | 右瞳孔中心 | 眼球内 |
| `left_tragus` | 左耳屏点 | 耳前 |
| `right_tragus` | 右耳屏点 | 耳前 |

可选点：

| 键 | 含义 | 用途 |
|---|---|---|
| `left_euryon` | 左侧颅骨最宽点 | 覆盖自动头宽搜索 |
| `right_euryon` | 右侧颅骨最宽点 | 同上 |

### 2.1 landmarks JSON

```json
{
  "schema_version": "1.0",
  "unit": "mm",
  "landmarks": {
    "vertex": [0.0, 95.0, 0.0],
    "menton": [0.0, -95.0, 0.0],
    "glabella": [0.0, 0.0, 95.0],
    "opisthocranion": [0.0, 0.0, -95.0],
    "left_pupil": [32.0, 20.0, 85.0],
    "right_pupil": [-32.0, 20.0, 85.0],
    "left_tragus": [70.0, -10.0, 0.0],
    "right_tragus": [-70.0, -10.0, 0.0],
    "left_euryon": [75.0, 10.0, 0.0],
    "right_euryon": [-75.0, 10.0, 0.0]
  }
}
```

- 所有点必须是三维数组，长度 3。
- 缺少必填点时拒绝测量并报错。
- landmarks 的 `unit` 与网格一致；CLI 可用 `--unit` 覆盖两者。

## 3. 测量项

所有输出值单位为 mm，保留 0.1 mm；取整规则为四舍五入、远离零（half away from zero），保证 Python 与 Swift 一致。

### 3.1 `head_circumference` 头围

定义：过 `glabella` 与 `opisthocranion` 的解剖平面与头部表面的交线周长，近似软尺绕头一周。

算法：

1. `d = normalize(opisthocranion - glabella)`。
2. `n = normalize(cross(d, [1, 0, 0]))`；若 `|n| < 0.1`，退化为 `n = [0, 1, 0]`。
3. 平面过 `midpoint(glabella, opisthocranion)`，法向 `n`。
4. 求网格与平面的交线段；按端点距离容差 `max(1e-3 * bbox_diagonal, 0.01 mm)` 拼接成折线。
5. 取投影面积最大的闭合环；若没有闭合环，取所有线段总长并写 warning。
6. 若平面与网格完全没有交线，返回 `0.0`、写 warning，并按无闭环降权。
7. 周长 = 闭合环折线长度之和。

说明：真实软尺路径是曲面上的测地线，v0.1 用平面截线近似；必须用真人数据校准，不得宣称与软尺完全一致。

### 3.2 `head_width` 头宽

定义：头部正面最宽处，不含耳朵。

算法：

1. 若同时提供 `left_euryon` 与 `right_euryon`：`||left_euryon - right_euryon||`。
2. 否则：
   - `H = vertex.y - menton.y`。
   - `y_min = max(left_tragus.y, right_tragus.y) + 0.10 * H`。
   - `y_max = vertex.y - 0.05 * H`。
   - 取顶点中 `y_min <= y <= y_max` 的子集，`width = max(x) - min(x)`。
   - 若子集为空，报错。
3. 该方法用“耳上带”排除耳朵；若耳朵仍进入带宽，要求用户提供 euryon。
4. `method` 字符串：使用 euryon 时为 `euryon_landmarks`；使用耳上带时为 `tragus_band_vertex_span`。

### 3.3 `head_height` 头高

`||vertex - menton||`，直线距离，不是弧长。

### 3.4 `eye_height` 瞳高

`||midpoint(left_pupil, right_pupil) - menton||`，直线距离。

### 3.5 `ipd` 瞳距

`||left_pupil - right_pupil||`。

### 3.6 `head_depth` 头深

`||glabella - opisthocranion||`。用于辅助核对，不作为头壳主尺寸。

## 4. 置信度与警告

- 基础置信度：网格水密 `0.9`，非水密 `0.75`。
- 每个 head landmark 到网格表面的最近距离 > `max(10 mm, 0.02 * bbox_diagonal)`：该测量置信度乘以 `0.8`，并写 warning。`pupil` 不参与表面距离检查。一个测量依赖多个远 landmark 时，每个远点各乘一次 `0.8`（例如 glabella 与 opisthocranion 都远时乘 `0.64`）。
- 头围无闭合环（含完全无交线）：置信度乘以 `0.6`，写 warning。
- 头宽使用 euryon：置信度 `0.95`；使用耳上带：`0.85`。
- 置信度最终裁剪到 `[0, 1]`，保留 2 位小数。

## 5. 报告 JSON

```json
{
  "schema_version": "1.0",
  "generated_at": "2026-11-30T08:00:00Z",
  "unit": "mm",
  "coordinate_system": {
    "x": "subject_left",
    "y": "up",
    "z": "forward"
  },
  "source": {
    "mesh": "examples/demo_head.obj",
    "landmarks": "examples/demo_landmarks.json"
  },
  "measurements": {
    "head_circumference": {
      "value_mm": 570.1,
      "method": "plane_section_glabella_opisthocranion",
      "confidence": 0.9
    },
    "head_width": {
      "value_mm": 150.0,
      "method": "euryon_landmarks",
      "confidence": 0.95
    },
    "head_height": {
      "value_mm": 190.0,
      "method": "vertex_menton_distance",
      "confidence": 0.9
    },
    "eye_height": {
      "value_mm": 115.0,
      "method": "pupil_midpoint_menton_distance",
      "confidence": 0.9
    },
    "ipd": {
      "value_mm": 64.0,
      "method": "pupil_distance",
      "confidence": 0.9
    },
    "head_depth": {
      "value_mm": 190.0,
      "method": "glabella_opisthocranion_distance",
      "confidence": 0.9
    }
  },
  "warnings": []
}
```

- 字段名固定，新增字段只能追加。
- `method` 取值固定为：
  - `head_circumference`: `plane_section_glabella_opisthocranion`
  - `head_width`: `euryon_landmarks` 或 `tragus_band_vertex_span`
  - `head_height`: `vertex_menton_distance`
  - `eye_height`: `pupil_midpoint_menton_distance`
  - `ipd`: `pupil_distance`
  - `head_depth`: `glabella_opisthocranion_distance`
- 实现不得写自由文本。
- `generated_at` 使用 UTC ISO 8601，精确到秒。

## 6. 报告 Markdown

Markdown 报告至少包含：

| 项目 | 数值 (mm) | 方法 | 置信度 |
|---|---:|---|---:|
| 头围 | ... | ... | ... |
| 头宽 | ... | ... | ... |
| 头高 | ... | ... | ... |
| 瞳高 | ... | ... | ... |
| 瞳距 | ... | ... | ... |
| 头深 | ... | ... | ... |

并附：
- 网格/landmarks 路径；
- warnings；
- 免责声明：v0.1 为几何参考实现，未经过真人精度验证，不构成医疗或工业测量结论。

## 7. 容差与验收（合成数据）

- 球体截面周长：与 `2πr` 相对误差 ≤ 0.5%。
- 椭球截面周长：与 Ramanujan 近似相对误差 ≤ 1%。
- 头宽/头高/头深/瞳距/瞳高：与合成真值绝对误差 ≤ 0.5 mm。
- 单位换算：cm/m/in 输入换算后误差 ≤ 0.1 mm。

真人验收标准见 `docs/validation.md`。
