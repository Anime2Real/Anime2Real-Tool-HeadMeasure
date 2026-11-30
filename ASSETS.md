# 第三方素材与权利声明

本仓库只包含代码、文档和解析几何生成的合成示例，**不包含**《Chobits》角色素材、真人照片/扫描/landmarks、Live2D 素材或硬件厂商资料。

- `LICENSE`（PolyForm Noncommercial 1.0.0）覆盖 Anime2Real 拥有版权的代码。
- `LICENSE-DOCS`（CC BY-NC-SA 4.0）覆盖文档与 `examples/` 中的合成示例数据。

以下第三方内容不适用上述许可，遵循各自条款：

| 素材 | 权利方 | 许可 / 条款 | 备注 |
|---|---|---|---|
| NumPy | NumPy Developers | BSD-3-Clause | Python 运行时依赖，不随仓库分发 |
| trimesh | Michael Dawson-Haggerty et al. | MIT | Python 运行时依赖，不随仓库分发 |
| pytest / pytest-cov | pytest-dev | MIT | 开发依赖，不随仓库分发 |
| Apple ARKit / RealityKit / SwiftUI | Apple Inc. | Apple SDK 条款 | iOS 端使用，不随仓库分发 |
| Google GNM | Google | Apache-2.0 | 仅在文档中作为未来可选集成提及，未捆绑代码或权重 |
| MakeHuman 基础网格（iOS 内置示例） | MakeHuman Community | CC0 1.0 | `ios/HeadMeasure/Resources/Demo/demo_head.obj` 的源网格；经 chameleon-warp（MIT）裁剪为头部+眼球并缩放到 mm，无纹理 |
| 合成示例数据 | Anime2Real | CC BY-NC-SA 4.0 | `examples/` 由 `headmeasure.synthetic` 生成；iOS `demo_landmarks.json` 为演示近似点，不含真人数据 |

《Chobits》/「小叽 / Chii」角色形象、名称及相关 IP 归 CLAMP 及相关权利方；本仓库未包含这些素材，也不授予任何相关权利。

如你是权利方并认为本仓库内容侵犯你的权利，请联系 <anime2real@163.com>，我们会及时处理。
