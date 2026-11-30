import ARKit
import Foundation
import SceneKit
import SwiftUI

@MainActor
final class FaceCaptureModel: ObservableObject {
    @Published private(set) var faceDetected = false
    @Published private(set) var trackingLabel = "等待面部"
    @Published private(set) var statusMessage = "正在启动面部追踪，请将面部置于画面中央。"
    @Published private(set) var errorMessage: String?

    func update(tracked: Bool, trackingLabel: String, statusMessage: String) {
        faceDetected = tracked
        self.trackingLabel = trackingLabel
        self.statusMessage = statusMessage
        errorMessage = nil
    }

    func reportFailure(_ message: String) {
        faceDetected = false
        trackingLabel = "不可用"
        statusMessage = "AR 会话失败。"
        errorMessage = message
    }

    func reportInterruption() {
        faceDetected = false
        trackingLabel = "已中断"
        statusMessage = "AR 会话被中断，回到前台后会自动恢复。"
    }

    func reportResume() {
        faceDetected = false
        trackingLabel = "恢复中"
        statusMessage = "正在恢复面部追踪，请将面部置于画面中央。"
        errorMessage = nil
    }
}

struct FaceARContainer: UIViewRepresentable {
    @ObservedObject var model: FaceCaptureModel

    func makeCoordinator() -> Coordinator {
        Coordinator(model: model)
    }

    func makeUIView(context: Context) -> ARSCNView {
        let sceneView = ARSCNView(frame: .zero)
        sceneView.delegate = context.coordinator
        sceneView.automaticallyUpdatesLighting = true
        sceneView.antialiasingMode = .multisampling2X
        sceneView.scene = SCNScene()

        guard ARFaceTrackingConfiguration.isSupported else {
            return sceneView
        }

        let configuration = ARFaceTrackingConfiguration()
        configuration.maximumNumberOfTrackedFaces = 1
        sceneView.session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
        return sceneView
    }

    func updateUIView(_ uiView: ARSCNView, context: Context) {}

    static func dismantleUIView(_ uiView: ARSCNView, coordinator: Coordinator) {
        uiView.session.pause()
        uiView.delegate = nil
    }

    final class Coordinator: NSObject, ARSCNViewDelegate {
        private let model: FaceCaptureModel
        private let stateLock = NSLock()
        private var lastTracked: Bool?
        private var lastLabel: String?
        private var lastMessage: String?
        private var faceTracked = false
        private var cameraTrackingLabel = "初始化中"
        private var cameraTrackingNormal = false

        init(model: FaceCaptureModel) {
            self.model = model
        }

        func renderer(_ renderer: any SCNSceneRenderer, didAdd node: SCNNode, for anchor: ARAnchor) {
            guard let faceAnchor = anchor as? ARFaceAnchor else { return }
            setFaceTracked(faceAnchor.isTracked)
            publish(fallbackMessage: "已检测到面部，正在确认追踪质量。")
        }

        func renderer(_ renderer: any SCNSceneRenderer, didUpdate node: SCNNode, for anchor: ARAnchor) {
            guard let faceAnchor = anchor as? ARFaceAnchor else { return }
            setFaceTracked(faceAnchor.isTracked)
            publish(fallbackMessage: nil)
        }

        func renderer(_ renderer: any SCNSceneRenderer, didRemove node: SCNNode, for anchor: ARAnchor) {
            guard anchor is ARFaceAnchor else { return }
            setFaceTracked(false)
            publish(fallbackMessage: "未检测到面部，请将面部置于画面中央。")
        }

        func session(_ session: ARSession, cameraDidChangeTrackingState camera: ARCamera) {
            let label = Self.label(for: camera.trackingState)
            let normal: Bool
            if case .normal = camera.trackingState {
                normal = true
            } else {
                normal = false
            }
            stateLock.lock()
            cameraTrackingLabel = label
            cameraTrackingNormal = normal
            stateLock.unlock()
            publish(fallbackMessage: nil)
        }

        func session(_ session: ARSession, didFailWithError error: Error) {
            let message = error.localizedDescription
            Task { @MainActor [model] in
                model.reportFailure(message)
            }
        }

        func sessionWasInterrupted(_ session: ARSession) {
            Task { @MainActor [model] in
                model.reportInterruption()
            }
        }

        func sessionInterruptionEnded(_ session: ARSession) {
            Task { @MainActor [model] in
                model.reportResume()
            }
        }

        private func setFaceTracked(_ tracked: Bool) {
            stateLock.lock()
            faceTracked = tracked
            stateLock.unlock()
        }

        private func publish(fallbackMessage: String?) {
            stateLock.lock()
            let tracked = faceTracked
            let label = tracked ? cameraTrackingLabel : "未检测到"
            let message: String
            if let fallbackMessage {
                message = fallbackMessage
            } else if tracked && cameraTrackingNormal {
                message = "面部已稳定跟踪。本页只显示追踪状态，不保存画面。"
            } else if tracked {
                message = "面部已检测，但相机追踪受限；请保持光线充足、减少快速移动。"
            } else {
                message = "请将面部置于画面中央，并保持约 30–60 cm 距离。"
            }

            guard tracked != lastTracked || label != lastLabel || message != lastMessage else {
                stateLock.unlock()
                return
            }
            lastTracked = tracked
            lastLabel = label
            lastMessage = message
            stateLock.unlock()

            Task { @MainActor [model] in
                model.update(tracked: tracked, trackingLabel: label, statusMessage: message)
            }
        }

        private static func label(for state: ARCamera.TrackingState) -> String {
            switch state {
            case .normal:
                return "正常"
            case .limited(let reason):
                switch reason {
                case .initializing:
                    return "初始化中"
                case .excessiveMotion:
                    return "移动过快"
                case .insufficientFeatures:
                    return "特征不足"
                case .relocalizing:
                    return "重定位中"
                @unknown default:
                    return "受限"
                }
            case .notAvailable:
                return "不可用"
            @unknown default:
                return "未知"
            }
        }
    }
}
