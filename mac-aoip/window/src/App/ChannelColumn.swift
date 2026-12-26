// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// One column of a channel list: one cell for each channel, as high as a meter row.
import SwiftUI

/// A column of `count` cells. All columns and the meters take their row height from `density`, which is what lines them up.
struct ChannelColumn<Cell: View>: View {
    let count: Int
    let density: Density
    var alignment = Alignment.leading
    @ViewBuilder let cell: (Int) -> Cell

    var body: some View {
        VStack(spacing: 0) {
            ForEach(0..<count, id: \.self) { n in
                cell(n).font(Theme.row).lineLimit(1).truncationMode(.middle)
                    .frame(maxWidth: .infinity, alignment: alignment)
                    .frame(height: density.meterBand)
                    .frame(height: density.rowHeight, alignment: .top)
            }
        }
    }
}
