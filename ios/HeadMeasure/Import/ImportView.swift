import SwiftUI
import UniformTypeIdentifiers

private enum DemoResourceError: LocalizedError, Sendable {
    case missingResources

    var errorDescription: String? {
        "未找到内置示例文件（Demo/demo_head.obj、Demo/demo_landmarks.json）。"
    }
}

struct ImportView: View {
    @EnvironmentObject private var appModel: AppModel

    @State private var mesh: Mesh?
    @State private var meshName: String?
    @State private var landmarks: Landmarks?
    @State private var landmarksName: String?
    @State private var declaredUnit: LengthUnit?
    @State private var unit: LengthUnit = .millimeter

    @State private var isMeshPickerPresented = false
    @State private var isLandmarksPickerPresented = false
    @State private var isLoadingMesh = false
    @State private var isLoadingLandmarks = false
    @State private var isLoadingDemo = false
    @State private var didAutoLoadDemo = false
    @State private var importError: String?

    private struct LoadedMesh: Sendable {
        let mesh: Mesh
        let name: String
    }

    private struct LoadedLandmarks: Sendable {
        let file: LandmarksFile
        let name: String
    }

    private var objContentType: UTType {
        UTType(filenameExtension: "obj") ?? .data
    }

    private var canCompute: Bool {
        mesh != nil && landmarks != nil && declaredUnit != nil && !appModel.isMeasuring
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    NoticeBanner(
                        style: .warning,
                        title: "ARKit 只能追踪面部",
                        message: "头围、头宽、头高需要包含后脑与头顶的全头网格。请在此导入 OBJ 与 landmarks JSON；「面部」页的追踪不会生成本报告的头壳尺寸。"
                    )

                    demoCard
                    meshCard
                    landmarksCard
                    unitCard
                    MeshPreviewCard(mesh: mesh, landmarks: landmarks)

                    if let message = importError ?? appModel.measurementError {
                        NoticeBanner(style: .error, title: "无法完成", message: message)
                    }

                    computeButton

                    if let report = appModel.report {
                        latestReportCard(report)
                    }

                    HStack(spacing: 6) {
                        Image(systemName: "lock.shield")
                        Text("文件只在本机解析，不会上传。")
                    }
                    .font(.caption)
                    .foregroundStyle(.secondary)
                }
                .padding(.horizontal, 16)
                .padding(.top, 16)
                .padding(.bottom, 32)
            }
            .background(ScreenBackground())
            .navigationTitle("导入测量")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button(action: compute) {
                        if appModel.isMeasuring {
                            ProgressView()
                        } else {
                            Text("计算")
                                .fontWeight(.semibold)
                        }
                    }
                    .disabled(!canCompute)
                    .accessibilityLabel("计算测量")
                }
            }
            .fileImporter(
                isPresented: $isMeshPickerPresented,
                allowedContentTypes: [objContentType],
                allowsMultipleSelection: false
            ) { result in
                switch result {
                case .success(let urls):
                    if let url = urls.first {
                        loadMesh(from: url)
                    }
                case .failure(let error):
                    importError = "文件选择失败：\(error.localizedDescription)"
                }
            }
            .fileImporter(
                isPresented: $isLandmarksPickerPresented,
                allowedContentTypes: [.json],
                allowsMultipleSelection: false
            ) { result in
                switch result {
                case .success(let urls):
                    if let url = urls.first {
                        loadLandmarks(from: url)
                    }
                case .failure(let error):
                    importError = "文件选择失败：\(error.localizedDescription)"
                }
            }
            .task {
                maybeLoadDemoForDebug()
            }
        }
    }

    private var demoCard: some View {
        SectionCard(title: "内置示例", systemImage: "sparkles") {
            Text("没有现成的 3D 扫描文件时，可载入合成椭球头与 landmarks，立即验证六项测量、置信度和报告导出。")
                .font(.subheadline)
                .fixedSize(horizontal: false, vertical: true)

            Button {
                loadDemo()
            } label: {
                HStack(spacing: 8) {
                    if isLoadingDemo {
                        ProgressView()
                            .tint(.white)
                    } else {
                        Image(systemName: "play.circle")
                    }
                    Text(isLoadingDemo ? "正在载入示例…" : "载入内置示例")
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(isLoadingDemo || appModel.isMeasuring)

            Text("示例为合成几何，不是真人数据，不能用于头壳下单或精度判断。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var meshCard: some View {
        SectionCard(title: "全头网格", systemImage: "cube.transparent") {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: "doc.text")
                    .foregroundStyle(.secondary)

                VStack(alignment: .leading, spacing: 4) {
                    Text(meshName ?? "未选择 OBJ")
                        .font(.subheadline.weight(.medium))
                        .lineLimit(1)
                        .truncationMode(.middle)

                    if let mesh {
                        Text("\(mesh.vertexCount) 顶点 · \(mesh.triangleCount) 三角面 · \(mesh.isWatertight ? "水密" : "非水密")")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("ASCII OBJ，支持 `v` / `f`，面片会自动三角化。")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Spacer()

                if isLoadingMesh {
                    ProgressView()
                }
            }

            Button {
                isMeshPickerPresented = true
            } label: {
                Label(mesh == nil ? "选择 OBJ 文件" : "重新选择 OBJ", systemImage: "folder")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .disabled(isLoadingMesh)
        }
    }

    private var landmarksCard: some View {
        SectionCard(title: "Landmarks", systemImage: "mappin.and.ellipse") {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: "curlybraces")
                    .foregroundStyle(.secondary)

                VStack(alignment: .leading, spacing: 4) {
                    Text(landmarksName ?? "未选择 landmarks JSON")
                        .font(.subheadline.weight(.medium))
                        .lineLimit(1)
                        .truncationMode(.middle)

                    if let landmarks, let declaredUnit {
                        Text("单位 \(declaredUnit.rawValue) · \(landmarks.leftEuryon != nil && landmarks.rightEuryon != nil ? "含左右 euryon" : "使用耳上带")")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("schema_version 1.0，8 个必填点；euryon 可选。")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Spacer()

                if isLoadingLandmarks {
                    ProgressView()
                }
            }

            Button {
                isLandmarksPickerPresented = true
            } label: {
                Label(landmarks == nil ? "选择 landmarks JSON" : "重新选择 landmarks", systemImage: "folder")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .disabled(isLoadingLandmarks)
        }
    }

    private var unitCard: some View {
        SectionCard(title: "文件单位", systemImage: "ruler") {
            Picker("文件单位", selection: $unit) {
                ForEach(LengthUnit.allCases) { lengthUnit in
                    Text(lengthUnit.rawValue).tag(lengthUnit)
                }
            }
            .pickerStyle(.segmented)

            Text("网格与 landmarks 必须使用同一单位。选择 landmarks 后会采用其声明单位；修改此项会同时换算两个文件。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)

            if let declaredUnit, declaredUnit != unit {
                NoticeBanner(
                    style: .warning,
                    title: "正在覆盖 landmarks 单位",
                    message: "landmarks 声明为 \(declaredUnit.rawValue)，当前按 \(unit.rawValue) 换算两个文件。该覆盖会写入报告警告。"
                )
            }
        }
    }

    private var computeButton: some View {
        VStack(spacing: 8) {
            Button(action: compute) {
                HStack(spacing: 8) {
                    if appModel.isMeasuring {
                        ProgressView()
                            .tint(.white)
                        Text("计算中…")
                    } else {
                        Image(systemName: "ruler")
                        Text("计算测量")
                    }
                }
                .font(.headline)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 4)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .disabled(!canCompute)

            if !canCompute && !appModel.isMeasuring {
                Text("选择 OBJ 与 landmarks JSON 后可计算。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private func latestReportCard(_ report: MeasurementReport) -> some View {
        SectionCard(title: "最近一次报告", systemImage: "checkmark.seal", tint: .green) {
            HStack(spacing: 24) {
                if let circumference = report.measurements[MeasurementKind.headCircumference.rawValue] {
                    reportMetric(title: "头围", value: circumference.valueMM)
                }
                if let width = report.measurements[MeasurementKind.headWidth.rawValue] {
                    reportMetric(title: "头宽", value: width.valueMM)
                }
                if let height = report.measurements[MeasurementKind.headHeight.rawValue] {
                    reportMetric(title: "头高", value: height.valueMM)
                }
            }

            Text("\(report.generatedAt) · \(report.source.mesh)")
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .truncationMode(.middle)

            Button {
                appModel.selectedTab = .report
            } label: {
                Label("查看完整报告", systemImage: "doc.text.magnifyingglass")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
        }
    }

    private func reportMetric(title: String, value: Double) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.caption)
                .foregroundStyle(.secondary)
            Text("\(MeasurementReport.formatValue(value)) mm")
                .font(.subheadline.weight(.semibold))
                .monospacedDigit()
        }
    }

    @MainActor
    private func loadMesh(from url: URL) {
        isLoadingMesh = true
        importError = nil
        appModel.measurementError = nil

        Task {
            do {
                let loaded = try await Task.detached(priority: .userInitiated) { () throws -> LoadedMesh in
                    let loadedMesh = try OBJLoader.load(url: url)
                    return LoadedMesh(mesh: loadedMesh, name: url.lastPathComponent)
                }.value

                mesh = loaded.mesh
                meshName = loaded.name
            } catch {
                importError = "OBJ 加载失败：\(error.localizedDescription)"
            }
            isLoadingMesh = false
        }
    }

    @MainActor
    private func loadLandmarks(from url: URL) {
        isLoadingLandmarks = true
        importError = nil
        appModel.measurementError = nil

        Task {
            do {
                let loaded = try await Task.detached(priority: .userInitiated) { () throws -> LoadedLandmarks in
                    let file = try LandmarksLoader.load(url: url)
                    return LoadedLandmarks(file: file, name: url.lastPathComponent)
                }.value

                landmarks = loaded.file.landmarks
                landmarksName = loaded.name
                declaredUnit = loaded.file.unit
                unit = loaded.file.unit
            } catch {
                importError = "landmarks 加载失败：\(error.localizedDescription)"
            }
            isLoadingLandmarks = false
        }
    }

    @MainActor
    private func loadDemo() {
        guard !isLoadingDemo, !appModel.isMeasuring else { return }
        isLoadingDemo = true
        importError = nil
        appModel.measurementError = nil

        Task {
            do {
                guard
                    let meshURL = Bundle.main.url(
                        forResource: "demo_head",
                        withExtension: "obj",
                        subdirectory: "Demo"
                    ),
                    let landmarksURL = Bundle.main.url(
                        forResource: "demo_landmarks",
                        withExtension: "json",
                        subdirectory: "Demo"
                    )
                else {
                    throw DemoResourceError.missingResources
                }

                let loaded = try await Task.detached(priority: .userInitiated) {
                    () throws -> (LoadedMesh, LoadedLandmarks) in
                    let loadedMesh = try OBJLoader.load(url: meshURL)
                    let loadedLandmarks = try LandmarksLoader.load(url: landmarksURL)
                    return (
                        LoadedMesh(mesh: loadedMesh, name: meshURL.lastPathComponent),
                        LoadedLandmarks(file: loadedLandmarks, name: landmarksURL.lastPathComponent)
                    )
                }.value

                mesh = loaded.0.mesh
                meshName = loaded.0.name
                landmarks = loaded.1.file.landmarks
                landmarksName = loaded.1.name
                declaredUnit = loaded.1.file.unit
                unit = loaded.1.file.unit

                await appModel.measure(
                    mesh: loaded.0.mesh,
                    landmarks: loaded.1.file.landmarks,
                    unit: loaded.1.file.unit,
                    declaredUnit: loaded.1.file.unit,
                    meshName: loaded.0.name,
                    landmarksName: loaded.1.name
                )
            } catch {
                importError = "内置示例加载失败：\(error.localizedDescription)"
            }
            isLoadingDemo = false
        }
    }

    private func maybeLoadDemoForDebug() {
#if DEBUG
        guard
            ProcessInfo.processInfo.arguments.contains("--load-demo"),
            !didAutoLoadDemo
        else {
            return
        }
        didAutoLoadDemo = true
        loadDemo()
#endif
    }

    private func compute() {
        guard let mesh, let landmarks, let declaredUnit else { return }
        appModel.measurementError = nil

        Task {
            await appModel.measure(
                mesh: mesh,
                landmarks: landmarks,
                unit: unit,
                declaredUnit: declaredUnit,
                meshName: meshName ?? "mesh.obj",
                landmarksName: landmarksName ?? "landmarks.json"
            )
        }
    }
}
