import Foundation

/// Units allowed by `schema/landmarks.schema.json`.
enum LengthUnit: String, CaseIterable, Codable, Sendable, Identifiable {
    case millimeter = "mm"
    case centimeter = "cm"
    case meter = "m"
    case inch = "in"

    var id: String { rawValue }

    var millimetersPerUnit: Double {
        switch self {
        case .millimeter: return 1
        case .centimeter: return 10
        case .meter: return 1_000
        case .inch: return 25.4
        }
    }

    var displayName: String {
        switch self {
        case .millimeter: return "毫米 (mm)"
        case .centimeter: return "厘米 (cm)"
        case .meter: return "米 (m)"
        case .inch: return "英寸 (in)"
        }
    }
}
