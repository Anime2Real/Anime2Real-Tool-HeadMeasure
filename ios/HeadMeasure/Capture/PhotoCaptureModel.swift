import AVFoundation
import Foundation
import SwiftUI

@MainActor
final class PhotoCaptureModel: ObservableObject {
    @Published private(set) var authorization = AVCaptureDevice.authorizationStatus(for: .video)
    @Published private(set) var isSessionRunning = false
    @Published private(set) var isCapturing = false
    @Published private(set) var isExporting = false
    @Published private(set) var photoFileNames: [String] = []
    @Published private(set) var sessionID: String?
    @Published private(set) var latestPhotoName: String?
    @Published private(set) var exportURL: URL?
    @Published private(set) var cameraError: String?
    @Published private(set) var captureError: String?
    @Published private(set) var exportError: String?
    @Published private(set) var sessionMode: PhotoCaptureMode?
    @Published var mode: PhotoCaptureMode = .assistant
    @Published var notes = ""

    private let camera = PhotoCamera()
    private var sessionDirectoryURL: URL?
    private var sessionStartedAt: Date?
    private var isActive = false
    private var hasRequestedAccess = false

    var session: AVCaptureSession { camera.session }
    var cameraAvailable: Bool { camera.isAvailable }
    var photoCount: Int { photoFileNames.count }
    var isModeLocked: Bool { sessionMode != nil }
    var minimumPhotoCount: Int { (sessionMode ?? mode).minimumPhotoCount }
    var recommendedPhotoCount: Int { (sessionMode ?? mode).recommendedPhotoCount }
    var canDeleteSession: Bool { sessionID != nil && !isCapturing && !isExporting }

    var canCapture: Bool {
        cameraAvailable
            && authorization == .authorized
            && isSessionRunning
            && !isCapturing
            && !isExporting
    }

    var canExport: Bool {
        photoCount >= minimumPhotoCount
            && sessionDirectoryURL != nil
            && !isCapturing
            && !isExporting
    }

    func activate() {
        authorization = AVCaptureDevice.authorizationStatus(for: .video)
        isActive = true
        startCameraIfActive()
    }

    func deactivate() {
        isActive = false
        isSessionRunning = false
        camera.stop()
    }

    func prepare() async {
        authorization = AVCaptureDevice.authorizationStatus(for: .video)
        guard cameraAvailable else { return }

        guard authorization == .notDetermined else {
            if authorization == .authorized {
                startCameraIfActive()
            }
            return
        }
        guard !hasRequestedAccess else { return }
        hasRequestedAccess = true

        let granted = await AVCaptureDevice.requestAccess(for: .video)
        authorization = granted ? .authorized : AVCaptureDevice.authorizationStatus(for: .video)
        if authorization == .authorized {
            startCameraIfActive()
        }
    }

    func capturePhoto() {
        guard canCapture else { return }
        guard let directory = ensureSessionDirectory() else { return }

        let fileName = PhotoSessionStore.photoFileName(index: photoCount + 1)
        let fileURL = directory.appendingPathComponent(fileName, isDirectory: false)
        isCapturing = true
        captureError = nil

        let didStart = camera.capture(to: fileURL) { [weak self] url, message in
            Task { @MainActor [weak self] in
                self?.finishCapture(url: url, message: message, fileName: fileName)
            }
        }

        if !didStart {
            isCapturing = false
            captureError = "相机会话尚未就绪，请稍后再试。"
        }
    }

    func exportSession() async {
        guard canExport,
              let directory = sessionDirectoryURL,
              let sessionID,
              let startedAt = sessionStartedAt else {
            return
        }

        isExporting = true
        exportError = nil
        defer { isExporting = false }

        let manifest = PhotoSessionStore.makeManifest(
            createdAt: startedAt,
            mode: sessionMode ?? mode,
            fileNames: photoFileNames,
            notes: notes.trimmingCharacters(in: .whitespacesAndNewlines)
        )

        do {
            let exportsDirectory = try PhotoSessionStore.exportsDirectory()
            let url = try await Task.detached(priority: .userInitiated) {
                try PhotoSessionStore.export(
                    sessionID: sessionID,
                    sessionDirectory: directory,
                    exportsDirectory: exportsDirectory,
                    manifest: manifest
                )
            }.value
            exportURL = url
        } catch {
            exportURL = nil
            exportError = error.localizedDescription
        }
    }

    func deleteCurrentSession() {
        guard let sessionID else { return }
        if let directory = sessionDirectoryURL {
            try? FileManager.default.removeItem(at: directory)
        }
        PhotoSessionStore.removeArchive(sessionID: sessionID)

        self.sessionID = nil
        sessionDirectoryURL = nil
        sessionStartedAt = nil
        sessionMode = nil
        photoFileNames = []
        latestPhotoName = nil
        exportURL = nil
        exportError = nil
        captureError = nil
        notes = ""
    }

    private func startCameraIfActive() {
        guard isActive, cameraAvailable, authorization == .authorized else { return }
        do {
            try camera.configureIfNeeded()
            camera.start()
            isSessionRunning = true
            cameraError = nil
        } catch {
            isSessionRunning = false
            cameraError = error.localizedDescription
        }
    }

    private func ensureSessionDirectory() -> URL? {
        if let sessionDirectoryURL {
            return sessionDirectoryURL
        }

        do {
            let root = try PhotoSessionStore.capturesDirectory()
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)

            let startedAt = Date()
            let identifier = PhotoSessionStore.makeSessionID(in: root, now: startedAt)
            let directory = try PhotoSessionStore.createSessionDirectory(in: root, sessionID: identifier)
            sessionID = identifier
            sessionDirectoryURL = directory
            sessionStartedAt = startedAt
            return directory
        } catch {
            captureError = "无法创建拍摄目录：\(error.localizedDescription)"
            return nil
        }
    }

    private func finishCapture(url: URL?, message: String?, fileName: String) {
        isCapturing = false

        guard let url, FileManager.default.fileExists(atPath: url.path) else {
            captureError = message ?? "照片写入失败，未增加计数。"
            return
        }

        removeExistingExport()
        if sessionMode == nil {
            sessionMode = mode
        }
        photoFileNames.append(fileName)
        latestPhotoName = fileName
        captureError = nil
    }

    private func removeExistingExport() {
        guard let exportURL else { return }
        try? FileManager.default.removeItem(at: exportURL)
        self.exportURL = nil
        exportError = nil
    }
}
