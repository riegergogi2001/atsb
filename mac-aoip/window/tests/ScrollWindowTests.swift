// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Which rows of a long list are drawn: those that are seen and one or two beside them, never all 64.
import Testing
@testable import ATSBVSC

@MainActor @Test func drawsOnlyTheRowsThatAreSeen() {
    let scroll = ScrollWindow()
    #expect(scroll.rows(of: 64, height: 18, seen: 16) == 0..<19)
    scroll.offset = 18 * 20 + 5
    let middle = scroll.rows(of: 64, height: 18, seen: 16)
    #expect(middle.contains(20) && middle.contains(36) && middle.count <= 19, "rows 21 to 37 are seen, one of them in part")
    scroll.offset = 18 * 48
    #expect(scroll.rows(of: 64, height: 18, seen: 16) == 47..<64, "at the end nothing past the last row")
}
