// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Knows whether anybody can see the window or a menu of the app right now, which decides whether the app stays connected to the service.
import AppKit

/// Watches the main window and the menus, and reports every change of "somebody is looking".
@MainActor
final class Visibility {
    /// The identifier of the main window scene.
    static let windowID = "main"

    private let onChange: (Bool) -> Void
    private var observers: [NSObjectProtocol] = []
    private var menuOpen = false
    private var looking = false

    init(onChange: @escaping (Bool) -> Void) {
        self.onChange = onChange
        // A covered, minimised or closed window and a locked screen all arrive as a change of occlusion.
        watch(NSWindow.didChangeOcclusionStateNotification) { $0.evaluate() }
        watch(NSMenu.didBeginTrackingNotification) { $0.menuOpen = true; $0.evaluate() }
        watch(NSMenu.didEndTrackingNotification) { $0.menuOpen = false; $0.evaluate() }
    }

    private func watch(_ name: Notification.Name, _ react: @escaping @MainActor (Visibility) -> Void) {
        observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                if let self { react(self) }
            }
        })
    }

    private func evaluate() {
        let windowSeen = NSApp.windows.contains {
            $0.identifier?.rawValue.hasPrefix(Self.windowID) == true && $0.isVisible && $0.occlusionState.contains(.visible)
        }
        let now = windowSeen || menuOpen
        if now != looking {
            looking = now
            onChange(now)
        }
    }
}
