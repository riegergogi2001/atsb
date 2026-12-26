// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The inputs: a meter for each, the channel of another device it comes from, and over which networks it arrives.
import SwiftUI
import VSCControl

struct InputsCard: View {
    @Environment(ServiceModel.self) private var model

    private static let info = """
        Inputs are patched in the controller, not here. This list shows where each input comes from and whether it arrives over both networks.

        "Asked for": the sender has not answered yet. "Other rate": the sender runs at another sample rate. "Not found": no device of that name is on the network.

        Receive off: the device has no inputs on the network, for example 4 x 0.
        """

    var body: some View {
        let facts = model.facts
        let inputs = facts.inputs
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text("Inputs").font(Theme.title)
                Spacer(minLength: 8)
                Text("Receive").font(Theme.caption).foregroundStyle(Theme.faintInk)
                ChoiceBar(options: [(true, "On"), (false, "Off")], selection: model.usable ? facts.receive : nil, segmentWidth: 30) {
                    model.ask(.receive($0))
                }
                InfoButton(text: Self.info)
            }
            ChannelList(count: inputs.count, levels: model.levels, bank: \.inputs, figures: \.inputFigures, details: [
                ChannelDetail("From", compact: Theme.unitWidth, roomy: nil) { n in
                    if let from = inputs[n].from {
                        Text(from.unit).help(from.unit)
                    } else {
                        Text("–").foregroundStyle(Theme.faintInk.opacity(0.6))
                    }
                },
                ChannelDetail("Channel", compact: 50, roomy: 64) { n in
                    let name = inputs[n].from?.channel ?? "–"
                    Text(name).help(name)
                },
                ChannelDetail("State", compact: 92, roomy: 92) { state(inputs[$0].state) },
            ])
            .opacity(facts.receive ? 1 : 0.35)
        }
        .card()
    }

    @ViewBuilder private func state(_ state: ServiceState.Input.State) -> some View {
        switch state {
        case .both: Text("A and B")
        case .aOnly: Text("A only").foregroundStyle(Theme.warning)
        case .bOnly: Text("B only").foregroundStyle(Theme.warning)
        case .askedFor: Text("Asked for").foregroundStyle(Theme.faintInk)
        case .notFound: Text("Not found").foregroundStyle(Theme.failure)
        case .otherRate: Text("Other rate").foregroundStyle(Theme.failure)
        case .noConnection: Text("No connection").foregroundStyle(Theme.failure)
        case .refused: Text("Refused").foregroundStyle(Theme.failure)
        case .notPatched: Text("Not patched").foregroundStyle(Theme.faintInk.opacity(0.6))
        }
    }
}
