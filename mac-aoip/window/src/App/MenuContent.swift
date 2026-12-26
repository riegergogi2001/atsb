// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The menu of the menu bar icon: how things stand, On and Off, the window, Quit.
import SwiftUI

struct MenuContent: View {
    @Environment(ServiceModel.self) private var model
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        Text(model.summary.text)
        Divider()
        Button(model.facts.on ? "Turn Off" : "Turn On") { model.send(.on(!model.facts.on)) }
            .disabled(!model.usable)
        Button("Open Window") {
            openWindow(id: Visibility.windowID)
            NSApp.activate()
        }
        Divider()
        Text(ATSBVSCApp.credit)
        Button("Quit \(ATSBVSCApp.name)") { NSApp.terminate(nil) }
            .keyboardShortcut("q")
            .help("The service keeps running.")
    }
}
