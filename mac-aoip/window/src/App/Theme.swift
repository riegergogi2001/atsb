// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The measures, fonts and colours of the window, in one place, and the look of a section.
import SwiftUI

/// Sizes and colours that every view of the window shares, so that rows and columns line up.
enum Theme {
    /// Between a section and the hairline beside it.
    static let inset: CGFloat = 14
    static let padding: CGFloat = 10
    static let controlRadius: CGFloat = 3
    static let controlHeight: CGFloat = 22
    /// The line above the channels, with the column names and the dB scale.
    static let scaleHeight: CGFloat = 16
    /// The name of another device in a channel list.
    static let unitWidth: CGFloat = 88

    /// The lettering of the plate: DIN, as it is printed on gear. Figures and names that change are in the font of the system.
    static let title = Font.custom("DINAlternate-Bold", fixedSize: 17)
    static let caption = Font.custom("DINAlternate-Bold", fixedSize: 11)
    static let key = Font.custom("DINAlternate-Bold", fixedSize: 12)
    static let value = Font.system(size: 12, weight: .medium).monospacedDigit()
    static let row = Font.system(size: 11, weight: .medium).monospacedDigit()

    /// The front plate, cream by day and black by night, and what is printed on it. The colours are those of the icon.
    static let plate = shade(light: 0xe9e4d8, dark: 0x25272b)
    static let ink = shade(light: 0x1b1d21, dark: 0xe9e4d8)
    static let faintInk = shade(light: 0x625e55, dark: 0xa39f95)
    static let line = shade(light: 0xc9c2b2, dark: 0x3d4046)
    /// A control that is not pressed.
    static let control = shade(light: 0xf5f2ea, dark: 0x303338)

    static let fine = shade(light: 0x2f9a4b, dark: 0x3fae5a)
    static let warning = shade(light: 0xb25e00, dark: 0xf2a33a)
    static let failure = shade(light: 0xb8261c, dark: 0xff6a5c)

    /// The window of the meters, black in both, and what is lit in it.
    static let display = shade(light: 0x1b1d21, dark: 0x101114)
    static let displayText = Color(hex: 0xe9e4d8)
    static let lit = (fine: Color(hex: 0x4cc46a), caution: Color(hex: 0xf2b13a), failure: Color(hex: 0xff5a4a))

    private static func shade(light: UInt32, dark: UInt32) -> Color {
        Color(nsColor: NSColor(name: nil) { NSColor(Color(hex: $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? dark : light)) })
    }
}

private extension Color {
    init(hex: UInt32) {
        self.init(.sRGB, red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255)
    }
}

extension View {
    /// A section of the window: fills what its row gives it, so sections side by side are equally high. Hairlines part them, not boxes.
    func card() -> some View {
        padding(.horizontal, Theme.inset)
            .padding(.vertical, Theme.padding)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// The frame of a square control.
    func controlFrame() -> some View {
        background(Theme.control, in: RoundedRectangle(cornerRadius: Theme.controlRadius))
            .overlay(RoundedRectangle(cornerRadius: Theme.controlRadius).strokeBorder(Theme.line, lineWidth: 1))
    }
}

/// How much room a channel gets: up to four channels each has a long meter with its details below, more than that are one tight line each.
enum Density {
    case roomy, compact

    init(channels: Int) {
        self = channels > 4 ? .compact : .roomy
    }

    /// One channel, from hairline to hairline.
    var rowHeight: CGFloat { self == .compact ? 18 : 50 }
    /// The upper part of a row, in whose middle the meter lies. In a compact row it is the whole row.
    var meterBand: CGFloat { self == .compact ? 18 : 24 }
    var barHeight: CGFloat { self == .compact ? 8 : 14 }
    /// One segment of a meter and the gap after it.
    var pitch: CGFloat { self == .compact ? 3 : 4 }
    /// dB between two figures of the scale.
    var scaleStep: Double { self == .compact ? 30 : 10 }
}
