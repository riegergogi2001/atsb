// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The state line that the contract gives as its example, read out of ../../interfaces.md itself, so that the tests fail when the contract moves on.
import Foundation
import Testing
@testable import VSCControl

/// The example of section 2 of interfaces.md: the indented lines after "State:".
let contractExample: String = {
    let contract = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("../../interfaces.md")
    let lines = (try? String(contentsOf: contract, encoding: .utf8))?.components(separatedBy: "\n") ?? []
    let after = lines.drop { $0 != "State:" }.dropFirst().drop { $0.isEmpty }
    return after.prefix { $0.hasPrefix("    ") }.joined(separator: "\n")
}()

/// The example as a state, after `change` has been made to it.
func example(_ change: (inout [String: Any]) -> Void = { _ in }) throws -> ServiceState {
    var object = try #require(JSONSerialization.jsonObject(with: Data(contractExample.utf8)) as? [String: Any], "the example of interfaces.md")
    change(&object)
    return try ServiceState.decode(line: JSONSerialization.data(withJSONObject: object))
}

/// The example with both networks in use, the USB adapter where `a` and `b` say, and `inputs` and `outputs` as given: states of inputs, and for each
/// output the ways of its receivers.
func running(usbA: Bool = false, usbB: Bool = false, inputs: [String] = ["A and B"], outputs: [[String]] = [["A and B"]],
             _ change: (inout [String: Any]) -> Void = { _ in }) throws -> ServiceState {
    try example {
        var networks = $0["networks"] as! [[String: Any]]
        networks[0]["usb"] = usbA
        networks[1]["usb"] = usbB
        networks[1]["state"] = "in use"
        networks[1]["ip"] = "198.51.100.10"
        $0["networks"] = networks
        $0["inputs"] = inputs.map { ["peak_db": -120, "from": $0.isEmpty ? NSNull() : ["channel": "01", "unit": "SD16-1"] as Any, "state": $0] }
        $0["outputs"] = outputs.map { ways in ["source": "mac", "peak_db": -120, "to": ways.map { ["unit": "SD16-1", "ways": $0] }] }
        $0["channels_in"] = inputs.count
        $0["channels_out"] = outputs.count
        change(&$0)
    }
}
