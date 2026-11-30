import Foundation

/// Errors surfaced to the import UI and to the report pipeline.
enum HeadMeasureError: LocalizedError, Sendable {
    case emptyMesh
    case invalidMeshIndex(Int)
    case nonFiniteVertex
    case malformedOBJ(line: Int, detail: String)
    case malformedLandmarks(String)
    case missingLandmark(String)
    case invalidLandmark(String, String)
    case invalidUnit(String)
    case degenerateLandmarks(String)
    case widthBandEmpty
    case invalidMeasurement(String)

    var errorDescription: String? {
        switch self {
        case .emptyMesh:
            return "网格为空或没有三角面。请导入包含顶点与面片的 ASCII OBJ 全头网格。"
        case .invalidMeshIndex(let index):
            return "OBJ 面片引用了越界顶点索引 \(index)。"
        case .nonFiniteVertex:
            return "OBJ 中存在非有限坐标（NaN 或无穷大），无法测量。"
        case .malformedOBJ(let line, let detail):
            return "OBJ 第 \(line) 行无法解析：\(detail)"
        case .malformedLandmarks(let detail):
            return "landmarks JSON 不符合 schema/landmarks.schema.json：\(detail)"
        case .missingLandmark(let keys):
            return "landmarks 缺少必填点：\(keys)。"
        case .invalidLandmark(let key, let detail):
            return "landmark `\(key)` 无效：\(detail)"
        case .invalidUnit(let unit):
            return "未知单位 `\(unit)`；只支持 mm、cm、m、in。"
        case .degenerateLandmarks(let detail):
            return "landmarks 几何退化：\(detail)"
        case .widthBandEmpty:
            return "头宽搜索带内没有网格顶点。请提供 left_euryon 与 right_euryon，或检查 vertex / menton / tragus 坐标。"
        case .invalidMeasurement(let detail):
            return "测量结果无效：\(detail)"
        }
    }
}
