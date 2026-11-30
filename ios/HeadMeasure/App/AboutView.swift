import SwiftUI

struct AboutView: View {
    private var version: String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0.1.0"
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    heroCard

                    NoticeBanner(
                        style: .warning,
                        title: "面部追踪不等于全头测量",
                        message: "ARKit 面部追踪只覆盖脸、眼与耳前区域，不包含后脑和头顶。头围、头宽、头高必须来自包含完整头部的全头网格与 landmarks JSON。"
                    )

                    measurementDefinitionsCard
                    limitsCard
                    privacyCard
                    licenseCard
                }
                .padding(.horizontal, 16)
                .padding(.top, 16)
                .padding(.bottom, 32)
            }
            .background(ScreenBackground())
            .navigationTitle("关于")
        }
    }

    private var heroCard: some View {
        SectionCard(title: "HeadMeasure", systemImage: "ruler", tint: .accentColor) {
            Text("kigurumi 头壳定制头部尺寸测量工具")
                .font(.headline)

            Text("导入头部表面网格与 landmarks，按 docs/measurement-spec.md 计算六项几何尺寸，并导出 JSON / Markdown 报告。")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)

            HStack {
                Text("版本 \(version)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Text("坐标系：X 左 · Y 上 · Z 前")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var measurementDefinitionsCard: some View {
        SectionCard(title: "六项测量定义", systemImage: "list.bullet.rectangle") {
            VStack(alignment: .leading, spacing: 12) {
                ForEach(MeasurementKind.allCases) { kind in
                    VStack(alignment: .leading, spacing: 3) {
                        HStack(alignment: .firstTextBaseline) {
                            Text(kind.displayName)
                                .font(.subheadline.weight(.semibold))
                            Text(kind.rawValue)
                                .font(.caption2.monospaced())
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text("mm")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        Text(kind.definition)
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
    }

    private var limitsCard: some View {
        SectionCard(title: "限制与置信度", systemImage: "exclamationmark.triangle") {
            VStack(alignment: .leading, spacing: 8) {
                limitRow(
                    icon: "faceid",
                    text: "ARKit 只能采集面部；头围、头宽、头高需要导入全头网格。"
                )
                limitRow(
                    icon: "waveform.path",
                    text: "头围用平面截线近似软尺路径，不是曲面测地线，不能宣称与软尺完全一致。"
                )
                limitRow(
                    icon: "drop.triangle",
                    text: "网格破洞或非水密会降低置信度；landmark 离表面过远会写 warning 并降权。"
                )
                limitRow(
                    icon: "ear",
                    text: "头宽默认使用耳上带排除耳朵；若耳朵进入搜索带，请提供左右 euryon。"
                )
                limitRow(
                    icon: "function",
                    text: "数值保留 0.1 mm，置信度保留 2 位小数。置信度是启发式指标，不是精度保证。"
                )
                limitRow(
                    icon: "person.crop.circle.badge.exclamationmark",
                    text: "v0.1 未经过真人精度验证，不构成医疗或工业测量结论。"
                )
            }
        }
    }

    private var privacyCard: some View {
        SectionCard(title: "隐私", systemImage: "lock.shield") {
            VStack(alignment: .leading, spacing: 8) {
                privacyRow("所有 OBJ / landmarks 解析与测量都在设备本地完成，App 不发起网络请求。")
                privacyRow("不收集账号、分析数据或崩溃统计；没有云同步。")
                privacyRow("AR 面部会话只在本页显示追踪状态，不保存相机帧或面部网格。")
                privacyRow("导出的 JSON / Markdown 由系统分享面板交给用户选择的目标；报告含文件名与尺寸，请谨慎分享。")
            }
        }
    }

    private var licenseCard: some View {
        SectionCard(title: "版本与许可", systemImage: "doc.text") {
            Text("v0.1 为几何参考实现。代码使用 PolyForm Noncommercial 1.0.0；文档使用 CC BY-NC-SA 4.0；商业使用需 Anime2Real 书面许可。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)

            Text("本 App 不提供医疗、工业计量或安全认证结论。头壳下单前请与店家复核测量结果。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func limitRow(icon: String, text: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: icon)
                .font(.caption)
                .foregroundStyle(.orange)
                .frame(width: 18)
                .padding(.top, 2)
            Text(text)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func privacyRow(_ text: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "checkmark.shield")
                .font(.caption)
                .foregroundStyle(.green)
                .frame(width: 18)
                .padding(.top, 2)
            Text(text)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
