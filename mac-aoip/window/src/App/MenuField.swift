// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// A menu that looks like the other square controls: shows what is chosen, opens the choices on a click.
import SwiftUI

/// One of several named choices, in a menu. Without a selection it shows a dash: the state is not known.
struct MenuField<Value: Hashable>: View {
    let options: [(value: Value, title: String)]
    let selection: Value?
    let select: (Value) -> Void

    var body: some View {
        Menu {
            // Choosing what is chosen already changes nothing, so it orders nothing.
            Picker("", selection: Binding { selection } set: { if let chosen = $0, chosen != selection { select(chosen) } }) {
                ForEach(options, id: \.value) { Text($0.title).tag(Optional($0.value)) }
            }
            .pickerStyle(.inline)
            .labelsHidden()
        } label: {
            HStack(spacing: 6) {
                Text(options.first { $0.value == selection }?.title ?? "–").font(Theme.value).lineLimit(1).truncationMode(.middle)
                Spacer(minLength: 4)
                Image(systemName: "chevron.up.chevron.down").font(.system(size: 9, weight: .semibold)).foregroundStyle(Theme.faintInk)
            }
            .padding(.horizontal, 7)
            .frame(height: Theme.controlHeight)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .controlFrame()
    }
}
