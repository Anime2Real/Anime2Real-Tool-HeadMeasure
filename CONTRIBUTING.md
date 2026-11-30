# 贡献指南

感谢参与 `Anime2Real-Tool-HeadMeasure`。提交 PR 前请阅读以下约定。

## 授权与 CLA

本项目采用「严格非商用 + 双授权」：

- 代码：PolyForm Noncommercial License 1.0.0（`LICENSE`），仅允许非商业用途；
- 文档：CC BY-NC-SA 4.0（`LICENSE-DOCS`）；
- 商业使用需要 Anime2Real 签发的书面商业许可，见 `COMMERCIAL.md`。

贡献代码、文档、测试或数据前，需要签署 Anime2Real 个人 CLA；公司贡献请使用公司版 CLA 或提前联系。**没有签署 CLA 的 PR 不会被合并。** CLA 文本：<https://github.com/Anime2Real/.github/blob/main/CLA.md>。提交即表示你同意按本仓库对应的许可发布你的贡献。

请保留版权声明、`NOTICE` 和第三方许可文本；不要提交动画、声优、Live2D 或其他无权提交的第三方素材。

## 不要提交个人数据

本项目处理头部与面部测量数据。**禁止**提交：

- 真人照片、视频、面部或头部扫描网格、ARKit 采集数据；
- 真人 landmarks、测量报告，或其他可识别个人身份的信息（包括 issue/PR 中的截图与附件）。

测试与示例只能使用 `headmeasure.synthetic` 生成的合成数据，或已获得明确书面授权并匿名化的数据。报告 JSON 中的 `source.mesh` / `source.landmarks` 可能包含本地路径和用户名，粘贴到 issue 前请先清理。

## 本地开发与测试

需要 Python 3.12 与 [uv](https://docs.astral.sh/uv/)：

```bash
make setup   # uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -e '.[dev]'
make test    # .venv/bin/python -m pytest
```

不使用 make 时：

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e '.[dev]'
.venv/bin/python -m pytest
```

CI（`.github/workflows/ci.yml`）在 `ubuntu-latest` + Python 3.12 上执行同样的安装与 pytest，PR 必须通过。若改动测量逻辑，请补充能区分修改前后行为的测试。iOS 端构建需要 macOS + Xcode：

```bash
make ios-build
```

## 测量契约

`docs/measurement-spec.md` 是测量定义的唯一来源，`schema/` 是输入输出的 JSON 契约。不要自行修改测量定义、`method` 字符串、字段名、单位或坐标系；确需变更时，先更新规格文档，再同步 Python 与 iOS 两端及测试。schema 字段只能追加，不能重命名。

## 提交 PR

- 一个 PR 只做一件事，避免无关格式化。
- 说明动机、改动范围和实际运行的验证命令。
- 不要删除或放宽已有测试来让 CI 通过。
- 不要在公开 issue 中披露未修复的安全问题，请邮件联系 <anime2real@163.com>。
