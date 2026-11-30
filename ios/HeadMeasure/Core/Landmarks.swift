import CoreFoundation
import Foundation

/// Anatomical points in the file's own units.
struct Landmarks: Sendable, Equatable {
    let vertex: Vector3
    let menton: Vector3
    let glabella: Vector3
    let opisthocranion: Vector3
    let leftPupil: Vector3
    let rightPupil: Vector3
    let leftTragus: Vector3
    let rightTragus: Vector3
    let leftEuryon: Vector3?
    let rightEuryon: Vector3?

    static let requiredKeys: [String] = [
        "vertex",
        "menton",
        "glabella",
        "opisthocranion",
        "left_pupil",
        "right_pupil",
        "left_tragus",
        "right_tragus"
    ]

    static let optionalKeys: [String] = ["left_euryon", "right_euryon"]

    static let allowedKeys: Set<String> = Set(requiredKeys + optionalKeys)

    /// Head landmarks checked against the mesh surface. Pupils are intentionally excluded.
    var headLandmarkPoints: [(key: String, point: Vector3)] {
        var points: [(key: String, point: Vector3)] = [
            ("vertex", vertex),
            ("menton", menton),
            ("glabella", glabella),
            ("opisthocranion", opisthocranion),
            ("left_tragus", leftTragus),
            ("right_tragus", rightTragus)
        ]
        if let leftEuryon {
            points.append(("left_euryon", leftEuryon))
        }
        if let rightEuryon {
            points.append(("right_euryon", rightEuryon))
        }
        return points
    }

    func scaled(by factor: Double) -> Landmarks {
        Landmarks(
            vertex: vertex * factor,
            menton: menton * factor,
            glabella: glabella * factor,
            opisthocranion: opisthocranion * factor,
            leftPupil: leftPupil * factor,
            rightPupil: rightPupil * factor,
            leftTragus: leftTragus * factor,
            rightTragus: rightTragus * factor,
            leftEuryon: leftEuryon.map { $0 * factor },
            rightEuryon: rightEuryon.map { $0 * factor }
        )
    }
}

struct LandmarksFile: Sendable {
    let schemaVersion: String
    let unit: LengthUnit
    let landmarks: Landmarks
}

/// Validates against the shape of `schema/landmarks.schema.json` and reports readable errors.
enum LandmarksLoader {
    static func load(url: URL) throws -> LandmarksFile {
        let accessed = url.startAccessingSecurityScopedResource()
        defer {
            if accessed {
                url.stopAccessingSecurityScopedResource()
            }
        }
        let data = try Data(contentsOf: url)
        return try load(data: data)
    }

    static func load(data: Data) throws -> LandmarksFile {
        let rootObject: Any
        do {
            rootObject = try JSONSerialization.jsonObject(with: data)
        } catch {
            throw HeadMeasureError.malformedLandmarks("JSON 解析失败：\(error.localizedDescription)")
        }
        guard let root = rootObject as? [String: Any] else {
            throw HeadMeasureError.malformedLandmarks("根节点必须是对象。")
        }

        let allowedTopLevelKeys: Set<String> = ["schema_version", "unit", "landmarks"]
        let unknownTopLevelKeys = Set(root.keys).subtracting(allowedTopLevelKeys)
        guard unknownTopLevelKeys.isEmpty else {
            throw HeadMeasureError.malformedLandmarks(
                "出现未知字段：\(unknownTopLevelKeys.sorted().joined(separator: ", "))。"
            )
        }

        guard let schemaVersion = root["schema_version"] as? String else {
            throw HeadMeasureError.malformedLandmarks("缺少字符串字段 schema_version。")
        }
        guard schemaVersion == "1.0" else {
            throw HeadMeasureError.malformedLandmarks("不支持的 schema_version：\(schemaVersion)。")
        }

        guard let unitString = root["unit"] as? String else {
            throw HeadMeasureError.malformedLandmarks("缺少字符串字段 unit。")
        }
        guard let unit = LengthUnit(rawValue: unitString) else {
            throw HeadMeasureError.invalidUnit(unitString)
        }

        guard let pointsObject = root["landmarks"] as? [String: Any] else {
            throw HeadMeasureError.malformedLandmarks("landmarks 必须是对象。")
        }

        let presentKeys = Set(pointsObject.keys)
        let unknownKeys = presentKeys.subtracting(Landmarks.allowedKeys)
        guard unknownKeys.isEmpty else {
            throw HeadMeasureError.malformedLandmarks(
                "出现未知 landmark：\(unknownKeys.sorted().joined(separator: ", "))。"
            )
        }
        let missingKeys = Landmarks.requiredKeys.filter { pointsObject[$0] == nil }
        guard missingKeys.isEmpty else {
            throw HeadMeasureError.missingLandmark(missingKeys.joined(separator: ", "))
        }

        func point(_ key: String) throws -> Vector3 {
            guard let rawValue = pointsObject[key] else {
                throw HeadMeasureError.missingLandmark(key)
            }
            guard let rawArray = rawValue as? [Any] else {
                throw HeadMeasureError.invalidLandmark(key, "必须是长度为 3 的数字数组。")
            }
            guard rawArray.count == 3 else {
                throw HeadMeasureError.invalidLandmark(key, "必须包含 3 个数字。")
            }
            var values: [Double] = []
            values.reserveCapacity(3)
            for rawComponent in rawArray {
                guard
                    let number = rawComponent as? NSNumber,
                    CFGetTypeID(number as CFTypeRef) != CFBooleanGetTypeID()
                else {
                    throw HeadMeasureError.invalidLandmark(key, "坐标必须是数字。")
                }
                let value = number.doubleValue
                guard value.isFinite else {
                    throw HeadMeasureError.invalidLandmark(key, "坐标必须是有限数字。")
                }
                values.append(value)
            }
            return Vector3(x: values[0], y: values[1], z: values[2])
        }

        let landmarks = Landmarks(
            vertex: try point("vertex"),
            menton: try point("menton"),
            glabella: try point("glabella"),
            opisthocranion: try point("opisthocranion"),
            leftPupil: try point("left_pupil"),
            rightPupil: try point("right_pupil"),
            leftTragus: try point("left_tragus"),
            rightTragus: try point("right_tragus"),
            leftEuryon: presentKeys.contains("left_euryon") ? try point("left_euryon") : nil,
            rightEuryon: presentKeys.contains("right_euryon") ? try point("right_euryon") : nil
        )

        return LandmarksFile(schemaVersion: schemaVersion, unit: unit, landmarks: landmarks)
    }
}
