// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The level meters of one direction: a bar of segments, a held peak and a figure for each channel, in three drawings over each other by how often they change; and the dB scale that stands above them.
import SwiftUI
import VSCControl

/// Meters for `count` channels, one per row of `density`, so they line up with what stands beside and below them. `MeterScale` belongs above them.
/// All channels share each drawing: a redraw ten times a second is then one pass and no layout.
struct MeterBank: View {
    let levels: MeterLevels
    let bank: KeyPath<MeterLevels, MeterLevels.Bank>
    let figures: KeyPath<MeterLevels, [Double]>
    let count: Int
    let density: Density
    /// In a list that scrolls: what of it is seen, so that only that is drawn anew. Nil: all of it.
    let seen: ScrollWindow?

    /// The scale runs from here to 0 dBFS.
    fileprivate static let floor = -60.0
    /// Green below, yellow between, red above: -18 dBFS is the usual line level, and from -3 on there is hardly any room left.
    fileprivate static let zones: [(from: Double, colour: Color)] = [(floor, Theme.lit.fine), (-18, Theme.lit.caution), (-3, Theme.lit.failure)]
    fileprivate static let figureWidth: CGFloat = 38
    /// Between the edge of the black window and what is lit in it.
    fileprivate static let margin: CGFloat = 5

    var body: some View {
        // What never moves is drawn here once: the black windows and every segment unlit. This view does not read the levels.
        Canvas { context, size in
            let segments = Self.segments(in: size, density)
            drawWindows(in: &context, width: size.width)
            var unlit = Self.zones.map { _ in Path() }
            for n in 0..<count {
                for segment in 0..<segments { unlit[Self.zone(of: segment, among: segments)].addRect(box(n, segment)) }
            }
            for (zone, path) in unlit.enumerated() { context.fill(path, with: .color(Self.zones[zone].colour.opacity(0.17))) }
        }
        .overlay { MeterLights(levels: levels, bank: bank, meters: self) }
        .overlay { MeterFigures(levels: levels, figures: figures, meters: self) }
        .frame(maxWidth: .infinity)
        .frame(height: CGFloat(count) * density.rowHeight)
        .accessibilityLabel("Level meters, dBFS")
    }

    /// The channels to draw now.
    @MainActor fileprivate var rows: Range<Int> {
        seen?.rows(of: count, height: density.rowHeight, seen: ChannelList.most) ?? 0..<count
    }

    fileprivate func middle(of channel: Int) -> CGFloat {
        CGFloat(channel) * density.rowHeight + density.meterBand / 2
    }

    fileprivate static func segments(in size: CGSize, _ density: Density) -> Int {
        max(1, Int((size.width - figureWidth - 2 * margin) / density.pitch))
    }

    /// Where one segment of one channel lies.
    fileprivate func box(_ channel: Int, _ segment: Int) -> CGRect {
        return CGRect(x: Self.margin + CGFloat(segment) * density.pitch, y: middle(of: channel) - density.barHeight / 2, width: density.pitch - 1, height: density.barHeight)
    }

    fileprivate static func zone(of segment: Int, among segments: Int) -> Int {
        zone(of: level(of: segment, among: segments))
    }

    /// The dBFS at which a segment begins.
    private static func level(of segment: Int, among segments: Int) -> Double {
        floor - floor * Double(segment) / Double(segments)
    }

    /// The last segment that a level lights, or -1 for none.
    fileprivate static func segment(of db: Double, among segments: Int) -> Int {
        db <= floor ? -1 : min(segments - 1, Int((db - floor) / -floor * Double(segments)))
    }

    fileprivate static func zone(of db: Double) -> Int {
        zones.lastIndex { db >= $0.from - 0.001 } ?? 0
    }

    /// The black behind the meters: a window for each channel when they are far apart, one for all when they are close.
    private func drawWindows(in context: inout GraphicsContext, width: CGFloat) {
        let height = density.barHeight + 6
        let windows = density == .compact ? [CGRect(x: 0, y: 0, width: width, height: CGFloat(count) * density.rowHeight)]
            : (0..<count).map { CGRect(x: 0, y: CGFloat($0) * density.rowHeight + (density.meterBand - height) / 2, width: width, height: height) }
        for window in windows { context.fill(Path(roundedRect: window, cornerRadius: Theme.controlRadius), with: .color(Theme.display)) }
    }
}

/// The dB scale of a list of meters, printed on the plate above them: as wide as the meters, so its marks stand over their segments.
struct MeterScale: View {
    let density: Density

    var body: some View {
        Canvas { context, size in
            let width = CGFloat(MeterBank.segments(in: size, density)) * density.pitch - 1
            var marks = Path()
            for db in stride(from: MeterBank.floor, through: 0, by: 10) {
                marks.addRect(CGRect(x: MeterBank.margin + (width - 1) * CGFloat((db - MeterBank.floor) / -MeterBank.floor), y: size.height - 4, width: 1, height: 4))
            }
            context.fill(marks, with: .color(Theme.faintInk))
            for db in stride(from: MeterBank.floor, through: 0, by: density.scaleStep) {
                let anchor: UnitPoint = db == MeterBank.floor ? .leading : db == 0 ? .trailing : .center
                context.draw(Text(String(format: "%.0f", db)).font(Theme.caption).foregroundStyle(Theme.faintInk),
                             at: CGPoint(x: MeterBank.margin + width * CGFloat((db - MeterBank.floor) / -MeterBank.floor), y: 4), anchor: anchor)
            }
        }
        .frame(maxWidth: .infinity)
        .frame(height: Theme.scaleHeight)
        .accessibilityHidden(true)
    }
}

/// The lit segments: the level of each channel and its held peak. The only drawing that is made anew ten times a second, and it holds no text.
private struct MeterLights: View {
    let levels: MeterLevels
    let bank: KeyPath<MeterLevels, MeterLevels.Bank>
    let meters: MeterBank

    var body: some View {
        // Read here, not in the drawing: this is what makes the view follow the levels.
        let bank = levels[keyPath: bank], rows = meters.rows
        Canvas { context, size in
            let segments = MeterBank.segments(in: size, meters.density)
            // One path for each colour over all channels: three fills however many channels there are.
            var lit = MeterBank.zones.map { _ in Path() }
            for n in rows.clamped(to: 0..<bank.now.count) {
                let reached = MeterBank.segment(of: bank.now[n], among: segments), peak = MeterBank.segment(of: bank.held[n], among: segments)
                for segment in 0..<max(0, reached + 1) { lit[MeterBank.zone(of: segment, among: segments)].addRect(meters.box(n, segment)) }
                if peak > reached { lit[MeterBank.zone(of: peak, among: segments)].addRect(meters.box(n, peak)) }
            }
            for (zone, path) in lit.enumerated() { context.fill(path, with: .color(MeterBank.zones[zone].colour)) }
        }
    }
}

/// The held peak of each channel as a figure at the end of its meter, in a drawing of its own because it changes more rarely than the bars.
private struct MeterFigures: View {
    let levels: MeterLevels
    let figures: KeyPath<MeterLevels, [Double]>
    let meters: MeterBank

    var body: some View {
        let held = levels[keyPath: figures], rows = meters.rows
        Canvas { context, size in
            for n in rows {
                let peak = n < held.count ? held[n] : ServiceState.silence
                // The figure has the colour of its zone; in the green one it stays quiet.
                let colour = [Theme.displayText.opacity(0.75), Theme.lit.caution, Theme.lit.failure][MeterBank.zone(of: peak)]
                context.draw(Text(peak <= ServiceState.silence ? "-∞" : String(format: "%.1f", peak)).font(.system(size: 10, weight: .medium).monospacedDigit()).foregroundStyle(colour),
                             at: CGPoint(x: size.width - MeterBank.margin, y: meters.middle(of: n)), anchor: .trailing)
            }
        }
    }
}
