// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The outputs: a meter for each, what feeds it (the Mac, the tone, nothing), who receives it and over which networks.
import SwiftUI
import VSCControl

struct OutputsCard: View {
    @Environment(ServiceModel.self) private var model

    private static let sources: [(value: ServiceState.Source, title: String)] = [(.mac, "Mac"), (.tone, "Tone"), (.off, "Off")]
    private static let info = """
        Each output plays what the programs of the Mac send to the device "ATSB VSC", or the test tone, or nothing. "All" sets every output at once. After every start of the service no output plays the tone.

        Receivers are patched in the controller, not here. "A and B" means that the receiver takes the output over both networks; "A only" or "B only" that it asked for one, so that cable must not be pulled.

        Transmit off: the device has no outputs on the network, for example 0 x 4.

        The meters show the peak in dBFS and hold the highest value for 1.5 seconds. Yellow begins at -18 dBFS, red at -3 dBFS.
        """

    var body: some View {
        let facts = model.facts
        let outputs = facts.outputs
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text("Outputs").font(Theme.title)
                Spacer(minLength: 8)
                Text("Transmit").font(Theme.caption).foregroundStyle(Theme.faintInk)
                ChoiceBar(options: [(true, "On"), (false, "Off")], selection: model.usable ? facts.transmit : nil, segmentWidth: 30) {
                    model.ask(.transmit($0))
                }
                Text("All").font(Theme.caption).foregroundStyle(Theme.faintInk).padding(.leading, 6)
                ChoiceBar(options: Self.sources, selection: common(outputs), segmentWidth: 36) { model.send(.source(output: 0, $0)) }
                    .disabled(!facts.transmit)
                InfoButton(text: Self.info)
            }
            ChannelList(count: outputs.count, levels: model.levels, bank: \.outputs, figures: \.outputFigures, details: [
                ChannelDetail("Source", compact: 92, roomy: 92) { n in
                    ChoiceBar(options: Self.sources, selection: outputs[n].source, segmentWidth: 30, height: 16) { model.send(.source(output: n + 1, $0)) }
                },
                ChannelDetail("To", compact: Theme.unitWidth, roomy: nil) { receiver(outputs[$0].to) },
                ChannelDetail("Networks", compact: 50, roomy: 50) { ways(outputs[$0].to) },
            ])
            .disabled(!facts.transmit)
            .opacity(facts.transmit ? 1 : 0.35)
        }
        .card()
    }

    /// The source of all outputs when they agree.
    private func common(_ outputs: [ServiceState.Output]) -> ServiceState.Source? {
        guard model.usable, let first = outputs.first?.source, outputs.allSatisfy({ $0.source == first }) else { return nil }
        return first
    }

    @ViewBuilder private func receiver(_ to: [ServiceState.Receiver]) -> some View {
        if let first = to.first {
            Text(to.count > 1 ? "\(first.unit) +\(to.count - 1)" : first.unit)
                .help(to.map { "\($0.unit): \($0.ways)" }.joined(separator: "\n"))
        } else {
            Text("–").foregroundStyle(Theme.faintInk.opacity(0.6))
        }
    }

    @ViewBuilder private func ways(_ to: [ServiceState.Receiver]) -> some View {
        if let first = to.first {
            let same = to.allSatisfy { $0.ways == first.ways }
            Text(same ? first.ways : "Mixed").foregroundStyle(same && first.ways == ServiceState.Receiver.bothWays ? Theme.ink : Theme.warning)
        } else {
            Text("–").foregroundStyle(Theme.faintInk.opacity(0.6))
        }
    }
}
