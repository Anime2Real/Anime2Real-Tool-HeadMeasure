import Foundation

/// Minimal ASCII OBJ loader for v0.1: reads `v` and `f` records.
/// Polygons are fan-triangulated. `vt`, `vn` and material records are ignored.
enum OBJLoader {
    static func load(url: URL) throws -> Mesh {
        let accessed = url.startAccessingSecurityScopedResource()
        defer {
            if accessed {
                url.stopAccessingSecurityScopedResource()
            }
        }
        let data = try Data(contentsOf: url)
        let text = String(decoding: data, as: UTF8.self)
        return try load(contents: text)
    }

    static func load(contents: String) throws -> Mesh {
        var vertices: [Vector3] = []
        var triangleIndices: [Int] = []

        for (offset, rawLine) in contents.split(whereSeparator: \.isNewline).enumerated() {
            let lineNumber = offset + 1
            let line = stripComment(rawLine)
            let tokens = line.split(whereSeparator: \.isWhitespace)
            guard let keyword = tokens.first else { continue }

            switch keyword {
            case "v":
                guard tokens.count >= 4 else {
                    throw HeadMeasureError.malformedOBJ(line: lineNumber, detail: "顶点需要 3 个坐标。")
                }
                guard
                    let x = Double(String(tokens[1])),
                    let y = Double(String(tokens[2])),
                    let z = Double(String(tokens[3])),
                    x.isFinite, y.isFinite, z.isFinite
                else {
                    throw HeadMeasureError.malformedOBJ(line: lineNumber, detail: "顶点坐标不是有效数字。")
                }
                vertices.append(Vector3(x: x, y: y, z: z))

            case "f":
                guard tokens.count >= 4 else {
                    throw HeadMeasureError.malformedOBJ(line: lineNumber, detail: "面片至少需要 3 个顶点。")
                }
                var faceIndices: [Int] = []
                faceIndices.reserveCapacity(tokens.count - 1)
                for token in tokens.dropFirst() {
                    guard let vertexIndex = parseFaceVertexIndex(token, vertexCount: vertices.count) else {
                        throw HeadMeasureError.malformedOBJ(
                            line: lineNumber,
                            detail: "面片索引 `\(token)` 无效或越界。"
                        )
                    }
                    faceIndices.append(vertexIndex)
                }
                guard faceIndices.count >= 3 else {
                    throw HeadMeasureError.malformedOBJ(line: lineNumber, detail: "面片至少需要 3 个顶点。")
                }
                let first = faceIndices[0]
                for index in 2..<faceIndices.count {
                    triangleIndices.append(contentsOf: [first, faceIndices[index - 1], faceIndices[index]])
                }

            default:
                continue
            }
        }

        guard !vertices.isEmpty, !triangleIndices.isEmpty else {
            throw HeadMeasureError.emptyMesh
        }
        // Python's reference loader merges duplicate positions; watertightness should
        // reflect the surface topology, not duplicated per-face vertices.
        let (mergedVertices, mergedIndices) = weldVertices(vertices, triangleIndices)
        return try Mesh(vertices: mergedVertices, triangleIndices: mergedIndices)
    }

    private static func weldVertices(_ vertices: [Vector3], _ triangleIndices: [Int]) -> ([Vector3], [Int]) {
        var uniqueVertices: [Vector3] = []
        var lookup: [Vector3: Int] = [:]
        var remap = [Int](repeating: 0, count: vertices.count)
        uniqueVertices.reserveCapacity(vertices.count)
        lookup.reserveCapacity(vertices.count)

        for (index, vertex) in vertices.enumerated() {
            if let existing = lookup[vertex] {
                remap[index] = existing
            } else {
                let newIndex = uniqueVertices.count
                lookup[vertex] = newIndex
                remap[index] = newIndex
                uniqueVertices.append(vertex)
            }
        }

        let mergedIndices = triangleIndices.map { remap[$0] }
        return (uniqueVertices, mergedIndices)
    }

    private static func stripComment(_ line: Substring) -> Substring {
        guard let hashIndex = line.firstIndex(of: "#") else { return line }
        return line[..<hashIndex]
    }

    /// Supports `v`, `v/vt`, `v//vn`, `v/vt/vn`, and negative (relative) indices.
    private static func parseFaceVertexIndex(_ token: Substring, vertexCount: Int) -> Int? {
        let vertexPart = token.split(separator: "/", omittingEmptySubsequences: false).first ?? ""
        guard let rawIndex = Int(vertexPart), rawIndex != 0 else { return nil }
        let resolved = rawIndex > 0 ? rawIndex - 1 : vertexCount + rawIndex
        guard resolved >= 0, resolved < vertexCount else { return nil }
        return resolved
    }
}
