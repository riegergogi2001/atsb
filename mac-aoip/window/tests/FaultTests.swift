// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// What counts as a fault, how heavy it is, and that a channel on one network or without audio is named.
import Foundation
import Testing
@testable import VSCControl

@Test func namesTheFaultsOfTheDevice() throws {
    #expect(try example().faults == [.noAddress(network: "B")])
    #expect(try example { $0["on"] = false; $0["clock"] = "none" }.faults == [.off])
    #expect(try example { $0["clock"] = "leading"; $0["lead"] = "prefer" }.faults == [.noAddress(network: "B")])
    #expect(try example { $0["clock"] = "none"; $0["driver"] = "away" }.faults == [.driverAway, .noClock, .noAddress(network: "B")])
    let alone = try example {
        var networks = $0["networks"] as! [[String: Any]]
        networks[1] = ["interface": "", "label": "", "ip": "", "speed": 0, "usb": false, "state": "not used", "out_mbps": 0, "in_mbps": 0]
        $0["networks"] = networks
    }
    #expect(alone.faults == [.oneNetworkOnly])
    #expect(try example { $0["networks"] = [Any]() }.faults == [.noNetwork])
    #expect(try running().faults.isEmpty)
}

@Test func saysThatProgramsAreNotHeardWithoutTheDriver() throws {
    let fault = try #require(try running { $0["driver"] = "away" }.faults.first)
    #expect(fault == .driverAway && fault.weight == .failure)
    #expect(fault.sentence == "Core Audio has not loaded the driver: programs are not heard.")
}

@Test func namesChannelsOverOneNetwork() throws {
    let state = try running(inputs: ["A and B", "A only", "A only", "B only", "asked for", ""], outputs: [["A and B"], ["A and B", "A only"], ["B only"]])
    #expect(state.faults == [.inputsOver(ways: "A only", channels: [2, 3]), .inputsOver(ways: "B only", channels: [4]),
                             .outputsOver(ways: "A only", channels: [2]), .outputsOver(ways: "B only", channels: [3])])
    #expect(state.faults.map(\.sentence) == ["Inputs 2-3: A only.", "Input 4: B only.", "Output 2: A only.", "Output 3: B only."])
    #expect(state.faults.allSatisfy { $0.weight == .warning }, "audio passes, so amber")
}

@Test func namesInputsWithoutAudioAndPutsThemFirst() throws {
    let state = try running(inputs: ["A only", "not found", "refused", "other rate", "no connection", "not found", "asked for"])
    #expect(state.faults == [.inputsSilent(channels: [2, 6], reason: "not found"), .inputsSilent(channels: [3], reason: "refused"),
                             .inputsSilent(channels: [4], reason: "other rate"), .inputsSilent(channels: [5], reason: "no connection"),
                             .inputsOver(ways: "A only", channels: [1])])
    #expect(state.faults.first?.sentence == "Inputs 2, 6: not found." && state.faults.first?.weight == .failure)
    #expect(try running(inputs: ["asked for", ""]).faults.isEmpty, "waiting for an answer and not patched are no faults")
}

@Test func doesNotRepeatOneNetworkForEveryChannel() throws {
    // Network B of the plain example has no address: every channel is then over A only, which the fault of the network already says.
    let state = try example {
        $0["inputs"] = [["peak_db": -120, "from": ["channel": "01", "unit": "SD16-1"], "state": "A only"], ["peak_db": -120, "from": ["channel": "02", "unit": "SD16-1"], "state": "not found"]]
        $0["outputs"] = [["source": "mac", "peak_db": -120, "to": [["unit": "SD16-1", "ways": "A only"]]]]
    }
    #expect(state.faults == [.inputsSilent(channels: [2], reason: "not found"), .noAddress(network: "B")])
}

@Test func leavesOutADirectionThatIsOff() throws {
    #expect(try running(inputs: ["not found"], outputs: [["A only"]]) { $0["receive"] = false }.faults == [.outputsOver(ways: "A only", channels: [1])])
    #expect(try running(inputs: ["not found"], outputs: [["A only"]]) { $0["transmit"] = false }.faults == [.inputsSilent(channels: [1], reason: "not found")])
}

@Test func drawsRunsOfChannelsTogether() {
    #expect(Fault.named("Input", [3]) == "Input 3")
    #expect(Fault.named("Output", [1, 2, 3, 7, 9, 10]) == "Outputs 1-3, 7, 9-10")
}

@Test func leadsTheClockOnlyWithoutUSBOnNetworkA() throws {
    let onUSB = try running(usbA: true) { $0["lead"] = "prefer" }
    #expect(!onUSB.mayLead && onUSB.effectiveLead == .never, "never, whatever lead says")
    let free = try running(usbB: true) { $0["lead"] = "prefer" }
    #expect(free.mayLead && free.effectiveLead == .prefer, "USB on B does not matter for the clock")
    #expect(try running().effectiveLead == .auto)
    #expect(ServiceState.unknown.mayLead)
}

@Test func warnsAboutUSBOnNetworksInUse() throws {
    #expect(try running().usbWarning == nil)
    #expect(try running(usbA: true).usbWarning == "Network A uses a USB adapter. Packets can arrive late when this Mac is busy.")
    #expect(try running(usbB: true).usbWarning == "Network B uses a USB adapter. Packets can arrive late when this Mac is busy.")
    #expect(try running(usbA: true, usbB: true).usbWarning == "Networks A and B use USB adapters. Packets can arrive late when this Mac is busy.")
    #expect(try running(usbA: true, usbB: true) { $0["lead"] = "never" }.usbWarning != nil, "it has nothing to do with the clock")
    // In the plain example network A is a USB adapter in use, network B has no address: one warning, and the fault stays.
    #expect(try example().usbWarning?.hasPrefix("Network A uses") == true && example().faults == [.noAddress(network: "B")])
}
