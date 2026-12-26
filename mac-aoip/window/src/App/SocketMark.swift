// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The network socket of the icon, small, whose lamps say how its network stands.
import SwiftUI

struct SocketMark: View {
    let lamp: Color

    var body: some View {
        Canvas { context, _ in
            context.fill(Path(CGRect(x: 0, y: 0, width: 7, height: 3)), with: .color(lamp))
            context.fill(Path(CGRect(x: 15, y: 0, width: 7, height: 3)), with: .color(lamp))
            var socket = Path()
            socket.addLines([(0, 5), (22, 5), (22, 17), (17, 17), (17, 20), (14, 20), (14, 22), (8, 22), (8, 20), (5, 20), (5, 17), (0, 17)].map { CGPoint(x: $0.0, y: $0.1) })
            socket.closeSubpath()
            context.fill(socket, with: .color(Theme.display))
            for n in 0..<6 { context.fill(Path(CGRect(x: 2.5 + Double(n) * 3, y: 5, width: 1.5, height: 5)), with: .color(Theme.lit.caution)) }
        }
        .frame(width: 22, height: 22)
        .accessibilityHidden(true)
    }
}
