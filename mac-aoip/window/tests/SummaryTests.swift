// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The one line about how things stand: what it says, and whether it is green, amber or red.
import Foundation
import Testing
@testable import ATSBVSC
@testable import VSCControl

@MainActor @Test func saysBothNetworksOnlyWhenEveryChannelHasBoth() throws {
    let fine = Summary(link: .connected, facts: try running(), refusal: nil)
    #expect(fine.level == .fine && fine.text == "In operation on both networks.")
    let oneWay = Summary(link: .connected, facts: try running(inputs: ["A and B", "A only"]), refusal: nil)
    #expect(oneWay.level == .warning && oneWay.text == "Input 2: A only.")
    let receiver = Summary(link: .connected, facts: try running(outputs: [["A and B", "B only"]]), refusal: nil)
    #expect(receiver.level == .warning && receiver.text == "Output 1: B only.")
}

@MainActor @Test func isRedWhenSomebodyHasNoAudio() throws {
    let silent = Summary(link: .connected, facts: try running(inputs: ["A only", "not found"]), refusal: nil)
    #expect(silent.level == .failure && silent.text == "Input 2: not found. Input 1: A only.")
    let driver = Summary(link: .connected, facts: try running { $0["driver"] = "away" }, refusal: nil)
    #expect(driver.level == .failure && driver.text == "Core Audio has not loaded the driver: programs are not heard.")
    #expect(Summary(link: .connected, facts: try running(inputs: ["asked for"]), refusal: nil).level == .fine)
}

@MainActor @Test func putsTheUSBWarningBehindTheFaults() throws {
    let both = Summary(link: .connected, facts: try example(), refusal: nil)
    #expect(both.level == .warning && both.text.hasPrefix("Network B has no address. Network A uses a USB adapter."))
    let alone = Summary(link: .connected, facts: try running(usbB: true), refusal: nil)
    #expect(alone.level == .warning && alone.text.hasPrefix("Network B uses a USB adapter."))
}

@MainActor @Test func saysWhatIsWrongWithTheServiceBeforeAnythingElse() throws {
    let facts = try running(inputs: ["not found"])
    #expect(Summary(link: .away, facts: facts, refusal: "no").text == "The service is not running.")
    #expect(Summary(link: .away, facts: facts, refusal: nil).action == .retry)
    #expect(Summary(link: .unreadable, facts: facts, refusal: nil).level == .failure)
    #expect(Summary(link: .connecting, facts: .unknown, refusal: nil).level == .idle)
    let refused = Summary(link: .connected, facts: facts, refusal: "No such interface.")
    #expect(refused.text == "No such interface." && refused.action == .dismiss)
    let off = Summary(link: .connected, facts: try running { $0["on"] = false }, refusal: nil)
    #expect(off.level == .idle && off.text == "Off. Nothing is sent to the network.")
}
