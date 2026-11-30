import Foundation

extension MeasurementReport {
    /// Human-readable report following docs/measurement-spec.md §6.
    func markdown() -> String {
        var lines: [String] = []
        lines.append("# 头壳尺寸测量报告")
        lines.append("")
        lines.append("- 生成时间（UTC）：\(generatedAt)")
        lines.append("- 单位：mm")
        lines.append("- 坐标系：+X = 被测者左侧，+Y = 上，+Z = 面部朝向")
        lines.append("- 网格：`\(source.mesh)`")
        lines.append("- Landmarks：`\(source.landmarks)`")
        lines.append("")
        lines.append("| 项目 | 数值 (mm) | 方法 | 置信度 |")
        lines.append("|---|---:|---|---:|")

        for kind in MeasurementKind.allCases {
            guard let measurement = measurements[kind.rawValue] else { continue }
            lines.append(
                "| \(kind.displayName) | \(Self.formatValue(measurement.valueMM)) | \(measurement.method) | \(Self.formatConfidence(measurement.confidence)) |"
            )
        }

        lines.append("")
        lines.append("## 警告")
        lines.append("")
        if warnings.isEmpty {
            lines.append("- 无。")
        } else {
            for warning in warnings {
                lines.append("- \(warning)")
            }
        }

        lines.append("")
        lines.append("## 免责声明")
        lines.append("")
        lines.append("v0.1 为几何参考实现，未经过真人精度验证，不构成医疗或工业测量结论。")

        return lines.joined(separator: "\n") + "\n"
    }

    static func formatValue(_ value: Double) -> String {
        String(format: "%.1f", locale: Locale(identifier: "en_US_POSIX"), value)
    }

    static func formatConfidence(_ confidence: Double) -> String {
        String(format: "%.2f", locale: Locale(identifier: "en_US_POSIX"), confidence)
    }
}
