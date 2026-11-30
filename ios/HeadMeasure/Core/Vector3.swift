import Foundation

/// Right-handed coordinate system: +X subject left, +Y up, +Z forward, millimetres.
struct Vector3: Sendable, Equatable, Hashable {
    var x: Double
    var y: Double
    var z: Double

    static let zero = Vector3(x: 0, y: 0, z: 0)

    var lengthSquared: Double {
        x * x + y * y + z * z
    }

    var length: Double {
        lengthSquared.squareRoot()
    }

    var isFinite: Bool {
        x.isFinite && y.isFinite && z.isFinite
    }

    func dot(_ other: Vector3) -> Double {
        x * other.x + y * other.y + z * other.z
    }

    func cross(_ other: Vector3) -> Vector3 {
        Vector3(
            x: y * other.z - z * other.y,
            y: z * other.x - x * other.z,
            z: x * other.y - y * other.x
        )
    }

    func distance(to other: Vector3) -> Double {
        (self - other).length
    }

    func normalized(fallback: Vector3) -> Vector3 {
        let magnitude = length
        guard magnitude > 1e-12 else { return fallback }
        return self / magnitude
    }

    static func + (lhs: Vector3, rhs: Vector3) -> Vector3 {
        Vector3(x: lhs.x + rhs.x, y: lhs.y + rhs.y, z: lhs.z + rhs.z)
    }

    static func - (lhs: Vector3, rhs: Vector3) -> Vector3 {
        Vector3(x: lhs.x - rhs.x, y: lhs.y - rhs.y, z: lhs.z - rhs.z)
    }

    static func * (lhs: Vector3, rhs: Double) -> Vector3 {
        Vector3(x: lhs.x * rhs, y: lhs.y * rhs, z: lhs.z * rhs)
    }

    static func / (lhs: Vector3, rhs: Double) -> Vector3 {
        Vector3(x: lhs.x / rhs, y: lhs.y / rhs, z: lhs.z / rhs)
    }

    static func midpoint(_ lhs: Vector3, _ rhs: Vector3) -> Vector3 {
        (lhs + rhs) * 0.5
    }
}
