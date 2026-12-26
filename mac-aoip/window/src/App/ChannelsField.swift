// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// How many channels the device receives and sends: the usual sizes in a menu, and any other pair of numbers behind "Custom…".
import SwiftUI
import VSCControl

/// The control of the header for the channels. Sizes read "inputs x outputs", as everywhere in the window.
struct ChannelsField: View {
    @Environment(ServiceModel.self) private var model
    @State private var choosing = false
    @State private var inputs = 4
    @State private var outputs = 4

    /// What the menu can show: one of the usual sizes, the size of the device when it is none of them, and the way to any other.
    private enum Size: Hashable {
        case both(Int)
        case other(inputs: Int, outputs: Int)
        case custom
    }

    private static let usual = [2, 4, 8, 16, 32, 64]
    /// The contract allows 1 to 64 each way.
    private static let allowed = 1...64

    var body: some View {
        let facts = model.facts
        let now: Size = facts.channelsIn == facts.channelsOut && Self.usual.contains(facts.channelsIn)
            ? .both(facts.channelsIn) : .other(inputs: facts.channelsIn, outputs: facts.channelsOut)
        MenuField(options: options(now), selection: model.usable ? now : nil) { chosen in
            switch chosen {
            case .both(let channels): model.ask(.channels(out: channels, in: channels))
            case .custom:
                (inputs, outputs) = (facts.channelsIn, facts.channelsOut)
                choosing = true
            case .other: break
            }
        }
        .frame(width: 104)
        .popover(isPresented: $choosing, arrowEdge: .bottom) { form }
    }

    private func options(_ now: Size) -> [(value: Size, title: String)] {
        var options = Self.usual.map { (value: Size.both($0), title: "\($0) x \($0)") }
        if case .other(let inputs, let outputs) = now { options.append((now, "\(inputs) x \(outputs)")) }
        return options + [(.custom, "Custom…")]
    }

    /// Two numbers and Apply.
    private var form: some View {
        HStack(alignment: .bottom, spacing: 10) {
            Labeled("In") { number($inputs, "Inputs") }
            Labeled("Out") { number($outputs, "Outputs") }
            Button("Apply", action: apply).buttonStyle(SquareButtonStyle()).keyboardShortcut(.defaultAction)
        }
        .padding(12)
        .foregroundStyle(Theme.ink)
        .background(Theme.plate)
    }

    private func number(_ value: Binding<Int>, _ name: String) -> some View {
        TextField("", value: value, format: .number)
            .textFieldStyle(.plain)
            .font(Theme.value)
            .multilineTextAlignment(.trailing)
            .padding(.horizontal, 6)
            .frame(width: 48, height: Theme.controlHeight)
            .controlFrame()
            .onSubmit(apply)
            .accessibilityLabel(name)
    }

    private func apply() {
        let wanted = (out: min(max(outputs, Self.allowed.lowerBound), Self.allowed.upperBound), in: min(max(inputs, Self.allowed.lowerBound), Self.allowed.upperBound))
        choosing = false
        if wanted != (model.facts.channelsOut, model.facts.channelsIn) { model.ask(.channels(out: wanted.out, in: wanted.in)) }
    }
}
