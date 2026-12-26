// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The one sentence about how things stand, for the status line of the window, the menu and the menu bar icon.
import SwiftUI
import VSCControl

/// How things stand, in one line.
struct Summary {
    enum Level { case fine, idle, warning, failure }
    enum Action { case retry, dismiss }

    let level: Level
    let text: String
    var action: Action? = nil

    var colour: Color {
        switch level {
        case .fine: Theme.fine
        case .idle: .secondary
        case .warning: Theme.warning
        case .failure: Theme.failure
        }
    }

    /// The system symbol of the menu bar icon.
    var symbol: String {
        switch level {
        case .fine: "waveform"
        case .warning: "waveform.badge.exclamationmark"
        case .idle, .failure: "waveform.slash"
        }
    }
}

extension Summary {
    /// The heaviest thing first: no service, a refused order, then the faults of the state, red when one of them leaves somebody without audio.
    init(link: ServiceModel.Link, facts: ServiceState, refusal: String?) {
        switch link {
        case .away: self.init(level: .failure, text: "The service is not running.", action: .retry)
        case .unreadable: self.init(level: .failure, text: "The service and this window are of different versions.", action: .retry)
        case .connecting: self.init(level: .idle, text: "Connecting to the service.")
        case .connected:
            let faults = facts.faults
            // Faults first: if the line is too long for the title bar, it is the warning at its end that is cut.
            let sentences = faults.map(\.sentence) + (facts.usbWarning.map { [$0] } ?? [])
            if let refusal {
                self.init(level: .warning, text: refusal, action: .dismiss)
            } else if faults == [.off] {
                self.init(level: .idle, text: Fault.off.sentence)
            } else if sentences.isEmpty {
                self.init(level: .fine, text: "In operation on both networks.")
            } else {
                self.init(level: faults.contains { $0.weight == .failure } ? .failure : .warning, text: sentences.joined(separator: " "))
            }
        }
    }
}

extension ServiceModel {
    var summary: Summary { Summary(link: link, facts: facts, refusal: refusal) }
}
