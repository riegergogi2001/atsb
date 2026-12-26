// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// One of the two networks: which interface of the Mac it uses, how it stands, and what passes.
import SwiftUI
import VSCControl

/// Network A (`index` 0) or B (1).
struct NetworkCard: View {
    let index: Int
    /// Room for the longest name that macOS gives an adapter.
    private static let menuWidth: CGFloat = 212
    /// Room for the longest address and the gap after it, so that it never touches the speed.
    private static let addressWidth: CGFloat = 138
    @Environment(ServiceModel.self) private var model

    var body: some View {
        let network = model.facts.networks.indices.contains(index) ? model.facts.networks[index] : nil
        let chosen = network?.interface ?? "", state = state(network)
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                SocketMark(lamp: state.colour)
                Text(index == 0 ? "Network A" : "Network B").font(Theme.title).fixedSize()
                Text(state.word).font(Theme.value).foregroundStyle(state.isFault ? state.colour : Theme.faintInk).fixedSize()
                Spacer(minLength: 0)
                MenuField(options: choices(chosen: network), selection: chosen, select: choose).frame(width: Self.menuWidth)
            }
            HStack(spacing: 0) {
                Fact(model.facts.remoteAddress ? "Address, open to changes" : "Address", text(network?.ip)).frame(width: Self.addressWidth)
                Fact("Speed", speed(network?.speed ?? 0))
                Fact("Out", traffic(\.out))
                Fact("In", traffic(\.in))
            }
        }
        .card()
    }

    /// How the network stands: the word beside its name, and the lamp of its socket.
    private func state(_ network: ServiceState.Network?) -> (word: String, colour: Color, isFault: Bool) {
        if !model.usable { return ("–", Theme.line, false) }
        if (network?.interface ?? "").isEmpty { return ("None", index == 0 ? Theme.failure : Theme.warning, true) }
        return switch network?.state {
        case .inUse: ("In use", Theme.fine, false)
        case .noAddress: ("No address", Theme.failure, true)
        case .notUsed, nil: ("Not used", Theme.line, false)
        }
    }

    /// The interfaces of the Mac, the one in use among them even if the service no longer lists it, and "None" for B.
    private func choices(chosen: ServiceState.Network?) -> [(value: String, title: String)] {
        var found = model.facts.interfaces.map { (name: $0.interface, label: $0.label, ip: $0.ip) }
        if let chosen, !chosen.interface.isEmpty, !found.contains(where: { $0.name == chosen.interface }) {
            found.append((chosen.interface, chosen.label, chosen.ip))
        }
        // The name of the system only where two adapters are called the same.
        let named = found.map { one in
            (value: one.name, title: found.filter { $0.label == one.label }.count > 1 ? "\(one.label) (\(one.name))" : one.label)
        }
        return index == 0 ? named : [(value: "", title: "None")] + named
    }

    private func choose(_ interface: String) {
        var both = model.facts.networks.map(\.interface) + ["", ""]
        both[index] = interface
        model.ask(.networks(a: both[0], b: both[1]))
    }

    private func text(_ value: String?) -> String {
        value.flatMap { $0.isEmpty ? nil : $0 } ?? "–"
    }

    private func speed(_ mbit: Int) -> String {
        mbit <= 0 ? "–" : mbit < 1000 ? "\(mbit) Mbit/s" : "\((Double(mbit) / 1000).formatted(.number.locale(Locale(identifier: "en_US")))) Gbit/s"
    }

    private func traffic(_ way: KeyPath<ServiceModel.Traffic, Double>) -> String {
        model.usable && model.traffic.indices.contains(index) ? String(format: "%.1f Mbit/s", model.traffic[index][keyPath: way]) : "–"
    }
}
