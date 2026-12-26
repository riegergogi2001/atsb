// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The test tone: sine or pink noise, its frequency and its level. It only sets the tone; an output plays it when its source is Tone.
import SwiftUI
import VSCControl

struct ToneCard: View {
    @Environment(ServiceModel.self) private var model
    @State private var hz = 1000.0
    @State private var dbfs = -40.0
    @State private var dragging = false
    @FocusState private var editingHz: Bool

    var body: some View {
        let tone = model.facts.tone
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text("Tone").font(Theme.title)
                Spacer(minLength: 8)
                ChoiceBar(options: [(.sine, "Sine"), (.pink, "Pink")], selection: model.usable ? tone.kind : nil, segmentWidth: 44) { send(kind: $0) }
            }
            .frame(height: Theme.controlHeight)
            HStack(alignment: .bottom, spacing: 14) {
                Labeled("Frequency, Hz") {
                    TextField("", value: $hz, format: .number.grouping(.never).precision(.fractionLength(0)))
                        .textFieldStyle(.plain)
                        .font(Theme.value)
                        .multilineTextAlignment(.trailing)
                        .padding(.horizontal, 6)
                        .frame(width: 72, height: Theme.controlHeight)
                        .controlFrame()
                        .focused($editingHz)
                        .onSubmit {
                            hz = min(20000, max(20, hz))
                            send()
                            editingHz = false
                        }
                        .disabled(tone.kind == .pink)
                        .opacity(tone.kind == .pink ? 0.45 : 1)
                        .accessibilityLabel("Frequency in hertz")
                }
                Labeled("Level, dBFS") {
                    HStack(spacing: 8) {
                        Fader(value: level, range: -60...Order.loudestTone, name: "Level in dBFS") { dragging = $0 }
                        Text(String(format: "%.0f", dbfs)).font(Theme.value).frame(width: 24, alignment: .trailing)
                    }
                }
                .frame(maxWidth: .infinity)
            }
        }
        .card()
        .onChange(of: tone, initial: true) {
            if !editingHz { hz = tone.hz }
            if !dragging { dbfs = tone.dbfs }
        }
        .onChange(of: editingHz) { if !editingHz { hz = tone.hz } }
    }

    /// The level as the fader sets it: whole dB, and an order only when the hand moved it. A level that another client set stays as it is, fractions too.
    private var level: Binding<Double> {
        Binding { dbfs } set: { wanted in
            let whole = wanted.rounded()
            guard whole != dbfs else { return }
            dbfs = whole
            send()
        }
    }

    private func send(kind: ServiceState.Tone.Kind? = nil) {
        model.send(.tone(.init(kind: kind ?? model.facts.tone.kind, hz: hz, dbfs: dbfs)))
    }
}
