// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The list of the channels of one direction: number, meter and details. Roomy for few channels, compact for many, scrolling under a fixed scale for very many.
import SwiftUI

/// One thing that is said about every channel besides its level.
struct ChannelDetail: Identifiable {
    let title: String
    /// Its width in a compact list, and under a long meter, where one detail without a width takes what the others leave.
    let width: (compact: CGFloat, roomy: CGFloat?)
    let cell: (Int) -> AnyView

    var id: String { title }

    init(_ title: String, compact: CGFloat, roomy: CGFloat?, @ViewBuilder cell: @escaping (Int) -> some View) {
        self.title = title
        width = (compact, roomy)
        self.cell = { AnyView(cell($0)) }
    }
}

/// Outputs or inputs. Up to four channels: a meter as long as the section, the details in a line below it. More: one line each, in columns.
/// More than `most`: the lines scroll, the scale and the names of the columns stay, and the list is as high as with `most`.
struct ChannelList: View {
    let count: Int
    let levels: MeterLevels
    let bank: KeyPath<MeterLevels, MeterLevels.Bank>
    let figures: KeyPath<MeterLevels, [Double]>
    let details: [ChannelDetail]
    @State private var scroll = ScrollWindow()

    /// The compact rows that are seen at once.
    static let most = 16
    private static let numberWidth: CGFloat = 16
    private static let gap: CGFloat = 8
    private static let space = "channel list"

    var body: some View {
        let density = Density(channels: count)
        VStack(spacing: 0) {
            heads(density)
            if count > Self.most {
                ScrollView(.vertical) {
                    rows(density, seen: scroll)
                        .background(GeometryReader { place in
                            Color.clear.onChange(of: place.frame(in: .named(Self.space)).minY, initial: true) { _, top in scroll.offset = -top }
                        })
                }
                .coordinateSpace(name: Self.space)
                .scrollIndicators(.never)
                .frame(height: CGFloat(Self.most) * density.rowHeight)
                .overlay(alignment: .topTrailing) {
                    ScrollThumb(scroll: scroll, seen: Self.most, count: count, rowHeight: density.rowHeight).offset(x: Self.gap)
                }
            } else {
                rows(density, seen: nil)
            }
        }
    }

    /// The line that stays: the dB scale above the meters and, in a compact list, the names of the columns.
    private func heads(_ density: Density) -> some View {
        HStack(alignment: .top, spacing: Self.gap) {
            Color.clear.frame(width: Self.numberWidth)
            MeterScale(density: density)
            if density == .compact {
                ForEach(details) { detail in
                    Text(detail.title).font(Theme.caption).foregroundStyle(Theme.faintInk).lineLimit(1).frame(width: detail.width.compact, alignment: .leading)
                }
            }
        }
        .frame(height: Theme.scaleHeight, alignment: .top)
    }

    private func rows(_ density: Density, seen: ScrollWindow?) -> some View {
        HStack(alignment: .top, spacing: Self.gap) {
            ChannelColumn(count: count, density: density, alignment: .trailing) { Text("\($0 + 1)").foregroundStyle(Theme.faintInk) }
                .frame(width: Self.numberWidth)
            let meters = MeterBank(levels: levels, bank: bank, figures: figures, count: count, density: density, seen: seen)
            switch density {
            case .compact:
                meters
                ForEach(details) { detail in
                    ChannelColumn(count: count, density: density, cell: detail.cell).frame(width: detail.width.compact)
                }
            case .roomy:
                meters.overlay(alignment: .top) { lines(density) }
            }
        }
        .background(rules(density))
    }

    /// The details of each channel in a line under its meter.
    private func lines(_ density: Density) -> some View {
        VStack(spacing: 0) {
            ForEach(0..<count, id: \.self) { n in
                HStack(spacing: Self.gap) {
                    ForEach(details) { detail in
                        Text(detail.title).font(Theme.caption).foregroundStyle(Theme.faintInk).fixedSize()
                        detail.cell(n).font(Theme.row).lineLimit(1).truncationMode(.middle)
                            .frame(width: detail.width.roomy, alignment: .leading)
                            .frame(maxWidth: detail.width.roomy == nil ? .infinity : nil, alignment: .leading)
                    }
                }
                .frame(height: density.rowHeight - density.meterBand - 4)
                .padding(.top, density.meterBand)
                .padding(.bottom, 4)
            }
        }
    }

    /// Hairlines between the channels of a compact list, to lead the eye along a row.
    private func rules(_ density: Density) -> some View {
        VStack(spacing: 0) {
            ForEach(0..<count, id: \.self) { _ in
                Theme.line.opacity(density == .compact ? 0.7 : 0).frame(height: 1).frame(height: density.rowHeight, alignment: .top)
            }
        }
    }
}
