// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The look of the few push buttons of the window (Retry, Reset, Dismiss): square, as high as the other controls.
import SwiftUI

/// A push button in the frame of the other controls.
struct SquareButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.key)
            .padding(.horizontal, 12)
            .frame(height: Theme.controlHeight)
            .background(Theme.ink.opacity(configuration.isPressed ? 0.12 : 0), in: RoundedRectangle(cornerRadius: Theme.controlRadius))
            .controlFrame()
            .opacity(enabled ? 1 : 0.45)
            .contentShape(Rectangle())
    }
}
