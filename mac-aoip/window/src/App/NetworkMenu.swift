// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The menu "Network" of the menu bar: what is set once and seldom again, so that it needs no room in the window.
import SwiftUI

struct NetworkMenu: Commands {
    let model: ServiceModel

    var body: some Commands {
        CommandMenu("Network") {
            Toggle("Allow Address Changes by a Controller", isOn: Binding { model.facts.remoteAddress } set: { model.ask(.remoteAddress($0)) })
                .disabled(!model.usable)
        }
    }
}
