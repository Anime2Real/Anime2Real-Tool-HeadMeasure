import SwiftUI
import UIKit

struct PhotoCaptureView: View {
    @EnvironmentObject private var appModel: AppModel
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.openURL) private var openURL
    @StateObject private var model = PhotoCaptureModel()
    @State private var isConfirmingDelete = false
    @FocusState private var isNotesFocused: Bool

    private var isSimulator: Bool {
#if targetEnvironment(simulator)
        true
#else
        false
#endif
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    modeCard
                    cameraCard
                    sessionCard
                    privacyCard
                }
                .padding(.horizontal, 16)
                .padding(.top, 16)
                .padding(.bottom, 32)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(ScreenBackground())
            .navigationTitle("拍摄")
        }
        .onAppear {
            model.activate()
            Task { await model.prepare() }
        }
        .onDisappear {
            model.deactivate()
        }
        .onChange(of: scenePhase) { _, phase in
            switch phase {
            case .active:
                model.activate()
                Task { await model.prepare() }
            case .inactive, .background:
                model.deactivate()
            @unknown default:
                break
            }
        }
        .onChange(of: appModel.selectedTab) { _, tab in
            if tab == .capturePhotos {
                model.activate()
                Task { await model.prepare() }
            } else {
                model.deactivate()
            }
        }
        .confirmationDialog(
            "删除本次拍摄？",
            isPresented: $isConfirmingDelete,
            titleVisibility: .visible
        ) {
            Button("删除 \(model.photoCount) 张照片", role: .destructive) {
                model.deleteCurrentSession()
            }
            Button("取消", role: .cancel) {}
        } message: {
            Text("会删除 App 沙盒中的会话目录和已导出的 zip，无法恢复。")
        }
    }

    private var modeCard: some View {
        SectionCard(title: "拍摄模式", systemImage: "camera") {
            Picker("拍摄模式", selection: $model.mode) {
                ForEach(PhotoCaptureMode.allCases) { mode in
                    Text(mode.title).tag(mode)
                }
            }
            .pickerStyle(.segmented)
            .disabled(model.isModeLocked || model.isCapturing)

            if model.isModeLocked {
                Text("已开始拍摄，模式已锁定；删除本次拍摄后可重新选择。")
                    .font(.caption)
                    .foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Text(model.mode.guidance)
                .font(.subheadline)
                .fixedSize(horizontal: false, vertical: true)

            HStack(spacing: 14) {
                Label("最低 \(model.minimumPhotoCount) 张", systemImage: "checkmark.seal")
                Label("推荐 \(model.recommendedPhotoCount) 张", systemImage: "star")
            }
            .font(.caption)
            .foregroundStyle(.secondary)

            Text("按 docs/capture-protocol.md 拍摄：戴薄紧身帽、中性表情、锁定曝光，360° 覆盖并补拍头顶与后颈。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var cameraCard: some View {
        SectionCard(title: "相机", systemImage: "camera.viewfinder") {
            if !model.cameraAvailable {
                unavailableCameraContent
            } else {
                switch model.authorization {
                case .authorized:
                    authorizedCameraContent
                case .notDetermined:
                    HStack(spacing: 10) {
                        ProgressView()
                        Text("正在请求相机权限…")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity, minHeight: 120)
                case .denied, .restricted:
                    deniedCameraContent
                @unknown default:
                    deniedCameraContent
                }
            }
        }
    }

    private var unavailableCameraContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: "camera.badge.ellipsis")
                    .font(.title2)
                    .foregroundStyle(.orange)
                VStack(alignment: .leading, spacing: 3) {
                    Text(isSimulator ? "模拟器：已降级为说明页" : "无可用相机：已降级为说明页")
                        .font(.subheadline.weight(.semibold))
                    Text("当前环境没有可用的后置广角相机")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Text("模拟器或没有后置相机的设备会显示本说明页：不会启动相机会话，也不会请求相机权限，更不会崩溃。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)

            VStack(spacing: 8) {
                capabilityRow(title: "实时预览与拍照", detail: "不可用", available: false)
                capabilityRow(title: "照片打包 zip", detail: "需先有照片", available: false)
                capabilityRow(title: "导入与测量", detail: "可用", available: true)
            }

            Text("请在 iPhone 真机上打开「拍摄」页，允许相机权限后验证预览、计数与导出。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var authorizedCameraContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            ZStack(alignment: .bottom) {
                CameraPreviewView(session: model.session)
                    .frame(height: 420)
                    .background(Color.black)

                if !model.isSessionRunning {
                    VStack(spacing: 8) {
                        ProgressView()
                            .tint(.white)
                        Text(model.cameraError == nil ? "正在启动相机…" : "相机不可用")
                            .font(.caption)
                            .foregroundStyle(.white)
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color.black.opacity(0.55))
                }

                countBadge
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                    .padding(12)
                    .allowsHitTesting(false)

                shutterButton
                    .padding(.bottom, 18)
            }
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))

            if let cameraError = model.cameraError {
                NoticeBanner(style: .error, title: "相机错误", message: cameraError)
            } else if let captureError = model.captureError {
                NoticeBanner(style: .error, title: "拍摄失败", message: captureError)
            } else {
                Text("后置广角 1× · 仅竖屏 · JPEG · 照片只写入 App 沙盒")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var countBadge: some View {
        HStack(spacing: 6) {
            Image(systemName: "photo.stack")
            Text("已拍 \(model.photoCount) / 推荐 \(model.recommendedPhotoCount)")
                .monospacedDigit()
        }
        .font(.caption.weight(.semibold))
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(.ultraThinMaterial, in: Capsule())
    }

    private var shutterButton: some View {
        Button {
            model.capturePhoto()
        } label: {
            ZStack {
                Circle()
                    .strokeBorder(Color.white.opacity(0.92), lineWidth: 4)
                    .frame(width: 74, height: 74)
                Circle()
                    .fill(Color.white.opacity(model.canCapture ? 0.95 : 0.35))
                    .frame(width: 60, height: 60)
                if model.isCapturing {
                    ProgressView()
                        .tint(.black)
                }
            }
            .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .disabled(!model.canCapture)
        .accessibilityLabel("拍照")
    }

    private var deniedCameraContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            NoticeBanner(
                style: .warning,
                title: "相机权限不可用",
                message: "拍摄头部照片需要相机权限。没有权限时不会启动相机会话；授权后回到本页会自动启动。"
            )

            Button {
                if let url = URL(string: UIApplication.openSettingsURLString) {
                    openURL(url)
                }
            } label: {
                Label("打开设置", systemImage: "gearshape")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
        }
    }

    private var sessionCard: some View {
        SectionCard(title: "本次拍摄", systemImage: "photo.stack") {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .firstTextBaseline) {
                    Text("已拍 \(model.photoCount) / 推荐 \(model.recommendedPhotoCount)")
                        .font(.headline)
                        .monospacedDigit()
                    Spacer()
                    if model.photoCount >= model.minimumPhotoCount {
                        Label("已达最低", systemImage: "checkmark.circle.fill")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.green)
                    } else {
                        Text("还差 \(model.minimumPhotoCount - model.photoCount) 张")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.orange)
                    }
                }

                ProgressView(
                    value: Double(min(model.photoCount, model.recommendedPhotoCount)),
                    total: Double(model.recommendedPhotoCount)
                )
                .tint(model.photoCount >= model.minimumPhotoCount ? .green : .accentColor)

                Text("推荐 \(model.recommendedPhotoCount) 张，超过后可继续拍；最低 \(model.minimumPhotoCount) 张才能导出。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                if let sessionID = model.sessionID {
                    HStack(spacing: 6) {
                        Image(systemName: "folder")
                        Text(sessionID)
                            .monospaced()
                        if let latestPhotoName = model.latestPhotoName {
                            Spacer()
                            Text(latestPhotoName)
                        }
                    }
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .textSelection(.enabled)
                }

                Divider()
                notesEditor
                Divider()
                exportControls

                if model.canDeleteSession {
                    Button(role: .destructive) {
                        isNotesFocused = false
                        isConfirmingDelete = true
                    } label: {
                        Label("删除本次拍摄", systemImage: "trash")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }
            }
        }
    }

    private var notesEditor: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("备注（可选）")
                    .font(.subheadline.weight(.semibold))
                Spacer()
                Text("\(model.notes.count)/200")
                    .font(.caption)
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
            }

            TextField("例如标尺长度、帽型、补拍说明", text: $model.notes, axis: .vertical)
                .lineLimit(2...4)
                .textFieldStyle(.roundedBorder)
                .focused($isNotesFocused)
                .onChange(of: model.notes) { _, newValue in
                    if newValue.count > 200 {
                        model.notes = String(newValue.prefix(200))
                    }
                }

            Text("备注会写入 manifest.json 的 notes 字段，最多 200 字。")
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
    }

    @ViewBuilder
    private var exportControls: some View {
        Button {
            isNotesFocused = false
            Task { await model.exportSession() }
        } label: {
            HStack(spacing: 8) {
                if model.isExporting {
                    ProgressView()
                        .tint(.white)
                }
                Label(
                    model.exportURL == nil ? "完成并导出" : "重新导出",
                    systemImage: "archivebox"
                )
            }
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(.borderedProminent)
        .disabled(!model.canExport)

        if model.photoCount < model.minimumPhotoCount {
            Text("达到最低 \(model.minimumPhotoCount) 张后才能导出；当前还差 \(model.minimumPhotoCount - model.photoCount) 张。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }

        if let exportError = model.exportError {
            NoticeBanner(style: .error, title: "导出失败", message: exportError)
        }

        if let exportURL = model.exportURL {
            NoticeBanner(
                style: .success,
                title: "已生成 zip",
                message: "\(exportURL.lastPathComponent) 已保存在 App 沙盒的 Exports 目录。"
            )

            ShareLink(item: exportURL) {
                Label("分享 zip", systemImage: "square.and.arrow.up")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)

            Text("zip 含 \(model.photoCount) 张照片与 manifest.json；分享去向由你决定。新增照片或修改备注后请重新导出。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var privacyCard: some View {
        SectionCard(title: "隐私与流程", systemImage: "lock.shield") {
            VStack(alignment: .leading, spacing: 8) {
                privacyRow("照片只保存在 App 沙盒的 Documents/Captures/<会话>/ 中，不写入系统相册，也不请求照片库权限。")
                privacyRow("导出 zip 由你通过系统分享面板决定去向；App 不自动上传、不登录、不做人脸识别。")
                privacyRow("上传到电脑后，在桌面用 headmeasure reconstruct（COLMAP）本地重建；手机端不计算头围。")
                privacyRow("拍摄前请按采集协议说明用途、取得受试者同意；帽子和标尺要求见 docs/capture-protocol.md。")
            }
        }
    }

    private func capabilityRow(title: String, detail: String, available: Bool) -> some View {
        HStack(spacing: 10) {
            Image(systemName: available ? "checkmark.circle.fill" : "xmark.circle.fill")
                .foregroundStyle(available ? .green : .secondary)
            Text(title)
                .font(.footnote)
            Spacer()
            Text(detail)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }

    private func privacyRow(_ text: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "checkmark.shield")
                .font(.caption)
                .foregroundStyle(.green)
                .frame(width: 18)
                .padding(.top, 2)
            Text(text)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
