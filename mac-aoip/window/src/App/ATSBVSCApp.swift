// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The app: one window and a menu bar icon. It only shows and sets what the service does, and may be quit without any effect on the audio.
import SwiftUI
import VSCControl

@main
struct ATSBVSCApp: App {
    static let name = "ATSB VSC"
    /// Who made it, as the window and the menu say it.
    static let credit = "Developed by Rieger Gergő"
    static let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""

    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @State private var model: ServiceModel
    private let visibility: Visibility

    init() {
        Self.yieldToRunningCopy()
        let model = ServiceModel(path: Self.controlPath)
        _model = State(initialValue: model)
        visibility = Visibility { model.setLive($0) }
    }

    /// There is only ever one copy of the app: a second one brings the first to the front and ends at once, before it opens anything.
    /// The system refuses a second copy as well (Info.plist), but only when the app is opened the usual way.
    private static func yieldToRunningCopy() {
        guard let identifier = Bundle.main.bundleIdentifier else { return }
        let others = NSRunningApplication.runningApplications(withBundleIdentifier: identifier).filter { $0 != .current }
        guard let first = others.first else { return }
        first.activate()
        exit(0)
    }

    /// The socket of the service: the standard one, or what follows `--control`, as with the service itself.
    private static var controlPath: String {
        let arguments = CommandLine.arguments
        guard let flag = arguments.firstIndex(of: "--control"), arguments.indices.contains(flag + 1) else { return ServiceConnection.standardPath }
        return arguments[flag + 1]
    }

    var body: some Scene {
        Window(Self.name, id: Visibility.windowID) {
            MainView().environment(model)
        }
        .windowResizability(.contentSize)
        .windowToolbarStyle(.unifiedCompact)
        .defaultSize(width: 860, height: 620)
        .commands { NetworkMenu(model: model) }

        MenuBarExtra {
            MenuContent().environment(model)
        } label: {
            Image(systemName: model.summary.symbol).accessibilityLabel(Self.name)
        }
    }
}

/// Keeps the app, and with it the menu bar icon, when the window is closed.
final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
}
