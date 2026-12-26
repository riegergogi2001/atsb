// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The one control for "one of a few": keys of equal width, the pressed one dark. Used for rate, channels, latency, power, sources and the kind of tone.
import SwiftUI

/// A row of equal segments, one of them chosen, or none when the state is mixed or unknown.
struct ChoiceBar<Value: Hashable>: View {
    let options: [(value: Value, title: String)]
    let selection: Value?
    var segmentWidth: CGFloat
    var height = Theme.controlHeight
    /// Choices that cannot be taken now are dimmed and do nothing.
    var allowed: (Value) -> Bool = { _ in true }
    let select: (Value) -> Void

    var body: some View {
        HStack(spacing: 0) {
            ForEach(options.indices, id: \.self) { n in
                if n > 0 { Theme.line.frame(width: 1) }
                // A press on the key that is down already changes nothing, so it orders nothing.
                Segment(title: options[n].title, chosen: options[n].value == selection) {
                    if options[n].value != selection { select(options[n].value) }
                }
                    .frame(width: segmentWidth)
                    .disabled(!allowed(options[n].value))
            }
        }
        .frame(height: height)
        .clipShape(RoundedRectangle(cornerRadius: Theme.controlRadius))
        .overlay(RoundedRectangle(cornerRadius: Theme.controlRadius).strokeBorder(Theme.line, lineWidth: 1))
    }
}

private struct Segment: View {
    let title: String
    let chosen: Bool
    let action: () -> Void
    @State private var hovered = false
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(Theme.key)
                .foregroundStyle(chosen ? Theme.plate : Theme.ink)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(chosen ? Theme.ink : hovered ? Theme.line.opacity(0.5) : Theme.control)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .opacity(enabled ? 1 : 0.45)
        .onHover { hovered = $0 }
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}
