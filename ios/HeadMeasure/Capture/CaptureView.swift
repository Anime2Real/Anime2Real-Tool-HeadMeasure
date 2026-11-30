import ARKit
import AVFoundation
import SwiftUI
import UIKit

struct CaptureView: View {
    @EnvironmentObject private var appModel: AppModel

    private var isSimulator: Bool {
#if targetEnvironment(simulator)
        true
#else
        false
#endif
    }

    private var faceTrackingSupported: Bool {
        ARFaceTrackingConfiguration.isSupported
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    NoticeBanner(
                        style: .warning,
                        title: "ARKit 只覆盖面部，不能测量头壳",
                        message: "ARFaceTrackingConfiguration 只采集面部、眼睛与耳前区域，不包含后脑和头顶。头围、头宽、头高必须导入全头网格（OBJ + landmarks JSON）后计算；本页不会生成测量报告。"
                    )

                    if isSimulator {
                        simulatorFallbackCard
                    } else if !faceTrackingSupported {
                        unsupportedDeviceCard
                    } else {
                        FaceCapturePanel()
                    }

                    purposeCard
                    privacyCard

                    Button {
                        appModel.selectedTab = .importFile
                    } label: {
                        Label("前往导入全头网格", systemImage: "square.and.arrow.down")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }
                .padding(.horizontal, 16)
                .padding(.top, 16)
                .padding(.bottom, 32)
            }
            .background(ScreenBackground())
            .navigationTitle("面部追踪")
        }
    }

    private var simulatorFallbackCard: some View {
        SectionCard(title: "模拟器：已降级为说明页", systemImage: "iphone.slash", tint: .orange) {
            Text("模拟器没有 TrueDepth 相机，ARKit 面部会话不会启动。App 会在这里显示说明，不会调用相机，也不会崩溃。")
                .font(.subheadline)
                .fixedSize(horizontal: false, vertical: true)

            VStack(spacing: 8) {
                capabilityRow(title: "ARKit 面部追踪", detail: "不可用", available: false)
                capabilityRow(title: "全头网格导入与测量", detail: "可用", available: true)
            }

            Text("请在带 TrueDepth 相机的真机上验证 Capture。头壳尺寸仍然通过「导入」计算。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var unsupportedDeviceCard: some View {
        SectionCard(title: "此设备不支持面部追踪", systemImage: "faceid", tint: .orange) {
            Text("ARFaceTrackingConfiguration 需要带 TrueDepth 相机（Face ID）的设备。当前设备会安全降级为说明页，不会启动 AR 会话。")
                .font(.subheadline)
                .fixedSize(horizontal: false, vertical: true)

            VStack(spacing: 8) {
                capabilityRow(title: "ARKit 面部追踪", detail: "不可用", available: false)
                capabilityRow(title: "全头网格导入与测量", detail: "可用", available: true)
            }

            Text("头围、头宽、头高不依赖 ARKit 面部追踪；请使用导入的全头网格。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var purposeCard: some View {
        SectionCard(title: "v0.1 的采集范围", systemImage: "scope") {
            Text("本页用于检查设备的 TrueDepth 相机与 ARKit 面部追踪是否工作，为 v0.2 的全头采集流程做准备。")
                .font(.subheadline)
                .fixedSize(horizontal: false, vertical: true)

            VStack(alignment: .leading, spacing: 6) {
                Label("面部追踪状态与 AR 会话提示", systemImage: "checkmark.circle")
                Label("不输出面部网格、不生成测量值", systemImage: "xmark.circle")
                Label("头围 / 头宽 / 头高需要全头网格", systemImage: "cube.transparent")
            }
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
    }

    private var privacyCard: some View {
        SectionCard(title: "隐私", systemImage: "lock.shield") {
            Text("相机画面由 ARKit 在设备本地处理。本页不保存照片、视频、面部网格或追踪数据，也不会上传。切到后台时系统会中断 AR 会话。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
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
}

private struct FaceCapturePanel: View {
    @StateObject private var model = FaceCaptureModel()
    @State private var authorization = AVCaptureDevice.authorizationStatus(for: .video)
    @Environment(\.openURL) private var openURL

    var body: some View {
        SectionCard(title: "ARKit 面部追踪", systemImage: "faceid") {
            switch authorization {
            case .authorized:
                authorizedContent
            case .notDetermined:
                HStack(spacing: 10) {
                    ProgressView()
                    Text("正在请求相机权限…")
                        .font(.subheadline)
                }
                .frame(maxWidth: .infinity, minHeight: 120)
            case .denied, .restricted:
                permissionDeniedContent
            @unknown default:
                permissionDeniedContent
            }
        }
        .task {
            await requestAccessIfNeeded()
        }
    }

    private var authorizedContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            ZStack(alignment: .topLeading) {
                FaceARContainer(model: model)
                    .frame(height: 380)
                    .background(Color.black)
                    .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))

                HStack(spacing: 6) {
                    Circle()
                        .fill(model.faceDetected ? Color.green : Color.orange)
                        .frame(width: 8, height: 8)
                    Text(model.trackingLabel)
                        .font(.caption.weight(.semibold))
                        .monospacedDigit()
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(.ultraThinMaterial, in: Capsule())
                .padding(12)
            }
            .overlay(alignment: .bottom) {
                Text("保持面部在画面中央 · 仅显示追踪状态，不保存画面")
                    .font(.caption2)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 6)
                    .background(.ultraThinMaterial, in: Capsule())
                    .padding(12)
            }

            HStack(alignment: .top, spacing: 8) {
                Image(systemName: model.faceDetected ? "face.smiling" : "face.dashed")
                    .foregroundStyle(model.faceDetected ? .green : .secondary)
                Text(model.statusMessage)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            if let errorMessage = model.errorMessage {
                NoticeBanner(style: .error, title: "AR 会话错误", message: errorMessage)
            }
        }
    }

    private var permissionDeniedContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            NoticeBanner(
                style: .warning,
                title: "相机权限不可用",
                message: "AR 面部追踪需要相机权限。请在系统设置中允许本 App 使用相机；没有权限时本页不会启动 AR 会话。"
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

    @MainActor
    private func requestAccessIfNeeded() async {
        guard authorization == .notDetermined else { return }
        let granted = await AVCaptureDevice.requestAccess(for: .video)
        authorization = granted ? .authorized : .denied
    }
}
