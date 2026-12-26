// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// What is wrong, said once, in the title bar line of the window, with the one button that helps. Empty while all is well, so the page never moves.
import SwiftUI

struct StatusLine: View {
    @Environment(ServiceModel.self) private var model

    var body: some View {
        let summary = model.summary
        HStack(spacing: 8) {
            if summary.level != .fine {
                RoundedRectangle(cornerRadius: 1.5).fill(summary.colour).frame(width: 14, height: 6)
                Text(summary.text).font(.system(size: 12, weight: summary.level == .failure ? .semibold : .regular)).lineLimit(1).help(summary.text)
            }
            switch summary.action {
            case .retry: Button("Retry") { model.retry() }.buttonStyle(SquareButtonStyle())
            case .dismiss: Button("Dismiss") { model.dismissRefusal() }.buttonStyle(SquareButtonStyle())
            case nil: EmptyView()
            }
        }
        .padding(.horizontal, 6)
        .accessibilityElement(children: .contain)
    }
}
