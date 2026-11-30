import AVFoundation
import SwiftUI
import UIKit

enum PhotoCaptureError: LocalizedError {
    case cameraUnavailable
    case configurationFailed(String)
    case storageUnavailable
    case invalidPhotoCount(required: Int, actual: Int)
    case archiveFailed(String)

    var errorDescription: String? {
        switch self {
        case .cameraUnavailable:
            return "没有可用的后置广角相机。"
        case .configurationFailed(let message):
            return message
        case .storageUnavailable:
            return "无法访问 App 文档目录。"
        case .invalidPhotoCount(let required, let actual):
            return "照片数量不足：至少需要 \(required) 张，当前 \(actual) 张。"
        case .archiveFailed(let message):
            return message
        }
    }
}

@MainActor
final class PhotoCamera {
    let session: AVCaptureSession
    let isAvailable: Bool

    private let device: AVCaptureDevice?
    private let output = AVCapturePhotoOutput()
    private let runner: CaptureSessionRunner
    private var isConfigured = false
    private var isRunning = false
    private var activeProcessors: [PhotoCaptureProcessor] = []

    init() {
        let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .back)
        let session = AVCaptureSession()
        self.device = device
        self.session = session
        self.runner = CaptureSessionRunner(session: session)
        self.isAvailable = device != nil
    }

    func configureIfNeeded() throws {
        guard !isConfigured else { return }
        guard let device else {
            throw PhotoCaptureError.cameraUnavailable
        }

        let input: AVCaptureDeviceInput
        do {
            input = try AVCaptureDeviceInput(device: device)
        } catch {
            throw PhotoCaptureError.configurationFailed("无法打开后置相机：\(error.localizedDescription)")
        }

        session.beginConfiguration()
        session.sessionPreset = .photo

        guard session.canAddInput(input) else {
            session.commitConfiguration()
            throw PhotoCaptureError.configurationFailed("无法添加相机输入。")
        }
        session.addInput(input)

        guard session.canAddOutput(output) else {
            session.removeInput(input)
            session.commitConfiguration()
            throw PhotoCaptureError.configurationFailed("无法添加照片输出。")
        }
        session.addOutput(output)
        output.maxPhotoQualityPrioritization = .quality

        if let connection = output.connection(with: .video),
           connection.isVideoRotationAngleSupported(90) {
            connection.videoRotationAngle = 90
        }

        session.commitConfiguration()
        isConfigured = true
    }

    func start() {
        guard isConfigured else { return }
        runner.start()
        isRunning = true
    }

    func stop() {
        guard isRunning else { return }
        runner.stop()
        isRunning = false
    }

    func capture(to fileURL: URL, completion: @escaping @Sendable (URL?, String?) -> Void) -> Bool {
        guard isConfigured, isRunning else { return false }

        if let connection = output.connection(with: .video),
           connection.isVideoRotationAngleSupported(90) {
            connection.videoRotationAngle = 90
        }

        let settings: AVCapturePhotoSettings
        if output.availablePhotoCodecTypes.contains(.jpeg) {
            settings = AVCapturePhotoSettings(format: [AVVideoCodecKey: AVVideoCodecType.jpeg])
        } else {
            settings = AVCapturePhotoSettings()
        }
        settings.photoQualityPrioritization = .quality

        let processor = PhotoCaptureProcessor(fileURL: fileURL) { [weak self] url, message in
            Task { @MainActor [weak self] in
                guard let self, !self.activeProcessors.isEmpty else { return }
                self.activeProcessors.removeFirst()
            }
            completion(url, message)
        }
        activeProcessors.append(processor)
        output.capturePhoto(with: settings, delegate: processor)
        return true
    }
}

private final class CaptureSessionRunner: @unchecked Sendable {
    private let session: AVCaptureSession
    private let queue = DispatchQueue(label: "com.anime2real.HeadMeasure.capture-session")

    init(session: AVCaptureSession) {
        self.session = session
    }

    func start() {
        queue.async { [self] in
            guard !session.isRunning else { return }
            session.startRunning()
        }
    }

    func stop() {
        queue.async { [self] in
            guard session.isRunning else { return }
            session.stopRunning()
        }
    }
}

private final class PhotoCaptureProcessor: NSObject, AVCapturePhotoCaptureDelegate, @unchecked Sendable {
    private let fileURL: URL
    private let completion: @Sendable (URL?, String?) -> Void
    private let lock = NSLock()
    private var hasCompleted = false

    init(fileURL: URL, completion: @escaping @Sendable (URL?, String?) -> Void) {
        self.fileURL = fileURL
        self.completion = completion
        super.init()
    }

    func photoOutput(
        _ output: AVCapturePhotoOutput,
        didFinishProcessingPhoto photo: AVCapturePhoto,
        error: Error?
    ) {
        if let error {
            finish(url: nil, message: error.localizedDescription)
            return
        }
        guard let data = photo.fileDataRepresentation() else {
            finish(url: nil, message: "无法读取照片数据。")
            return
        }
        guard data.count >= 3, data.prefix(3).elementsEqual([0xFF, 0xD8, 0xFF]) else {
            finish(url: nil, message: "相机返回的不是 JPEG 数据，已放弃保存。")
            return
        }
        do {
            try data.write(to: fileURL, options: .atomic)
            finish(url: fileURL, message: nil)
        } catch {
            finish(url: nil, message: error.localizedDescription)
        }
    }

    func photoOutput(
        _ output: AVCapturePhotoOutput,
        didFinishCaptureFor resolvedSettings: AVCaptureResolvedPhotoSettings,
        error: Error?
    ) {
        guard let error else { return }
        finish(url: nil, message: error.localizedDescription)
    }

    private func finish(url: URL?, message: String?) {
        lock.lock()
        guard !hasCompleted else {
            lock.unlock()
            return
        }
        hasCompleted = true
        lock.unlock()
        completion(url, message)
    }
}

struct CameraPreviewView: UIViewRepresentable {
    let session: AVCaptureSession

    func makeUIView(context: Context) -> CameraPreviewUIView {
        let view = CameraPreviewUIView()
        view.configure(session: session)
        return view
    }

    func updateUIView(_ uiView: CameraPreviewUIView, context: Context) {
        uiView.configure(session: session)
    }
}

final class CameraPreviewUIView: UIView {
    override class var layerClass: AnyClass {
        AVCaptureVideoPreviewLayer.self
    }

    private var previewLayer: AVCaptureVideoPreviewLayer {
        layer as! AVCaptureVideoPreviewLayer
    }

    func configure(session: AVCaptureSession) {
        if previewLayer.session !== session {
            previewLayer.session = session
        }
        previewLayer.videoGravity = .resizeAspectFill
        applyPortraitRotation()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        applyPortraitRotation()
    }

    private func applyPortraitRotation() {
        if let connection = previewLayer.connection,
           connection.isVideoRotationAngleSupported(90) {
            connection.videoRotationAngle = 90
        }
    }
}
