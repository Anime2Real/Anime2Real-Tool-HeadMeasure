import SwiftUI

struct ReportView: View {
    @EnvironmentObject private var appModel: AppModel

    var body: some View {
        NavigationStack {
            Group {
                if let report = appModel.report {
                    reportContent(report)
                } else {
                    emptyState
                }
            }
            .background(ScreenBackground())
            .navigationTitle("测量报告")
        }
    }

    private var emptyState: some View {
        ScrollView {
            VStack(spacing: 18) {
                Image(systemName: "doc.text.magnifyingglass")
                    .font(.system(size: 54, weight: .light))
                    .foregroundStyle(.secondary)
                    .padding(.top, 48)

                Text("还没有测量报告")
                    .font(.title3.weight(.semibold))

                Text("在「导入」中选择全头网格 OBJ 与 landmarks JSON，计算后会在这里显示六项测量结果。")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)

                Button {
                    appModel.selectedTab = .importFile
                } label: {
                    Label("前往导入", systemImage: "square.and.arrow.down")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)

                NoticeBanner(
                    style: .warning,
                    title: "面部追踪不能替代全头扫描",
                    message: "ARKit 面部追踪只覆盖脸、眼与耳前区域，不包含后脑和头顶。头围、头宽、头高必须来自导入的全头网格。"
                )
            }
            .padding(.horizontal, 16)
            .padding(.top, 16)
            .padding(.bottom, 32)
        }
    }

    private func reportContent(_ report: MeasurementReport) -> some View {
        ScrollView {
            VStack(spacing: 16) {
                summaryCard(report)
                MeshPreviewCard(
                    mesh: appModel.sourceMesh,
                    landmarks: appModel.sourceLandmarks
                )
                measurementsCard(report)
                warningsCard(report)
                exportCard
                disclaimerCard
            }
            .padding(.horizontal, 16)
            .padding(.top, 16)
            .padding(.bottom, 32)
        }
    }

    private func summaryCard(_ report: MeasurementReport) -> some View {
        SectionCard(title: "报告信息", systemImage: "doc.text") {
            VStack(alignment: .leading, spacing: 8) {
                summaryRow(label: "网格", value: report.source.mesh)
                summaryRow(label: "Landmarks", value: report.source.landmarks)
                summaryRow(label: "生成时间", value: "\(report.generatedAt)（UTC）")
                summaryRow(label: "单位", value: report.unit)
                summaryRow(label: "坐标系", value: "X 左 · Y 上 · Z 前")
                summaryRow(label: "schema", value: report.schemaVersion)
            }
            .textSelection(.enabled)
        }
    }

    private func summaryRow(label: String, value: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(label)
                .font(.caption)
                .foregroundStyle(.secondary)
                .frame(width: 68, alignment: .leading)
            Text(value)
                .font(.caption)
                .lineLimit(1)
                .truncationMode(.middle)
            Spacer(minLength: 0)
        }
    }

    private func measurementsCard(_ report: MeasurementReport) -> some View {
        SectionCard(title: "测量结果", systemImage: "ruler") {
            VStack(spacing: 0) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text("项目")
                        .frame(maxWidth: .infinity, alignment: .leading)
                    Text("数值 (mm)")
                        .frame(width: 82, alignment: .trailing)
                    Text("置信度")
                        .frame(width: 58, alignment: .trailing)
                }
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
                .padding(.bottom, 8)

                ForEach(MeasurementKind.allCases) { kind in
                    if let measurement = report.measurements[kind.rawValue] {
                        Divider()
                        measurementRow(kind: kind, measurement: measurement)
                    }
                }
            }
        }
    }

    private func measurementRow(
        kind: MeasurementKind,
        measurement: MeasurementReport.Measurement
    ) -> some View {
        HStack(alignment: .top, spacing: 8) {
            VStack(alignment: .leading, spacing: 3) {
                Text(kind.displayName)
                    .font(.subheadline.weight(.semibold))
                Text(measurement.method)
                    .font(.caption2.monospaced())
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            Text(MeasurementReport.formatValue(measurement.valueMM))
                .font(.subheadline.weight(.semibold))
                .monospacedDigit()
                .frame(width: 82, alignment: .trailing)

            Text(MeasurementReport.formatConfidence(measurement.confidence))
                .font(.subheadline)
                .monospacedDigit()
                .foregroundStyle(.secondary)
                .frame(width: 58, alignment: .trailing)
        }
        .padding(.vertical, 10)
    }

    private func warningsCard(_ report: MeasurementReport) -> some View {
        SectionCard(
            title: "警告",
            systemImage: report.warnings.isEmpty ? "checkmark.circle" : "exclamationmark.triangle",
            tint: report.warnings.isEmpty ? .green : .orange
        ) {
            if report.warnings.isEmpty {
                Text("本次计算没有产生警告。")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(Array(report.warnings.enumerated()), id: \.offset) { _, warning in
                        HStack(alignment: .top, spacing: 8) {
                            Image(systemName: "exclamationmark.circle.fill")
                                .font(.caption)
                                .foregroundStyle(.orange)
                                .padding(.top, 2)
                            Text(warning)
                                .font(.footnote)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }
        }
    }

    private var exportCard: some View {
        SectionCard(title: "导出", systemImage: "square.and.arrow.up") {
            HStack(spacing: 10) {
                if let jsonURL = appModel.jsonExportURL {
                    ShareLink(item: jsonURL) {
                        Label("JSON", systemImage: "curlybraces.square")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }

                if let markdownURL = appModel.markdownExportURL {
                    ShareLink(item: markdownURL) {
                        Label("Markdown", systemImage: "doc.richtext")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }
            }

            if let exportError = appModel.exportError {
                Text(exportError)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Text("JSON 遵循 schema/report.schema.json；Markdown 含测量表、路径、warnings 与免责声明。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var disclaimerCard: some View {
        SectionCard(title: "免责声明", systemImage: "exclamationmark.shield", tint: .orange) {
            Text("v0.1 为几何参考实现，未经过真人精度验证，不构成医疗或工业测量结论。")
                .font(.footnote.weight(.medium))
                .fixedSize(horizontal: false, vertical: true)

            Text("头围是用平面截线近似软尺路径，并非曲面测地线；网格破洞、landmark 偏离表面或耳朵进入头宽搜索带都会影响结果。下单前请与头壳店家复核。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
