// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The counters of what went wrong with the audio since they were last set to zero.
import SwiftUI

struct CountersCard: View {
    @Environment(ServiceModel.self) private var model

    private static let info = """
        Gaps: samples that arrived over neither network and were replaced by silence.
        Late: packets that came after their time.
        Lost: packets that this Mac did not send, because it was held up or a network was away.

        All three stand still while everything is in order. Reset sets them to zero and notes the time.
        """

    var body: some View {
        let counts = model.counts
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text("Counters").font(Theme.title)
                Spacer(minLength: 8)
                Button("Reset") { model.send(.resetCounts) }.buttonStyle(SquareButtonStyle())
                InfoButton(text: Self.info)
            }
            .frame(height: Theme.controlHeight)
            HStack(spacing: 0) {
                count("Gaps", counts.gaps)
                count("Late", counts.late)
                count("Lost", counts.lost)
                Fact("Since", model.facts.since.isEmpty ? "–" : model.facts.since)
            }
        }
        .card()
    }

    private func count(_ title: String, _ value: Int) -> some View {
        Labeled(title) {
            Text(model.usable ? String(value) : "–").font(Theme.value).foregroundStyle(value > 0 ? Theme.failure : Theme.ink)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
