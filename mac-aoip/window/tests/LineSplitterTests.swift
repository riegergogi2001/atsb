// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Lines come whole however the socket cuts them, and one that is too long costs no memory.
import Foundation
import Testing
@testable import VSCControl

@Test func joinsPiecesToLines() {
    var splitter = LineSplitter()
    #expect(splitter.feed(Data("{\"a\"".utf8)).isEmpty)
    #expect(splitter.feed(Data(":1}\n{\"b\":2}\n{\"c\"".utf8)).map { String(decoding: $0, as: UTF8.self) } == ["{\"a\":1}", "{\"b\":2}"])
    #expect(splitter.feed(Data(":3}\n".utf8)).map { String(decoding: $0, as: UTF8.self) } == ["{\"c\":3}"])
}

@Test func dropsALineThatIsTooLong() {
    var splitter = LineSplitter()
    let piece = Data(repeating: 0x20, count: 40_000)
    #expect(splitter.feed(piece).isEmpty)
    #expect(splitter.feed(piece).isEmpty)
    #expect(splitter.feed(piece + Data("\nok\n".utf8)).map { String(decoding: $0, as: UTF8.self) } == ["ok"])
}
