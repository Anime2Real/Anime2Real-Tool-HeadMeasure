import SwiftUI

struct RootView: View {
    @EnvironmentObject private var appModel: AppModel

    var body: some View {
        TabView(selection: $appModel.selectedTab) {
            ImportView()
                .tabItem { Label(AppTab.importFile.title, systemImage: AppTab.importFile.systemImage) }
                .tag(AppTab.importFile)

            PhotoCaptureView()
                .tabItem { Label(AppTab.capturePhotos.title, systemImage: AppTab.capturePhotos.systemImage) }
                .tag(AppTab.capturePhotos)

            CaptureView()
                .tabItem { Label(AppTab.capture.title, systemImage: AppTab.capture.systemImage) }
                .tag(AppTab.capture)

            ReportView()
                .tabItem { Label(AppTab.report.title, systemImage: AppTab.report.systemImage) }
                .tag(AppTab.report)

            AboutView()
                .tabItem { Label(AppTab.about.title, systemImage: AppTab.about.systemImage) }
                .tag(AppTab.about)
        }
    }
}
