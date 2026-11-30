# iOS 拍摄模式规格（v0.2 预览）

本文档是 iOS App 新增「拍摄」页的开发契约。它只负责**拍照与打包**，不在手机上重建；照片随后在桌面/服务器上用 `headmeasure reconstruct`（COLMAP）处理。

## 1. 产品定位

- 目标用户：没有现成头部网格、只有 iPhone 的 kigurumi 定制者。
- 使用方式：自己/助手按 `docs/capture-protocol.md` 拍摄 36–80 张头部照片，导出 zip，传到 Mac/PC 跑 COLMAP。
- 明确不做：手机端 COLMAP/Object Capture、自动 landmark、头围计算、云端上传。

## 2. 导航

App 现有 4 个 tab：导入、面部、报告、关于。新增第 2 个 tab：

| Tab | 标题 | 图标 | 说明 |
|---|---|---|---|
| 1 | 导入 | `square.and.arrow.down` | 现有 OBJ + landmarks |
| 2 | **拍摄** | `camera` | 新增照片采集 |
| 3 | 面部 | `faceid` | 现有 ARKit 追踪检查 |
| 4 | 报告 | `doc.text` | 现有报告 |
| 5 | 关于 | `info.circle` | 现有关于 |

`AppTab` 增加 `.capturePhotos`，`RootView` 加入 `PhotoCaptureView`。

## 3. 拍摄会话

- 会话目录：`Documents/Captures/<session-id>/`。
- `session-id`：`yyyyMMdd-HHmmss`（本地时区）。
- 照片：`photo_0001.jpg`、`photo_0002.jpg`……从 1 开始，4 位补零。
- 清单：`manifest.json`，与照片同目录。
- 删除：用户可以删除整个会话目录；删除前二次确认。

### 3.1 模式

| 模式 | 最小值 | 推荐值 | UI 提示 |
|---|---:|---:|---|
| 助手模式 `assistant` | 36 | 44 | 助手持手机绕头拍；平视 12 张、俯视 12 张、仰视 12 张 + 头顶/后颈补拍 |
| 转椅模式 `turntable` | 44 | 80 | 手机固定三脚架；每 10° 一张，两圈 + 头顶 8 张 |

- 模式选择用 `Picker`（segmented），默认助手模式。
- 拍摄页显示「已拍 N / 推荐 R」；N < 最小值时「完成并导出」禁用。
- 允许超过推荐值；只显示计数，不强制停止。
- 用户可输入可选备注（`notes`），最多 200 字；不强制。

### 3.2 相机

- `AVCaptureSession` + `AVCapturePhotoOutput`；后置广角 1×，照片质量优先。
- 预览用 `AVCaptureVideoPreviewLayer`（`UIViewRepresentable`）。
- 方向：仅竖屏；照片写入前设置正确的 EXIF 方向（或使用 `AVCaptureConnection.videoRotationAngle`）。
- 权限：`AVCaptureDevice.requestAccess(for: .video)`；拒绝时显示「打开设置」。
- 模拟器或无相机设备：显示说明页，不启动 session，不崩溃。
- 切后台/离开页面：停止 session；回来重新启动。
- 拍摄失败：显示可读错误，不增加计数。
- 不写入系统相册；不请求照片库权限。

## 4. manifest.json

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

- `schema_version` 固定 `"1.0"`。
- `created_at` UTC ISO 8601，精确到秒。
- `mode` 取 `assistant` / `turntable`。
- `files` 按拍摄顺序，仅文件名。
- 写入失败时保留照片并提示；不生成空 zip。

## 5. 导出

- 「完成并导出」：
  1. 检查 `photo_count >= min_required`；
  2. 写 `manifest.json`；
  3. 用 `NSFileCoordinator().coordinate(readingItemAt: sessionDir, options: [.forUploading])` 生成 zip；
  4. 把临时 zip 复制到 `Documents/Exports/<session-id>.zip`（或临时目录并保持可分享）；
  5. 用 `ShareLink` 分享 zip。
- zip 内保持 `Captures/<session-id>/` 目录结构或直接平铺该会话目录；文件名为 `<session-id>.zip`。
- 导出后照片保留，用户可再次导出；「删除本次拍摄」需二次确认。
- 分享由用户主动触发；App 不自动上传。

## 6. 隐私与文案

- 页面必须写明：照片只保存在 App 沙盒；导出 zip 由用户自行决定去向；上传/重建在桌面进行。
- 不请求相册权限；不写系统相册；不做人脸识别。
- 文案不得声称手机端自动计算头围。

## 7. 验收

- `xcodebuild -project ios/HeadMeasure.xcodeproj -scheme HeadMeasure -destination 'generic/platform=iOS Simulator' build CODE_SIGNING_ALLOWED=NO` 成功。
- 模拟器启动 App，显示「拍摄」tab；无相机时显示降级说明，不崩溃。
- 真机（有相机）可拍至少 3 张、计数递增、生成会话目录与 manifest；该路径无真机时只能编译级验证，并在 README 标注未实测。
- 现有导入/测量/报告/面部追踪功能不回归；iOS 构建 0 error。
