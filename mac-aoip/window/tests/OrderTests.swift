// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Every order leaves as the line that interfaces.md names.
import Foundation
import Testing
@testable import VSCControl

/// The order as the service would read it.
func sent(_ order: Order) throws -> NSDictionary {
    let line = order.line
    #expect(line.last == 0x0A && line.dropLast().firstIndex(of: 0x0A) == nil, "one line, ended by a newline")
    return try #require(JSONSerialization.jsonObject(with: line) as? NSDictionary)
}

@Test func ordersAreThoseOfTheContract() throws {
    #expect(try sent(.on(false)) == ["on": false])
    #expect(try sent(.name("STAGE-1")) == ["name": "STAGE-1"])
    #expect(try sent(.rate(48000)) == ["rate": 48000])
    #expect(try sent(.channels(out: 8, in: 32)) == ["channels_out": 8, "channels_in": 32])
    #expect(try sent(.latency(ms: 2)) == ["latency_ms": 2])
    #expect(try sent(.networks(a: "en7", b: "en21")) == ["networks": ["en7", "en21"]])
    #expect(try sent(.networks(a: "en7", b: "")) == ["networks": ["en7", ""]])
    #expect(try sent(.source(output: 1, .tone)) == ["output": 1, "source": "tone"])
    #expect(try sent(.source(output: 0, .off)) == ["output": 0, "source": "off"])
    #expect(try sent(.tone(.init(kind: .pink, hz: 440, dbfs: -30))) == ["tone": ["kind": "pink", "hz": 440, "dbfs": -30]])
    #expect(try sent(.transmit(false)) == ["transmit": false])
    #expect(try sent(.receive(true)) == ["receive": true])
    #expect(try sent(.lead(.prefer)) == ["lead": "prefer"])
    #expect(try sent(.remoteAddress(true)) == ["remote_address": true])
    #expect(try sent(.resetCounts) == ["reset_counts": true])
}

@Test func onIsSentAsTrueOrFalseNotAsANumber() {
    #expect(String(decoding: Order.on(true).line, as: UTF8.self) == "{\"on\":true}\n")
}

@Test func theToneIsNeverAskedLouderThanAllowed() throws {
    let tone = try #require(try sent(.tone(.init(kind: .sine, hz: 1000, dbfs: 0)))["tone"] as? NSDictionary)
    #expect(tone["dbfs"] as? Double == -6)
}
