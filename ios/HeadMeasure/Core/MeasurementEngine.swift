import Foundation

/// Swift implementation of the six v0.1 measurements in docs/measurement-spec.md.
enum MeasurementEngine {
    static func measure(
        mesh rawMesh: Mesh,
        landmarks rawLandmarks: Landmarks,
        unit: LengthUnit,
        declaredUnit: LengthUnit,
        meshName: String,
        landmarksName: String,
        now: Date = Date()
    ) throws -> MeasurementReport {
        guard rawMesh.triangleCount > 0 else { throw HeadMeasureError.emptyMesh }

        let factor = unit.millimetersPerUnit
        let mesh = rawMesh.scaled(by: factor)
        let landmarks = rawLandmarks.scaled(by: factor)
        let diagonal = mesh.boundingBoxDiagonal

        var warnings: [String] = []
        if unit != declaredUnit {
            warnings.append(
                "Unit override: both files were interpreted as \(unit.rawValue); the landmarks file declares \(declaredUnit.rawValue)."
            )
        }

        let baseConfidence = mesh.isWatertight ? 0.9 : 0.75
        let farThreshold = max(10.0, 0.02 * diagonal)
        var farLandmarks: Set<String> = []
        for (key, point) in landmarks.headLandmarkPoints {
            let distance = mesh.distanceToSurface(from: point)
            guard distance.isFinite else {
                throw HeadMeasureError.invalidMeasurement("无法计算 `\(key)` 到网格表面的距离。")
            }
            if distance > farThreshold {
                farLandmarks.insert(key)
                warnings.append(
                    "Landmark '\(key)' is \(Self.formatOneDecimal(distance)) mm from the mesh surface (threshold \(Self.formatOneDecimal(farThreshold)) mm)."
                )
            }
        }

        let circumference = try circumferenceValue(
            mesh: mesh,
            landmarks: landmarks,
            diagonal: diagonal
        )
        var circumferenceConfidence = baseConfidence
        for dependency in ["glabella", "opisthocranion"] where farLandmarks.contains(dependency) {
            circumferenceConfidence *= 0.8
        }
        if !circumference.closed {
            circumferenceConfidence *= 0.6
            warnings.append(
                "head_circumference: plane section has no closed loop; used total segment length and reduced confidence"
            )
        }

        let width = try widthValue(mesh: mesh, landmarks: landmarks)
        var widthConfidence = width.usesEuryon ? 0.95 : 0.85
        let widthDependencies = width.usesEuryon
            ? ["left_euryon", "right_euryon"]
            : ["vertex", "menton", "left_tragus", "right_tragus"]
        for dependency in widthDependencies where farLandmarks.contains(dependency) {
            widthConfidence *= 0.8
        }

        let headHeight = try finite(
            landmarks.vertex.distance(to: landmarks.menton),
            name: "头高"
        )
        var headHeightConfidence = baseConfidence
        for dependency in ["vertex", "menton"] where farLandmarks.contains(dependency) {
            headHeightConfidence *= 0.8
        }

        let pupilMidpoint = Vector3.midpoint(landmarks.leftPupil, landmarks.rightPupil)
        let eyeHeight = try finite(
            pupilMidpoint.distance(to: landmarks.menton),
            name: "瞳高"
        )
        var eyeHeightConfidence = baseConfidence
        for dependency in ["menton"] where farLandmarks.contains(dependency) {
            eyeHeightConfidence *= 0.8
        }

        let ipd = try finite(
            landmarks.leftPupil.distance(to: landmarks.rightPupil),
            name: "瞳距"
        )
        let ipdConfidence = baseConfidence

        let headDepth = try finite(
            landmarks.glabella.distance(to: landmarks.opisthocranion),
            name: "头深"
        )
        var headDepthConfidence = baseConfidence
        for dependency in ["glabella", "opisthocranion"] where farLandmarks.contains(dependency) {
            headDepthConfidence *= 0.8
        }

        let measurements: [String: MeasurementReport.Measurement] = [
            MeasurementKind.headCircumference.rawValue: .init(
                valueMM: Self.roundedValue(circumference.valueMM),
                method: MeasurementMethod.headCircumference,
                confidence: Self.roundedConfidence(circumferenceConfidence)
            ),
            MeasurementKind.headWidth.rawValue: .init(
                valueMM: Self.roundedValue(width.valueMM),
                method: width.usesEuryon
                    ? MeasurementMethod.headWidthEuryon
                    : MeasurementMethod.headWidthTragusBand,
                confidence: Self.roundedConfidence(widthConfidence)
            ),
            MeasurementKind.headHeight.rawValue: .init(
                valueMM: Self.roundedValue(headHeight),
                method: MeasurementMethod.headHeight,
                confidence: Self.roundedConfidence(headHeightConfidence)
            ),
            MeasurementKind.eyeHeight.rawValue: .init(
                valueMM: Self.roundedValue(eyeHeight),
                method: MeasurementMethod.eyeHeight,
                confidence: Self.roundedConfidence(eyeHeightConfidence)
            ),
            MeasurementKind.ipd.rawValue: .init(
                valueMM: Self.roundedValue(ipd),
                method: MeasurementMethod.ipd,
                confidence: Self.roundedConfidence(ipdConfidence)
            ),
            MeasurementKind.headDepth.rawValue: .init(
                valueMM: Self.roundedValue(headDepth),
                method: MeasurementMethod.headDepth,
                confidence: Self.roundedConfidence(headDepthConfidence)
            )
        ]

        return MeasurementReport(
            generatedAt: MeasurementReport.utcTimestamp(now),
            source: MeasurementReport.Source(mesh: meshName, landmarks: landmarksName),
            measurements: measurements,
            warnings: warnings
        )
    }

    // MARK: - Head circumference

    private struct CircumferenceResult {
        let valueMM: Double
        let closed: Bool
    }

    private struct RawSegment {
        let a: Vector3
        let b: Vector3
    }

    private struct CanonicalSegment {
        let a: Int
        let b: Int
    }

    private struct PointPair: Hashable {
        let a: Int
        let b: Int
    }

    private struct Cell: Hashable {
        let x: Int64
        let y: Int64
        let z: Int64
    }

    /// Clusters intersection endpoints within the spec's stitching tolerance.
    fileprivate struct PointGrid {
        let tolerance: Double
        private(set) var points: [Vector3] = []
        private var buckets: [Cell: [Int]] = [:]

        init(tolerance: Double) {
            self.tolerance = tolerance
        }

        mutating func index(for point: Vector3) -> Int {
            let cell = cellCoordinate(for: point)
            if let cell {
                for dx in -1...1 {
                    for dy in -1...1 {
                        for dz in -1...1 {
                            let neighbor = Cell(
                                x: cell.x + Int64(dx),
                                y: cell.y + Int64(dy),
                                z: cell.z + Int64(dz)
                            )
                            guard let candidates = buckets[neighbor] else { continue }
                            for candidate in candidates where points[candidate].distance(to: point) <= tolerance {
                                return candidate
                            }
                        }
                    }
                }
            }

            let index = points.count
            points.append(point)
            if let cell {
                buckets[cell, default: []].append(index)
            }
            return index
        }

        private func cellCoordinate(for point: Vector3) -> Cell? {
            let size = tolerance
            let scaledX = (point.x / size).rounded(.down)
            let scaledY = (point.y / size).rounded(.down)
            let scaledZ = (point.z / size).rounded(.down)
            guard
                scaledX >= Double(Int64.min), scaledX <= Double(Int64.max),
                scaledY >= Double(Int64.min), scaledY <= Double(Int64.max),
                scaledZ >= Double(Int64.min), scaledZ <= Double(Int64.max)
            else {
                return nil
            }
            return Cell(x: Int64(scaledX), y: Int64(scaledY), z: Int64(scaledZ))
        }
    }

    private static func circumferenceValue(
        mesh: Mesh,
        landmarks: Landmarks,
        diagonal: Double
    ) throws -> CircumferenceResult {
        let axis = landmarks.opisthocranion - landmarks.glabella
        guard axis.length > 1e-9 else {
            throw HeadMeasureError.degenerateLandmarks("glabella 与 opisthocranion 重合，无法定义头围平面。")
        }
        let direction = axis / axis.length
        // The spec normalizes cross(d, X) and falls back when the resulting normal is
        // degenerate. Checking the raw cross length preserves that intent.
        let rawNormal = direction.cross(Vector3(x: 1, y: 0, z: 0))
        let normal = rawNormal.length < 0.1
            ? Vector3(x: 0, y: 1, z: 0)
            : rawNormal / rawNormal.length
        let planePoint = Vector3.midpoint(landmarks.glabella, landmarks.opisthocranion)

        let tolerance = max(1e-3 * diagonal, 0.01)
        let epsilon = max(1e-9 * diagonal, 1e-9)
        let rawSegments = planeIntersections(
            mesh: mesh,
            planePoint: planePoint,
            normal: normal,
            epsilon: epsilon
        )

        var grid = PointGrid(tolerance: tolerance)
        var seenPairs: Set<PointPair> = []
        var segments: [CanonicalSegment] = []
        for rawSegment in rawSegments {
            let a = grid.index(for: rawSegment.a)
            let b = grid.index(for: rawSegment.b)
            guard a != b else { continue }
            let pair = PointPair(a: min(a, b), b: max(a, b))
            if seenPairs.insert(pair).inserted {
                segments.append(CanonicalSegment(a: a, b: b))
            }
        }
        var adjacency: [Int: Set<Int>] = [:]
        var totalLength = 0.0
        for segment in segments {
            adjacency[segment.a, default: []].insert(segment.b)
            adjacency[segment.b, default: []].insert(segment.a)
            totalLength += grid.points[segment.a].distance(to: grid.points[segment.b])
        }

        let helper = abs(normal.x) < 0.9
            ? Vector3(x: 1, y: 0, z: 0)
            : Vector3(x: 0, y: 1, z: 0)
        let basisU = normal.cross(helper).normalized(fallback: Vector3(x: 1, y: 0, z: 0))
        let basisV = normal.cross(basisU).normalized(fallback: Vector3(x: 0, y: 0, z: 1))

        var visitedVertices: Set<Int> = []
        var bestClosedChain: [Int]?
        var bestClosedArea = -Double.infinity

        for start in adjacency.keys.sorted() where !visitedVertices.contains(start) {
            var stack = [start]
            var component: [Int] = []
            var degreeSum = 0
            while let vertex = stack.popLast() {
                guard !visitedVertices.contains(vertex) else { continue }
                visitedVertices.insert(vertex)
                component.append(vertex)
                if let neighbors = adjacency[vertex] {
                    degreeSum += neighbors.count
                    for neighbor in neighbors where !visitedVertices.contains(neighbor) {
                        stack.append(neighbor)
                    }
                }
            }

            let edgeCount = degreeSum / 2
            guard
                component.count >= 3,
                edgeCount == component.count,
                component.allSatisfy({ adjacency[$0]?.count == 2 }),
                let first = component.min()
            else {
                continue
            }

            var path = [first]
            var previous: Int?
            var current = first
            while path.count <= component.count {
                guard let neighbors = adjacency[current] else { break }
                let candidates = neighbors.filter { $0 != previous }
                guard let following = candidates.min() else { break }
                path.append(following)
                previous = current
                current = following
                if current == first {
                    break
                }
            }

            guard path.count == component.count + 1, path.last == first else {
                continue
            }
            let area = projectedArea(
                chain: path,
                points: grid.points,
                basisU: basisU,
                basisV: basisV
            )
            if area > bestClosedArea {
                bestClosedArea = area
                bestClosedChain = path
            }
        }

        if let bestClosedChain {
            return CircumferenceResult(
                valueMM: chainLength(bestClosedChain, points: grid.points),
                closed: true
            )
        }

        return CircumferenceResult(valueMM: totalLength, closed: false)
    }

    private static func planeIntersections(
        mesh: Mesh,
        planePoint: Vector3,
        normal: Vector3,
        epsilon: Double
    ) -> [RawSegment] {
        var segments: [RawSegment] = []
        var index = 0
        while index < mesh.triangleIndices.count {
            let p0 = mesh.vertices[mesh.triangleIndices[index]]
            let p1 = mesh.vertices[mesh.triangleIndices[index + 1]]
            let p2 = mesh.vertices[mesh.triangleIndices[index + 2]]
            let d0 = (p0 - planePoint).dot(normal)
            let d1 = (p1 - planePoint).dot(normal)
            let d2 = (p2 - planePoint).dot(normal)
            let on0 = abs(d0) <= epsilon
            let on1 = abs(d1) <= epsilon
            let on2 = abs(d2) <= epsilon

            if on0 && on1 && on2 {
                // A coplanar triangle contributes area, not a section boundary.
                index += 3
                continue
            }
            if on0 && on1 {
                segments.append(RawSegment(a: p0, b: p1))
            } else if on1 && on2 {
                segments.append(RawSegment(a: p1, b: p2))
            } else if on2 && on0 {
                segments.append(RawSegment(a: p2, b: p0))
            } else if on0 {
                if oppositeSigns(d1, d2, epsilon: epsilon) {
                    segments.append(RawSegment(a: p0, b: interpolate(p1, p2, d1, d2)))
                }
            } else if on1 {
                if oppositeSigns(d0, d2, epsilon: epsilon) {
                    segments.append(RawSegment(a: p1, b: interpolate(p0, p2, d0, d2)))
                }
            } else if on2 {
                if oppositeSigns(d0, d1, epsilon: epsilon) {
                    segments.append(RawSegment(a: p2, b: interpolate(p0, p1, d0, d1)))
                }
            } else {
                var intersections: [Vector3] = []
                if oppositeSigns(d0, d1, epsilon: epsilon) {
                    intersections.append(interpolate(p0, p1, d0, d1))
                }
                if oppositeSigns(d1, d2, epsilon: epsilon) {
                    intersections.append(interpolate(p1, p2, d1, d2))
                }
                if oppositeSigns(d2, d0, epsilon: epsilon) {
                    intersections.append(interpolate(p2, p0, d2, d0))
                }
                if intersections.count == 2 {
                    segments.append(RawSegment(a: intersections[0], b: intersections[1]))
                }
            }
            index += 3
        }
        return segments
    }

    private static func oppositeSigns(_ first: Double, _ second: Double, epsilon: Double) -> Bool {
        (first > epsilon && second < -epsilon) || (first < -epsilon && second > epsilon)
    }

    private static func interpolate(_ a: Vector3, _ b: Vector3, _ distanceA: Double, _ distanceB: Double) -> Vector3 {
        let denominator = distanceA - distanceB
        guard denominator != 0 else { return a }
        let t = distanceA / denominator
        return a + (b - a) * t
    }

    private static func chainLength(_ chain: [Int], points: [Vector3]) -> Double {
        guard chain.count > 1 else { return 0 }
        var total = 0.0
        for index in 1..<chain.count {
            total += points[chain[index - 1]].distance(to: points[chain[index]])
        }
        return total
    }

    private static func projectedArea(
        chain: [Int],
        points: [Vector3],
        basisU: Vector3,
        basisV: Vector3
    ) -> Double {
        guard chain.count >= 4, chain.first == chain.last else { return 0 }
        let uniquePointIndices = chain.dropLast()
        var sum = 0.0
        var first: (Double, Double)?
        var previous: (Double, Double)?
        for pointIndex in uniquePointIndices {
            let point = points[pointIndex]
            let current = (point.dot(basisU), point.dot(basisV))
            if first == nil {
                first = current
            }
            if let previous {
                sum += previous.0 * current.1 - current.0 * previous.1
            }
            previous = current
        }
        if let first, let previous {
            sum += previous.0 * first.1 - first.0 * previous.1
        }
        return abs(sum) * 0.5
    }

    // MARK: - Head width

    private struct WidthResult {
        let valueMM: Double
        let usesEuryon: Bool
    }

    private static func widthValue(mesh: Mesh, landmarks: Landmarks) throws -> WidthResult {
        if let leftEuryon = landmarks.leftEuryon, let rightEuryon = landmarks.rightEuryon {
            let distance = try finite(
                leftEuryon.distance(to: rightEuryon),
                name: "头宽（euryon）"
            )
            return WidthResult(valueMM: distance, usesEuryon: true)
        }

        let height = landmarks.vertex.y - landmarks.menton.y
        guard height.isFinite, height > 0 else {
            throw HeadMeasureError.degenerateLandmarks("vertex.y 必须高于 menton.y，才能计算耳上带。")
        }
        let yMin = max(landmarks.leftTragus.y, landmarks.rightTragus.y) + 0.10 * height
        let yMax = landmarks.vertex.y - 0.05 * height
        guard yMin <= yMax else {
            throw HeadMeasureError.widthBandEmpty
        }

        var minX = Double.infinity
        var maxX = -Double.infinity
        var found = false
        for vertex in mesh.vertices where vertex.y >= yMin && vertex.y <= yMax {
            minX = min(minX, vertex.x)
            maxX = max(maxX, vertex.x)
            found = true
        }
        guard found else {
            throw HeadMeasureError.widthBandEmpty
        }
        let width = try finite(maxX - minX, name: "头宽（耳上带）")
        return WidthResult(valueMM: width, usesEuryon: false)
    }

    // MARK: - Helpers

    private static func finite(_ value: Double, name: String) throws -> Double {
        guard value.isFinite else {
            throw HeadMeasureError.invalidMeasurement("\(name) 必须是有限数值（当前 \(value)）。")
        }
        return value
    }

    private static func roundedValue(_ value: Double) -> Double {
        let rounded = (value * 10).rounded() / 10
        return rounded == 0 ? 0 : rounded
    }

    private static func roundedConfidence(_ value: Double) -> Double {
        let clamped = min(max(value, 0), 1)
        return (clamped * 100).rounded() / 100
    }

    private static func formatOneDecimal(_ value: Double) -> String {
        String(format: "%.1f", locale: Locale(identifier: "en_US_POSIX"), value)
    }
}
