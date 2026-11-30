# 内置示例来源

- `demo_head.obj`：由 MakeHuman 基础网格（MakeHuman Community，CC0 1.0）
  裁剪为头部 + 眼球、去除口腔/颈部内部件，并缩放到毫米（×100）；无纹理，仅几何。
  MakeHuman 项目：<https://github.com/makehumancommunity/makehuman>
  裁剪所用的头文件来自 chameleon-warp demo assets（MIT）：
  <https://github.com/iss2g/chameleon-warp>
- `demo_landmarks.json`：Anime2Real 为演示生成的近似 landmarks（顶点、下巴、眉间、
  后脑、瞳孔、耳屏、euryon）。这些点用于展示测量链路，**不是人体测量学真值**，
  不能用于头壳下单或精度判断。

示例只用于验证 App 的导入、3D 预览、六项测量与报告导出。
