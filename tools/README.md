# tools 辅助脚本

## `compare_tape.py`：HeadMeasure 报告 vs 软尺测量

把一份 HeadMeasure 报告 JSON 与软尺测量 CSV 做配对比较，输出每个测量项的样本数 `n`、平均偏差 `bias`、样本标准差 `SD`，以及 Bland-Altman 95% 一致性界限（LoA）。

只依赖 `numpy` 和 Python 标准库，不导入 `headmeasure` 包，因此不依赖 Python 包是否已安装。

### 环境

- Python >= 3.10（项目要求）。
- `numpy`（项目 `.venv` 已安装）。
- 在仓库根目录运行，使用项目虚拟环境：

```bash
.venv/bin/python tools/compare_tape.py --help
```

### 输入

#### 1. 报告 JSON

符合 `schema/report.schema.json` / `docs/measurement-spec.md` 第 5 节的报告，要求：

- `unit` 为 `"mm"`；
- `measurements` 包含全部六项，每项有数值型 `value_mm`，且为有限正数。

本工具只读取 `unit` 与 `measurements.*.value_mm`，不校验其余字段。缺少 `unit`、`measurements` 或任一项，或数值不是有限正数时，以退出码 1 报错。

#### 2. 软尺 CSV

表头必须包含（列名大小写不敏感）：

```csv
subject,item,tape_mm
```

- `subject`：受试者标识，区分大小写。
- `item`：只允许以下六项之一：

| `item` | 含义 |
|---|---|
| `head_circumference` | 头围 |
| `head_width` | 头宽 |
| `head_height` | 头高 |
| `eye_height` | 瞳高 |
| `ipd` | 瞳距 |
| `head_depth` | 头深 |

- `tape_mm`：软尺测量值，单位 mm，必须是有限正数。
- 同一 `subject` + `item` 可以有多行：每一行视为一次重复的软尺观测，`n` 为参与比较的行数。
- 空行忽略；未知 `item`、空值、非数字或多余字段会报错并指出行号。
- 一次只比较一名受试者：
  - CSV 只有一个 `subject` 时自动选中；
  - 有多个 `subject` 时必须用 `--subject NAME` 指定，否则报错并列出可选值。

`sample_tape.csv` 是合成示例（`subject=demo`，每项 3 次重复），数值围绕当前 `examples/demo_report.json` 的六项结果构造，仅用于演示格式，不对应任何真人数据；`demo` 重新生成后结果可能变化。

### 用法

```bash
# 文本表格
.venv/bin/python tools/compare_tape.py REPORT.json TAPE.csv

# 指定受试者
.venv/bin/python tools/compare_tape.py REPORT.json TAPE.csv --subject demo

# 机器可读 JSON（stdout 只有 JSON）
.venv/bin/python tools/compare_tape.py REPORT.json TAPE.csv --json

# 使用示例 CSV（与 examples/demo_report.json 配套）
.venv/bin/python tools/compare_tape.py examples/demo_report.json tools/sample_tape.csv
```

示例 CSV 的 `subject` 是 `demo`，只有一个 subject，因此会自动选中。使用其他受试者时，把示例中的 `demo` 换成对应标识；若 CSV 有多个 subject，则用 `--subject` 选择。

### 统计口径

对每个测量项，记第 i 行为：

```text
d_i = report_mm - tape_mm_i
bias = mean(d_i)
SD   = sqrt(sum((d_i - bias)^2) / (n - 1))     # 样本标准差，ddof=1
LoA95 下限 = bias - 1.96 * SD
LoA95 上限 = bias + 1.96 * SD
```

- **差值方向固定为 `report - tape`**：`bias > 0` 表示报告值大于软尺值。
- `n = 0`：`bias`、`SD`、上下限均为 `null` / `n/a`，并写 warning。
- `n = 1`：`bias` 有值，`SD` 与上下限为 `null` / `n/a`，并写 warning（至少 2 行才有样本 SD）。
- 统计量四舍五入到 0.01 mm，仅用于展示；报告本身精度是 0.1 mm，不应把 0.01 mm 当作测量精度。
- 每个测量项都会出现在输出中，即使该项没有软尺数据。

### 输出

#### 文本

以仓库中的 `examples/demo_report.json` 配合 `sample_tape.csv` 时：

```text
HeadMeasure report vs tape
  report:     examples/demo_report.json
  tape CSV:   tools/sample_tape.csv
  subject:    demo
  difference: report - tape (mm)

item                   n  bias(mm)   SD(mm)   LoA95 low  LoA95 high
-------------------------------------------------------------------
head_circumference     3     +0.40     0.50       -0.58       +1.38
head_width             3     +0.00     1.00       -1.96       +1.96
head_height            3     +0.00     0.50       -0.98       +0.98
eye_height             3     +0.00     0.50       -0.98       +0.98
ipd                    3     +0.00     0.50       -0.98       +0.98
head_depth             3     +0.00     1.00       -1.96       +1.96

bias = mean(report - tape); SD = sample SD (ddof=1); LoA95 = bias +/- 1.96*SD
```

实际数值取决于报告内容。`n=0` / `n=1` 的 warning 会附在表格之后。

#### JSON（`--json`）

```json
{
  "subject": "demo",
  "report": "examples/demo_report.json",
  "csv": "tools/sample_tape.csv",
  "unit": "mm",
  "difference": "report - tape",
  "loa95_method": "bias +/- 1.96 * sample_sd (ddof=1)",
  "items": {
    "head_circumference": {
      "n": 3,
      "bias_mm": 0.4,
      "sd_mm": 0.5,
      "loa95_lower_mm": -0.58,
      "loa95_upper_mm": 1.38
    }
  },
  "warnings": []
}
```

节选：`items` 固定包含全部六个键，键顺序为规格中的顺序。`n` 不足 2 时，`sd_mm`、`loa95_lower_mm`、`loa95_upper_mm` 为 `null`。

### 解释与限制

- Bland-Altman 界限描述差值分布，不是 bias 的置信区间；`n` 很小时结果只具探索性。
- v0.1 一次只处理一份报告（一名受试者）。同一 `subject` + `item` 的重复行共用同一个报告值，差值不独立；重复行适合表示重复软尺观测，不应把多个受试者硬塞进同一次比较。跨受试者验证应对每份报告分别运行，或后续扩展批量模式。
- v0.1 是几何参考实现，未经真人精度验证；本工具输出不构成医疗或工业测量结论。
- 示例与自测只使用合成数据；不要提交真人照片、扫描网格、landmarks 或测量报告。

### 自测

```bash
.venv/bin/python tools/selftest_compare_tape.py
```

脚本会在 `/tmp` 下创建临时报告与 CSV，分别以 `--json` 和文本模式运行 CLI，核对已知 bias / SD / LoA 以及 `n=1` 的 `null` 行为，结束后删除临时目录；成功时输出 `SELFTEST PASSED`。

### 退出码

| 退出码 | 含义 |
|---:|---|
| 0 | 成功 |
| 1 | 输入/数据错误（文件不可读、JSON 不合法、缺测量项、CSV 格式或数值错误、subject 选择错误等） |
| 2 | 命令行参数用法错误（argparse） |
