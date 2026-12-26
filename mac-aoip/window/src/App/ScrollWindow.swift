// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// How far a long channel list is scrolled. Kept apart, so that scrolling redraws the meters and the thumb and nothing else.
import Observation
import SwiftUI

/// The part of a scrolling list that is seen.
@MainActor @Observable
final class ScrollWindow {
    /// Points that have left over the top.
    var offset: CGFloat = 0

    /// The rows that are seen, with one to spare at each end, out of `count` rows of `height` in a window of `seen` rows.
    func rows(of count: Int, height: CGFloat, seen: Int) -> Range<Int> {
        let first = max(0, Int(offset / height) - 1)
        return first..<min(count, first + seen + 3)
    }
}

/// The mark at the edge of a scrolling list that says where in it one is. Drawn by us, because the scroll bar of the system takes room when it is
/// set to stay, and the columns under the fixed scale would no longer stand under their names.
struct ScrollThumb: View {
    let scroll: ScrollWindow
    /// Rows seen, and rows in all.
    let seen: Int
    let count: Int
    let rowHeight: CGFloat

    var body: some View {
        let room = CGFloat(seen) * rowHeight, part = CGFloat(seen) / CGFloat(count)
        let top = min(room * (1 - part), max(0, scroll.offset / (CGFloat(count) * rowHeight) * room))
        Capsule().fill(Theme.faintInk.opacity(0.7))
            .frame(width: 3, height: room * part)
            .offset(y: top)
            .frame(height: room, alignment: .top)
            .accessibilityHidden(true)
    }
}
