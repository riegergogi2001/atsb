// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The head of the window: the name of the device, On and Off, the clock, and the settings of the whole device.
import SwiftUI
import VSCControl

struct HeaderCard: View {
    @Environment(ServiceModel.self) private var model
    @State private var name = ""
    @FocusState private var editingName: Bool

    private static let info = """
        ATSB VSC is a sound card whose other side is the audio network. It is compatible with Dante devices and is patched in their controller.

        This window only shows and sets what the background service does. Closing the window or quitting the app leaves the audio running; Off ends it.

        A change of the sample rate or of the channels interrupts the audio for a moment.

        Clock leader. Never: the device only follows. Auto: it leads while no other device does. Preferred: it leads before all devices that are not preferred too. \(ServiceState.leadNeedsPort)

        A flow goes over networks A and B at once when its receiver asks for both: then either cable may be pulled without a gap. A receiver that asks for one network gets one, and the lists say so. Network B may stay empty.

        The addresses are those that macOS has. A controller may change them only when the menu Network allows it.
        """

    var body: some View {
        let facts = model.facts
        HStack(alignment: .bottom, spacing: 10) {
            Labeled("Device name") {
                TextField("", text: $name)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12, weight: .semibold))
                    .padding(.horizontal, 6)
                    .frame(height: Theme.controlHeight)
                    .controlFrame()
                    .focused($editingName)
                    .onSubmit(rename)
                    .accessibilityLabel("Device name")
            }
            .frame(minWidth: 100, maxWidth: .infinity)
            Labeled("Power") {
                ChoiceBar(options: [(true, "On"), (false, "Off")], selection: model.usable ? facts.on : nil, segmentWidth: 34) { model.send(.on($0)) }
            }
            Labeled("Clock") { clock(facts) }.frame(width: 84, alignment: .leading)
            Labeled("Clock leader") {
                ChoiceBar(options: [(.never, "Never"), (.auto, "Auto"), (.prefer, "Preferred")], selection: model.usable ? facts.effectiveLead : nil,
                          segmentWidth: 60, allowed: { $0 == .never || facts.mayLead }) {
                    model.send(.lead($0))
                }
            }
            .help(facts.mayLead ? "" : ServiceState.leadNeedsPort)
            Labeled("Rate, kHz") {
                ChoiceBar(options: [(48000, "48"), (96000, "96")], selection: model.usable ? facts.rate : nil, segmentWidth: 30) { model.ask(.rate($0)) }
            }
            // The caption says what is really there while a direction is off, for example 0 x 4.
            Labeled(facts.transmit && facts.receive ? "Channels, In x Out" : "Channels, now \(facts.size)") { ChannelsField() }
            Labeled("Latency, ms") {
                ChoiceBar(options: [1, 2, 5, 10].map { ($0, String($0)) }, selection: model.usable ? facts.latencyMs : nil, segmentWidth: 26) { model.send(.latency(ms: $0)) }
            }
            InfoButton(text: Self.info + (facts.version.isEmpty ? "" : "\n\nService version \(facts.version)."))
        }
        .disabled(!model.usable)
        .opacity(model.usable ? 1 : 0.5)
        .card()
        .fixedSize(horizontal: false, vertical: true)
        .onChange(of: facts.name, initial: true) { if !editingName { name = facts.name } }
        .onChange(of: editingName) { if !editingName { name = facts.name } }
    }

    private func clock(_ facts: ServiceState) -> some View {
        let (colour, text): (Color, String) = switch facts.clock {
        case _ where !model.usable: (.secondary, "–")
        case .locked: (Theme.fine, "Locked")
        case .leading: (Theme.fine, "Leading")
        case .heard: (Theme.warning, "Heard")
        case .none: (Theme.failure, "None")
        }
        return StateMark(colour: colour, text: text).help(facts.leader.isEmpty ? "No leader" : "Leader \(facts.leader)")
    }

    private func rename() {
        let wanted = name.trimmingCharacters(in: .whitespaces)
        if !wanted.isEmpty && wanted != model.facts.name { model.send(.name(wanted)) }
        editingName = false
    }
}
