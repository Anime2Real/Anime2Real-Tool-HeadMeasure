import Darwin
import Foundation

enum PhotoCaptureMode: String, CaseIterable, Identifiable, Sendable {
    case assistant
    case turntable

    var id: String { rawValue }

    var title: String {
        switch self {
        case .assistant: return "助手模式"
        case .turntable: return "转椅模式"
        }
    }

    var minimumPhotoCount: Int {
        switch self {
        case .assistant: return 36
        case .turntable: return 44
        }
    }

    var recommendedPhotoCount: Int {
        switch self {
        case .assistant: return 44
        case .turntable: return 80
        }
    }

    var guidance: String {
        switch self {
        case .assistant:
            return "助手持手机绕头拍摄：平视 12 张、俯视 12 张、仰视 12 张，再补拍头顶与后颈。"
        case .turntable:
            return "手机固定在三脚架上，受试者随转椅每 10° 一张，拍两圈，再补头顶 8 张。"
        }
    }
}

struct CaptureManifest: Codable, Sendable, Equatable {
    let schemaVersion: String
    let appVersion: String
    let createdAt: String
    let mode: String
    let photoCount: Int
    let minRequired: Int
    let recommended: Int
    let deviceModel: String
    let notes: String
    let files: [String]

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case appVersion = "app_version"
        case createdAt = "created_at"
        case mode
        case photoCount = "photo_count"
        case minRequired = "min_required"
        case recommended
        case deviceModel = "device_model"
        case notes
        case files
    }

    init(
        appVersion: String,
        createdAt: Date,
        mode: PhotoCaptureMode,
        photoCount: Int,
        minRequired: Int,
        recommended: Int,
        deviceModel: String,
        notes: String,
        files: [String]
    ) {
        self.schemaVersion = "1.0"
        self.appVersion = appVersion
        self.createdAt = PhotoSessionStore.utcTimestamp(createdAt)
        self.mode = mode.rawValue
        self.photoCount = photoCount
        self.minRequired = minRequired
        self.recommended = recommended
        self.deviceModel = deviceModel
        self.notes = notes
        self.files = files
    }

    func jsonData() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes]
        return try encoder.encode(self)
    }
}

enum PhotoSessionStore {
    static let manifestFileName = "manifest.json"

    static var appVersion: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.1.0"
    }

    static var deviceModel: String {
        var systemInfo = utsname()
        uname(&systemInfo)
        return withUnsafePointer(to: &systemInfo.machine) {
            $0.withMemoryRebound(to: CChar.self, capacity: 1) {
                String(cString: $0)
            }
        }
    }

    static func utcTimestamp(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        return formatter.string(from: date)
    }

    static func documentsDirectory() throws -> URL {
        guard let url = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else {
            throw PhotoCaptureError.storageUnavailable
        }
        return url
    }

    static func capturesDirectory() throws -> URL {
        try documentsDirectory().appendingPathComponent("Captures", isDirectory: true)
    }

    static func exportsDirectory() throws -> URL {
        try documentsDirectory().appendingPathComponent("Exports", isDirectory: true)
    }

    /// Session ids use local time and keep the `yyyyMMdd-HHmmss` shape, shifting by
    /// whole seconds only when a directory with that name already exists.
    static func makeSessionID(in root: URL, now: Date = Date()) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.timeZone = .current
        formatter.dateFormat = "yyyyMMdd-HHmmss"

        var candidate = now
        var identifier = formatter.string(from: candidate)
        var attempts = 0
        while attempts < 120,
              FileManager.default.fileExists(
                  atPath: root.appendingPathComponent(identifier, isDirectory: true).path
              ) {
            candidate = candidate.addingTimeInterval(1)
            identifier = formatter.string(from: candidate)
            attempts += 1
        }
        return identifier
    }

    static func createSessionDirectory(in root: URL, sessionID: String) throws -> URL {
        let directory = root.appendingPathComponent(sessionID, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return directory
    }

    static func photoFileName(index: Int) -> String {
        String(format: "photo_%04ld.jpg", locale: Locale(identifier: "en_US_POSIX"), index)
    }

    static func makeManifest(
        createdAt: Date,
        mode: PhotoCaptureMode,
        fileNames: [String],
        notes: String
    ) -> CaptureManifest {
        CaptureManifest(
            appVersion: appVersion,
            createdAt: createdAt,
            mode: mode,
            photoCount: fileNames.count,
            minRequired: mode.minimumPhotoCount,
            recommended: mode.recommendedPhotoCount,
            deviceModel: deviceModel,
            notes: notes,
            files: fileNames
        )
    }

    static func writeManifest(_ manifest: CaptureManifest, to sessionDirectory: URL) throws {
        let url = sessionDirectory.appendingPathComponent(manifestFileName, isDirectory: false)
        try manifest.jsonData().write(to: url, options: .atomic)
    }

    static func export(
        sessionID: String,
        sessionDirectory: URL,
        exportsDirectory: URL,
        manifest: CaptureManifest
    ) throws -> URL {
        try writeManifest(manifest, to: sessionDirectory)
        try FileManager.default.createDirectory(at: exportsDirectory, withIntermediateDirectories: true)

        let destination = exportsDirectory.appendingPathComponent("\(sessionID).zip", isDirectory: false)
        if FileManager.default.fileExists(atPath: destination.path) {
            try FileManager.default.removeItem(at: destination)
        }

        // Stage the session as `Captures/<session-id>/` so the archive keeps the
        // layout promised by docs/ios-photo-capture-spec.md. Hard links avoid
        // copying the JPEG payloads; fall back to a copy if linking fails.
        let stagingRoot = FileManager.default.temporaryDirectory
            .appendingPathComponent("HeadMeasure-export-\(UUID().uuidString)", isDirectory: true)
        let stagedCaptures = stagingRoot.appendingPathComponent("Captures", isDirectory: true)
        let stagedSession = stagedCaptures.appendingPathComponent(sessionID, isDirectory: true)
        try FileManager.default.createDirectory(at: stagedSession, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: stagingRoot) }

        let stagedNames = manifest.files + [manifestFileName]
        for name in stagedNames {
            let source = sessionDirectory.appendingPathComponent(name, isDirectory: false)
            let staged = stagedSession.appendingPathComponent(name, isDirectory: false)
            do {
                try FileManager.default.linkItem(at: source, to: staged)
            } catch {
                try FileManager.default.copyItem(at: source, to: staged)
            }
        }

        var coordinationError: NSError?
        var copyError: Error?
        var didProduceArchive = false

        NSFileCoordinator().coordinate(
            readingItemAt: stagedCaptures,
            options: [.forUploading],
            error: &coordinationError
        ) { archiveURL in
            didProduceArchive = true
            do {
                try FileManager.default.copyItem(at: archiveURL, to: destination)
            } catch {
                copyError = error
            }
        }

        if let coordinationError {
            throw coordinationError
        }
        guard didProduceArchive else {
            throw PhotoCaptureError.archiveFailed("系统没有返回压缩包。")
        }
        if let copyError {
            throw copyError
        }
        guard FileManager.default.fileExists(atPath: destination.path) else {
            throw PhotoCaptureError.archiveFailed("zip 文件写入失败。")
        }
        return destination
    }

    static func removeArchive(sessionID: String) {
        guard let exportsDirectory = try? exportsDirectory() else { return }
        try? FileManager.default.removeItem(
            at: exportsDirectory.appendingPathComponent("\(sessionID).zip", isDirectory: false)
        )
    }
}
