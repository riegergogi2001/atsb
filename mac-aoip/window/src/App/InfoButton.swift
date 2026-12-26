// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The small button behind which every explanation of the window lives, so that the page itself stays free of prose.
import SwiftUI

/// Shows `text` in a popover.
struct InfoButton: View {
    let text: String
    @State private var shown = false

    var body: some View {
        Button { shown.toggle() } label: {
            Image(systemName: "info.circle")
                .font(.system(size: 12))
                .foregroundStyle(Theme.faintInk)
                // The glyph ends on the inset of its section, like the controls above and below it.
                .frame(width: 16, height: Theme.controlHeight, alignment: .trailing)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Information")
        .popover(isPresented: $shown, arrowEdge: .bottom) {
            Text(text)
                .font(.system(size: 12))
                .lineSpacing(2)
                .frame(width: 280, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
                .padding(12)
        }
    }
}
