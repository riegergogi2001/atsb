// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The state line of interfaces.md is read as it stands there, and what does not fit is refused.
import Foundation
import Testing
@testable import VSCControl

@Test func readsTheExampleOfTheContract() throws {
    let state = try example()
    #expect(state.version == "0.2.0" && state.name == "ATSB-MAC" && state.on && state.rate == 96000 && state.latencyMs == 5)
    #expect(state.channelsOut == 1 && state.channelsIn == 2 && state.outputs.count == 1 && state.inputs.count == 2)
    #expect(state.lead == .auto && state.clock == .locked && state.driver == .running && state.leader == "02:53:3d:3d:fc:96")
    #expect(!state.remoteAddress && state.transmit && state.receive)
    #expect(state.networks.map(\.state) == [.inUse, .noAddress] && state.networks.map(\.usb) == [true, false])
    #expect(state.networks[0].outMbps == 10.4 && state.networks[0].speed == 1000)
    #expect(state.outputs[0].source == .mac && state.outputs[0].peakDb == -18.2)
    #expect(state.outputs[0].to.map(\.unit) == ["192.0.2.20"] && state.outputs[0].to.map(\.ways) == [ServiceState.Receiver.bothWays])
    #expect(state.inputs[0].from?.channel == "01" && state.inputs[0].from?.unit == "SD16-1" && state.inputs[0].state == .both)
    #expect(state.inputs[1].from == nil && state.inputs[1].state == .notPatched)
    #expect(state.tone == .init(kind: .sine, hz: 1000, dbfs: -40))
    #expect(state.since == "01:38:30")
}

@Test func readsUpToSixtyFourChannelsEachWay() throws {
    let state = try running(inputs: Array(repeating: "A and B", count: 64), outputs: Array(repeating: ["A and B"], count: 3))
    #expect(state.channelsIn == 64 && state.inputs.count == 64 && state.channelsOut == 3 && state.size == "64 x 3")
}

@Test func readsEveryStateOfAnInput() throws {
    for text in ["A and B", "A only", "B only", "asked for", "not found", "other rate", "no connection", "refused", ""] {
        let state = try example { $0["inputs"] = [["peak_db": -120, "from": NSNull(), "state": text]] }
        #expect(state.inputs[0].state.rawValue == text)
        #expect(state.inputs[0].isHeard == ["A and B", "A only", "B only"].contains(text))
    }
}

@Test func refusesWhatIsNotTheContract() {
    #expect(throws: (any Error).self) { try example { $0["clock"] = "free" } }
    #expect(throws: (any Error).self) { try example { $0["outputs"] = nil } }
    #expect(throws: (any Error).self) { try example { $0["channels_out"] = nil; $0["channels"] = 4 } }
    #expect(throws: (any Error).self) { try ServiceState.decode(line: Data("{\"error\":\"no\"}".utf8)) }
}

@Test func tellsLinesApart() throws {
    guard case .state = ServiceConnection.event(of: Data(contractExample.utf8)) else { Issue.record("state"); return }
    guard case .refused("No such interface.") = ServiceConnection.event(of: Data(#"{"error":"No such interface."}"#.utf8)) else {
        Issue.record("refusal"); return
    }
    guard case .unreadable = ServiceConnection.event(of: Data("{}".utf8)) else { Issue.record("unreadable"); return }
}

@Test func settledForgetsOnlyWhatMoves() throws {
    let quiet = try example().settled
    let moved = try example {
        $0["outputs"] = [["source": "mac", "peak_db": -3, "to": [["unit": "192.0.2.20", "ways": "A and B"]]]]
        $0["gaps"] = 7
        $0["late"] = 1
    }
    #expect(moved.settled == quiet)
    #expect(try example { $0["since"] = "02:00:00" }.settled != quiet)
    #expect(try example { $0["latency_ms"] = 2 }.settled != quiet)
    #expect(quiet.networks[0].outMbps == 0 && quiet.networks[0].ip == "192.0.2.10" && quiet.gaps == 0)
}

@Test func asksOnlyBeforeWhatWouldBeHeard() throws {
    let busy = try example()
    #expect(busy.isInterrupted(by: .rate(48000)) && busy.isInterrupted(by: .channels(out: 2, in: 2)))
    #expect(busy.isInterrupted(by: .transmit(false)) && busy.isInterrupted(by: .receive(false)))
    #expect(busy.isInterrupted(by: .networks(a: "en0", b: "")), "another interface breaks every flow")
    #expect(!busy.isInterrupted(by: .latency(ms: 1)) && !busy.isInterrupted(by: .transmit(true)) && !busy.isInterrupted(by: .on(false)))
    let idle = try example {
        $0["driver"] = "ready"
        $0["outputs"] = [["source": "mac", "peak_db": -120, "to": [Any]()]]
    }
    #expect(!idle.isInterrupted(by: .transmit(false)) && idle.isInterrupted(by: .receive(false)) && idle.isInterrupted(by: .rate(48000)))
    let silent = try example {
        $0["driver"] = "ready"
        $0["outputs"] = [["source": "mac", "peak_db": -120, "to": [Any]()]]
        $0["inputs"] = [["peak_db": -120, "from": NSNull(), "state": ""]]
    }
    #expect(!silent.isInterrupted(by: .networks(a: "en0", b: "")) && !silent.isInterrupted(by: .channels(out: 64, in: 64)))
    #expect(try !example { $0["on"] = false }.isInterrupted(by: .channels(out: 16, in: 16)))
}

@Test func asksBeforeTheAddressesAreOpened() throws {
    let state = try example()
    #expect(state.asksBefore(.remoteAddress(true)) && !state.asksBefore(.remoteAddress(false)))
    #expect(state.asksBefore(.rate(48000)) && !state.asksBefore(.latency(ms: 1)))
}

@Test func saysTheRealSizeInputsFirst() throws {
    #expect(try example().size == "2 x 1")
    #expect(try example { $0["receive"] = false }.size == "0 x 1")
    #expect(try example { $0["transmit"] = false }.size == "2 x 0")
}
