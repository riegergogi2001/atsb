// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// A small name above a control or a value: the way every setting and every figure of the window is labelled.
import SwiftUI

/// A caption above a control of the common height.
struct Labeled<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content

    init(_ title: String, @ViewBuilder content: () -> Content) {
        self.title = title
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(Theme.caption).foregroundStyle(Theme.faintInk).fixedSize()
            content.frame(height: Theme.controlHeight)
        }
    }
}

/// A caption above a figure that is only read.
struct Fact: View {
    let title: String
    let value: String

    init(_ title: String, _ value: String) {
        self.title = title
        self.value = value
    }

    var body: some View {
        Labeled(title) {
            Text(value).font(Theme.value).lineLimit(1).truncationMode(.middle).help(value)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// A coloured square and a word: the state of a clock, a network, the device.
struct StateMark: View {
    let colour: Color
    let text: String

    var body: some View {
        HStack(spacing: 6) {
            RoundedRectangle(cornerRadius: 1.5).fill(colour).frame(width: 14, height: 6)
            Text(text).font(Theme.value).lineLimit(1)
        }
    }
}
