import Foundation

/// JSON contract from `schema/report.schema.json`.
struct MeasurementReport: Codable, Sendable, Equatable {
    struct CoordinateSystem: Codable, Sendable, Equatable {
        let x: String
        let y: String
        let z: String

        static let anatomical = CoordinateSystem(x: "subject_left", y: "up", z: "forward")
    }

    struct Source: Codable, Sendable, Equatable {
        let mesh: String
        let landmarks: String
    }

    struct Measurement: Codable, Sendable, Equatable {
        let valueMM: Double
        let method: String
        let confidence: Double

        enum CodingKeys: String, CodingKey {
            case valueMM = "value_mm"
            case method
            case confidence
        }
    }

    let schemaVersion: String
    let generatedAt: String
    let unit: String
    let coordinateSystem: CoordinateSystem
    let source: Source
    let measurements: [String: Measurement]
    let warnings: [String]

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case generatedAt = "generated_at"
        case unit
        case coordinateSystem = "coordinate_system"
        case source
        case measurements
        case warnings
    }

    init(
        schemaVersion: String = "1.0",
        generatedAt: String,
        source: Source,
        measurements: [String: Measurement],
        warnings: [String]
    ) {
        self.schemaVersion = schemaVersion
        self.generatedAt = generatedAt
        self.unit = "mm"
        self.coordinateSystem = .anatomical
        self.source = source
        self.measurements = measurements
        self.warnings = warnings
    }

    func jsonData() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        return try encoder.encode(self)
    }

    static func utcTimestamp(_ date: Date = Date()) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        return formatter.string(from: date)
    }
}

enum ReportExporter {
    static let jsonFileName = "HeadMeasure-report.json"
    static let markdownFileName = "HeadMeasure-report.md"

    static func exportJSON(_ report: MeasurementReport, to directory: URL = FileManager.default.temporaryDirectory) throws -> URL {
        let url = directory.appendingPathComponent(jsonFileName, isDirectory: false)
        try report.jsonData().write(to: url, options: .atomic)
        return url
    }

    static func exportMarkdown(_ report: MeasurementReport, to directory: URL = FileManager.default.temporaryDirectory) throws -> URL {
        let url = directory.appendingPathComponent(markdownFileName, isDirectory: false)
        try report.markdown().write(to: url, atomically: true, encoding: .utf8)
        return url
    }
}
