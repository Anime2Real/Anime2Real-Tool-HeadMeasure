import Foundation

/// Triangle mesh in the file's own units. Scale to millimetres before measuring.
struct Mesh: Sendable, Equatable {
    let vertices: [Vector3]
    /// Flat triples of vertex indices.
    let triangleIndices: [Int]
    let isWatertight: Bool
    let boundingBoxDiagonal: Double

    init(vertices: [Vector3], triangleIndices: [Int]) throws {
        guard !vertices.isEmpty else { throw HeadMeasureError.emptyMesh }
        guard !triangleIndices.isEmpty, triangleIndices.count % 3 == 0 else {
            throw HeadMeasureError.emptyMesh
        }
        guard vertices.count <= Int(UInt32.max) else {
            throw HeadMeasureError.malformedOBJ(line: 0, detail: "顶点数超过 2^32，v0.1 不支持。")
        }
        for vertex in vertices where !vertex.isFinite {
            throw HeadMeasureError.nonFiniteVertex
        }
        for index in triangleIndices where index < 0 || index >= vertices.count {
            throw HeadMeasureError.invalidMeshIndex(index)
        }
        self.vertices = vertices
        self.triangleIndices = triangleIndices
        self.isWatertight = Mesh.computeWatertight(triangleIndices: triangleIndices)
        self.boundingBoxDiagonal = Mesh.computeBoundingBoxDiagonal(vertices)
    }

    private init(vertices: [Vector3], triangleIndices: [Int], watertight: Bool) {
        self.vertices = vertices
        self.triangleIndices = triangleIndices
        self.isWatertight = watertight
        self.boundingBoxDiagonal = Mesh.computeBoundingBoxDiagonal(vertices)
    }

    var vertexCount: Int { vertices.count }
    var triangleCount: Int { triangleIndices.count / 3 }

    func scaled(by factor: Double) -> Mesh {
        let scaledVertices = vertices.map { $0 * factor }
        return Mesh(vertices: scaledVertices, triangleIndices: triangleIndices, watertight: isWatertight)
    }

    /// Euclidean distance from `point` to the nearest triangle surface.
    func distanceToSurface(from point: Vector3) -> Double {
        var bestSquared = Double.infinity
        var index = 0
        while index < triangleIndices.count {
            let a = vertices[triangleIndices[index]]
            let b = vertices[triangleIndices[index + 1]]
            let c = vertices[triangleIndices[index + 2]]
            let squared = Mesh.squaredDistance(point: point, triangleA: a, triangleB: b, triangleC: c)
            if squared < bestSquared {
                bestSquared = squared
            }
            index += 3
        }
        return bestSquared.squareRoot()
    }

    /// A mesh counts as watertight when every undirected edge is shared by exactly two faces.
    private static func computeWatertight(triangleIndices: [Int]) -> Bool {
        var edgeCounts: [UInt64: Int] = [:]
        edgeCounts.reserveCapacity(triangleIndices.count * 2)
        var index = 0
        while index < triangleIndices.count {
            let a = triangleIndices[index]
            let b = triangleIndices[index + 1]
            let c = triangleIndices[index + 2]
            if a == b || b == c || c == a {
                return false
            }
            for (first, second) in [(a, b), (b, c), (c, a)] {
                let low = UInt64(min(first, second))
                let high = UInt64(max(first, second))
                let key = (low << 32) | high
                let count = (edgeCounts[key] ?? 0) + 1
                if count > 2 {
                    return false
                }
                edgeCounts[key] = count
            }
            index += 3
        }
        return edgeCounts.values.allSatisfy { $0 == 2 }
    }

    private static func computeBoundingBoxDiagonal(_ vertices: [Vector3]) -> Double {
        guard var minimum = vertices.first else { return 0 }
        var maximum = minimum
        for vertex in vertices {
            minimum.x = min(minimum.x, vertex.x)
            minimum.y = min(minimum.y, vertex.y)
            minimum.z = min(minimum.z, vertex.z)
            maximum.x = max(maximum.x, vertex.x)
            maximum.y = max(maximum.y, vertex.y)
            maximum.z = max(maximum.z, vertex.z)
        }
        return maximum.distance(to: minimum)
    }

    private static func squaredDistance(
        point: Vector3,
        triangleA a: Vector3,
        triangleB b: Vector3,
        triangleC c: Vector3
    ) -> Double {
        let ab = b - a
        let ac = c - a
        let normal = ab.cross(ac)
        if normal.lengthSquared < 1e-20 {
            let abDistance = squaredDistanceToSegment(point: point, start: a, end: b)
            let bcDistance = squaredDistanceToSegment(point: point, start: b, end: c)
            let caDistance = squaredDistanceToSegment(point: point, start: c, end: a)
            return min(abDistance, bcDistance, caDistance)
        }

        let ap = point - a
        let d1 = ab.dot(ap)
        let d2 = ac.dot(ap)
        if d1 <= 0, d2 <= 0 {
            return (point - a).lengthSquared
        }

        let bp = point - b
        let d3 = ab.dot(bp)
        let d4 = ac.dot(bp)
        if d3 >= 0, d4 <= d3 {
            return (point - b).lengthSquared
        }

        let vc = d1 * d4 - d3 * d2
        if vc <= 0, d1 >= 0, d3 <= 0 {
            let v = d1 / (d1 - d3)
            return (point - (a + ab * v)).lengthSquared
        }

        let cp = point - c
        let d5 = ab.dot(cp)
        let d6 = ac.dot(cp)
        if d6 >= 0, d5 <= d6 {
            return (point - c).lengthSquared
        }

        let vb = d5 * d2 - d1 * d6
        if vb <= 0, d2 >= 0, d6 <= 0 {
            let w = d2 / (d2 - d6)
            return (point - (a + ac * w)).lengthSquared
        }

        let va = d3 * d6 - d5 * d4
        if va <= 0, (d4 - d3) >= 0, (d5 - d6) >= 0 {
            let denominator = (d4 - d3) + (d5 - d6)
            if denominator > 0 {
                let w = (d4 - d3) / denominator
                return (point - (b + (c - b) * w)).lengthSquared
            }
        }

        let denominator = va + vb + vc
        if denominator > 0 {
            let v = vb / denominator
            let w = vc / denominator
            return (point - (a + ab * v + ac * w)).lengthSquared
        }

        let abDistance = squaredDistanceToSegment(point: point, start: a, end: b)
        let bcDistance = squaredDistanceToSegment(point: point, start: b, end: c)
        let caDistance = squaredDistanceToSegment(point: point, start: c, end: a)
        return min(abDistance, bcDistance, caDistance)
    }

    private static func squaredDistanceToSegment(point: Vector3, start: Vector3, end: Vector3) -> Double {
        let direction = end - start
        let lengthSquared = direction.lengthSquared
        guard lengthSquared > 0 else { return (point - start).lengthSquared }
        let t = min(max((point - start).dot(direction) / lengthSquared, 0), 1)
        return (point - (start + direction * t)).lengthSquared
    }
}
