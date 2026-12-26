// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// A fader lying on its side: a slot, marks, and a cap that is dragged. For the keyboard and for VoiceOver it is a slider.
import SwiftUI

struct Fader: View {
    @Binding var value: Double
    let range: ClosedRange<Double>
    let name: String
    /// `true` when somebody takes the cap, `false` when it is let go.
    let taken: (Bool) -> Void
    @State private var held = false
    private static let cap = CGSize(width: 26, height: 16)

    var body: some View {
        GeometryReader { room in
            let way = room.size.width - Self.cap.width
            let part = (value - range.lowerBound) / (range.upperBound - range.lowerBound)
            ZStack(alignment: .leading) {
                HStack(spacing: 0) {
                    ForEach(0..<9) { n in
                        if n > 0 { Spacer(minLength: 0) }
                        Theme.faintInk.opacity(0.6).frame(width: 1, height: 14)
                    }
                }
                .padding(.horizontal, Self.cap.width / 2)
                Capsule().fill(Theme.display).frame(height: 4).padding(.horizontal, Self.cap.width / 2 - 4)
                RoundedRectangle(cornerRadius: 2).fill(Theme.ink)
                    .overlay(Theme.lit.caution.frame(width: 2))
                    .frame(width: Self.cap.width, height: Self.cap.height)
                    .offset(x: way * min(1, max(0, part)))
            }
            .frame(maxHeight: .infinity)
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { drag in
                if !held { held = true; taken(true) }
                let there = min(1, max(0, (drag.location.x - Self.cap.width / 2) / way))
                value = range.lowerBound + there * (range.upperBound - range.lowerBound)
            }.onEnded { _ in
                held = false
                taken(false)
            })
        }
        .focusable()
        .onMoveCommand { way in
            let step: Double = way == .left || way == .down ? -1 : 1
            value = min(range.upperBound, max(range.lowerBound, value + step))
        }
        .accessibilityRepresentation { Slider(value: $value, in: range, step: 1) { Text(name) } }
    }
}
