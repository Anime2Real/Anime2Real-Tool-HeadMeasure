import Foundation
import SwiftUI

enum AppTab: Hashable, CaseIterable, Identifiable {
    case importFile
    case capturePhotos
    case capture
    case report
    case about

    var id: Self { self }

    var title: String {
        switch self {
        case .importFile: return "导入"
        case .capturePhotos: return "拍摄"
        case .capture: return "面部"
        case .report: return "报告"
        case .about: return "关于"
        }
    }

    var systemImage: String {
        switch self {
        case .importFile: return "square.and.arrow.down"
        case .capturePhotos: return "camera"
        case .capture: return "faceid"
        case .report: return "doc.text"
        case .about: return "info.circle"
        }
    }
}

@MainActor
final class AppModel: ObservableObject {
    @Published var selectedTab: AppTab = .importFile
    @Published private(set) var report: MeasurementReport?
    @Published private(set) var sourceMesh: Mesh?
    @Published private(set) var sourceLandmarks: Landmarks?
    @Published private(set) var jsonExportURL: URL?
    @Published private(set) var markdownExportURL: URL?
    @Published private(set) var isMeasuring = false
    @Published var measurementError: String?
    @Published private(set) var exportError: String?

    func measure(
        mesh: Mesh,
        landmarks: Landmarks,
        unit: LengthUnit,
        declaredUnit: LengthUnit,
        meshName: String,
        landmarksName: String
    ) async {
        guard !isMeasuring else { return }
        isMeasuring = true
        measurementError = nil
        defer { isMeasuring = false }

        do {
            let result = try await Task.detached(priority: .userInitiated) {
                try MeasurementEngine.measure(
                    mesh: mesh,
                    landmarks: landmarks,
                    unit: unit,
                    declaredUnit: declaredUnit,
                    meshName: meshName,
                    landmarksName: landmarksName
                )
            }.value

            report = result
            sourceMesh = mesh
            sourceLandmarks = landmarks
            prepareExports(for: result)
            selectedTab = .report
        } catch {
            measurementError = error.localizedDescription
        }
    }

    private func prepareExports(for report: MeasurementReport) {
        var errors: [String] = []

        do {
            jsonExportURL = try ReportExporter.exportJSON(report)
        } catch {
            jsonExportURL = nil
            errors.append("JSON：\(error.localizedDescription)")
        }

        do {
            markdownExportURL = try ReportExporter.exportMarkdown(report)
        } catch {
            markdownExportURL = nil
            errors.append("Markdown：\(error.localizedDescription)")
        }

        exportError = errors.isEmpty ? nil : "导出文件写入失败。\n" + errors.joined(separator: "\n")
    }
}
