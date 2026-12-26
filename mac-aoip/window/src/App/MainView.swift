// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The one window: every group on the top layer, in rows of sections of equal height, and the question before an order that needs one.
import SwiftUI
import VSCControl

struct MainView: View {
    @Environment(ServiceModel.self) private var model

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 0) {
            HeaderCard()
            Group {
                Theme.line.frame(height: 1)
                row(NetworkCard(index: 0), NetworkCard(index: 1))
                Theme.line.frame(height: 1)
                row(OutputsCard(), InputsCard())
                Theme.line.frame(height: 1)
                row(ToneCard(), CountersCard())
            }
            .disabled(!model.usable)
            .opacity(model.usable ? 1 : 0.5)
            Theme.line.frame(height: 1)
            credit
        }
        // As wide as the user likes, exactly as high as the channels need, and never higher than with 16 of them: more scroll inside their list.
        .frame(minWidth: 850, idealWidth: 860, maxWidth: .infinity)
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(Theme.ink)
        .background(Theme.plate.ignoresSafeArea())
        .toolbarBackground(.hidden, for: .windowToolbar)
        .toolbar {
            // Plain text in the title bar line, without the glass that macOS 26 puts behind toolbar items.
            if #available(macOS 26.0, *) {
                ToolbarItem(placement: .primaryAction) { StatusLine() }.sharedBackgroundVisibility(.hidden)
            } else {
                ToolbarItem(placement: .primaryAction) { StatusLine() }
            }
        }
        .confirmationDialog(model.awaitingConfirmation?.question ?? "", isPresented: confirming, presenting: model.awaitingConfirmation) { order in
            // Return says yes, but not to something that opens this Mac to others.
            if case .remoteAddress = order {
                Button(order.confirmation, role: .destructive) { model.send(order) }
                Button("Cancel", role: .cancel) {}.keyboardShortcut(.defaultAction)
            } else {
                Button(order.confirmation) { model.send(order) }
                Button("Cancel", role: .cancel) {}
            }
        } message: { order in
            Text(order.consequence)
        }
    }

    /// The last line of the window: who made it, and which version it is.
    private var credit: some View {
        HStack {
            Text(ATSBVSCApp.credit)
            Spacer()
            Text("\(ATSBVSCApp.name) \(ATSBVSCApp.version)")
        }
        .font(Theme.caption)
        .foregroundStyle(Theme.faintInk)
        .padding(.horizontal, Theme.inset)
        .padding(.vertical, 7)
    }

    private var confirming: Binding<Bool> {
        Binding { model.awaitingConfirmation != nil } set: { if !$0 { model.awaitingConfirmation = nil } }
    }

    /// Two sections side by side, equally wide and high, parted by a hairline.
    private func row(_ left: some View, _ right: some View) -> some View {
        HStack(alignment: .top, spacing: 0) {
            left
            Theme.line.frame(width: 1)
            right
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

private extension Order {
    /// The question before an order that interrupts audio.
    var question: String {
        switch self {
        case .rate(let rate): "Change the sample rate to \(rate / 1000) kHz?"
        case .channels(let outputs, let inputs): "Change to \(inputs) \(inputs == 1 ? "input" : "inputs") and \(outputs) \(outputs == 1 ? "output" : "outputs")?"
        case .networks: "Change the network interface?"
        case .transmit: "Turn Transmit off?"
        case .receive: "Turn Receive off?"
        case .remoteAddress: "Allow address changes by a controller?"
        default: ""
        }
    }

    /// The word on the button that says yes.
    var confirmation: String {
        switch self {
        case .transmit, .receive: "Turn Off"
        case .remoteAddress: "Allow"
        default: "Change"
        }
    }

    /// What follows from a yes.
    var consequence: String {
        switch self {
        case .remoteAddress: "Anyone on the audio network can then change the address of these two interfaces of this Mac. There is no password."
        default: "Audio is interrupted."
        }
    }
}
