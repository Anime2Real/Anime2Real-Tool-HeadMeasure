import Foundation

/// The six v0.1 measurements, in report order.
enum MeasurementKind: String, CaseIterable, Sendable, Identifiable {
    case headCircumference = "head_circumference"
    case headWidth = "head_width"
    case headHeight = "head_height"
    case eyeHeight = "eye_height"
    case ipd
    case headDepth = "head_depth"

    var id: String { rawValue }

    var displayName: String {
        switch self {
        case .headCircumference: return "头围"
        case .headWidth: return "头宽"
        case .headHeight: return "头高"
        case .eyeHeight: return "瞳高"
        case .ipd: return "瞳距"
        case .headDepth: return "头深"
        }
    }

    var definition: String {
        switch self {
        case .headCircumference:
            return "过 glabella 与 opisthocranion 的解剖平面与头部表面的交线周长。"
        case .headWidth:
            return "头部正面最宽处，不含耳朵；优先使用左右 euryon，否则使用耳上带顶点跨度。"
        case .headHeight:
            return "vertex 到 menton 的直线距离，不是弧长。"
        case .eyeHeight:
            return "左右瞳孔中点（pupil midpoint）到 menton 的直线距离。"
        case .ipd:
            return "左右瞳孔中心之间的直线距离。"
        case .headDepth:
            return "glabella 到 opisthocranion 的直线距离；用于辅助核对，不作为头壳主尺寸。"
        }
    }
}

/// Fixed `method` strings from docs/measurement-spec.md §5.
enum MeasurementMethod {
    static let headCircumference = "plane_section_glabella_opisthocranion"
    static let headWidthEuryon = "euryon_landmarks"
    static let headWidthTragusBand = "tragus_band_vertex_span"
    static let headHeight = "vertex_menton_distance"
    static let eyeHeight = "pupil_midpoint_menton_distance"
    static let ipd = "pupil_distance"
    static let headDepth = "glabella_opisthocranion_distance"
}
