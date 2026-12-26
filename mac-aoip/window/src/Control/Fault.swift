// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// What is wrong in a state of the service, in the order of its weight and in words for people.

/// One thing that keeps the device from working fully.
public enum Fault: Equatable, Sendable {
    /// How bad a fault is: audio still passes, or it does not.
    public enum Weight: Sendable { case warning, failure }

    /// The device is switched off: nothing else is expected to work.
    case off
    /// Core Audio has not loaded the driver, so no program reaches the device.
    case driverAway
    /// No leader of the clock is heard, so nothing is sent.
    case noClock
    /// No interface is chosen for network A, so there is no network at all.
    case noNetwork
    /// A leader is heard, but our clock does not follow it yet.
    case clockNotLocked
    /// Network A or B has an interface without an address.
    case noAddress(network: String)
    /// Network A has an interface and an address, and still nothing passes over it.
    case networkANotInUse
    /// Network B is not chosen or not in use: the device works, without a second way.
    case oneNetworkOnly
    /// Inputs, counted from 1, that are patched and get no audio; `reason` is the word of the service, for example "not found".
    case inputsSilent(channels: [Int], reason: String)
    /// Inputs that arrive over one network while the device has two; `ways` is the word of the service, "A only" or "B only".
    case inputsOver(ways: String, channels: [Int])
    /// Outputs with a receiver that takes them over one network while the device has two.
    case outputsOver(ways: String, channels: [Int])

    /// One short sentence.
    public var sentence: String {
        switch self {
        case .off: "Off. Nothing is sent to the network."
        case .driverAway: "Core Audio has not loaded the driver: programs are not heard."
        case .noClock: "No clock on the network."
        case .noNetwork: "No network is chosen."
        case .clockNotLocked: "Clock heard, not locked yet."
        case .noAddress(let network): "Network \(network) has no address."
        case .networkANotInUse: "Network A is not in use."
        case .oneNetworkOnly: "One network only."
        case .inputsSilent(let channels, let reason): "\(Self.named("Input", channels)): \(reason)."
        case .inputsOver(let ways, let channels): "\(Self.named("Input", channels)): \(ways)."
        case .outputsOver(let ways, let channels): "\(Self.named("Output", channels)): \(ways)."
        }
    }

    /// Red for what leaves somebody without audio, amber for what only takes the second network away.
    public var weight: Weight {
        switch self {
        case .driverAway, .noClock, .noNetwork, .networkANotInUse, .inputsSilent, .noAddress(network: "A"): .failure
        case .off, .clockNotLocked, .noAddress, .oneNetworkOnly, .inputsOver, .outputsOver: .warning
        }
    }

    /// "Input 3" or "Inputs 1-3, 7": the channels by their numbers, runs drawn together.
    static func named(_ kind: String, _ channels: [Int]) -> String {
        var runs: [ClosedRange<Int>] = []
        for channel in channels.sorted() {
            if let last = runs.last, last.upperBound + 1 == channel {
                runs[runs.count - 1] = last.lowerBound...channel
            } else {
                runs.append(channel...channel)
            }
        }
        let list = runs.map { $0.count == 1 ? "\($0.lowerBound)" : "\($0.lowerBound)-\($0.upperBound)" }.joined(separator: ", ")
        return "\(kind)\(channels.count == 1 ? "" : "s") \(list)"
    }
}

extension ServiceState {
    /// Why the clock cannot be led while network A is a USB adapter.
    public static let leadNeedsPort = "Leading the clock needs a Thunderbolt or built-in Ethernet port on network A. A USB adapter is too uneven for it."

    /// The device may lead the clock: network A is no USB adapter. The service refuses the order otherwise.
    public var mayLead: Bool { networks.first?.usb != true }

    /// What `lead` comes to: "never" whenever the device may not lead, whatever was set.
    public var effectiveLead: Lead { mayLead ? lead : .never }

    /// A warning, not a fault, while a network that is in use runs over a USB adapter; nil otherwise.
    public var usbWarning: String? {
        let names = zip(["A", "B"], networks).filter { $0.1.usb && $0.1.state == .inUse }.map(\.0)
        switch names.count {
        case 0: return nil
        case 1: return "Network \(names[0]) uses a USB adapter. Packets can arrive late when this Mac is busy."
        default: return "Networks A and B use USB adapters. Packets can arrive late when this Mac is busy."
        }
    }

    /// The faults of this state, the heaviest first. Off hides the others: nothing is expected to work then.
    public var faults: [Fault] {
        guard on else { return [.off] }
        var found = deviceFaults
        guard !found.contains(.noNetwork) else { return found }
        // Whatever is wrong with a network itself already says that channels have one network or none.
        found += channelFaults(bothNetworks: found.allSatisfy { [.driverAway, .noClock, .clockNotLocked].contains($0) })
        // Stable: within one weight the order of finding stays.
        return found.filter { $0.weight == .failure } + found.filter { $0.weight == .warning }
    }

    /// What is wrong with the driver, the clock and the two networks.
    private var deviceFaults: [Fault] {
        var found: [Fault] = []
        if driver == .away { found.append(.driverAway) }
        switch clock {
        case .none: found.append(.noClock)
        case .heard: found.append(.clockNotLocked)
        case .locked, .leading: break
        }
        let a = networks.first, b = networks.dropFirst().first
        guard let a, !a.interface.isEmpty else { return found + [.noNetwork] }
        if a.state == .noAddress { found.append(.noAddress(network: "A")) }
        // Without a clock nothing is sent, so "not in use" says nothing new then.
        else if a.state != .inUse && clockHolds { found.append(.networkANotInUse) }
        if b == nil || b?.interface.isEmpty == true { found.append(.oneNetworkOnly) }
        else if b?.state == .noAddress { found.append(.noAddress(network: "B")) }
        else if b?.state != .inUse && clockHolds { found.append(.oneNetworkOnly) }
        return found
    }

    /// What is wrong with single channels: inputs without audio always, and, while the device itself has both networks, channels that use one.
    private func channelFaults(bothNetworks: Bool) -> [Fault] {
        var found: [Fault] = []
        func group<Key: Hashable>(_ pairs: [(Key, Int)], _ fault: (Key, [Int]) -> Fault) {
            var order: [Key] = [], channels: [Key: [Int]] = [:]
            for (key, channel) in pairs {
                if channels[key] == nil { order.append(key) }
                channels[key, default: []].append(channel)
            }
            found += order.map { fault($0, channels[$0] ?? []) }
        }
        if receive {
            let numbered = inputs.enumerated().map { (state: $0.element.state, channel: $0.offset + 1) }
            group(numbered.filter { [.notFound, .otherRate, .noConnection, .refused].contains($0.state) }.map { ($0.state.rawValue, $0.channel) }) {
                .inputsSilent(channels: $1, reason: $0)
            }
            if bothNetworks {
                group(numbered.filter { $0.state == .aOnly || $0.state == .bOnly }.map { ($0.state.rawValue, $0.channel) }) { .inputsOver(ways: $0, channels: $1) }
            }
        }
        if transmit && bothNetworks {
            let single = outputs.enumerated().flatMap { output in
                Set(output.element.to.map(\.ways)).subtracting([Receiver.bothWays]).sorted().map { ($0, output.offset + 1) }
            }
            group(single.sorted { $0.0 < $1.0 }) { .outputsOver(ways: $0, channels: $1) }
        }
        return found
    }
}
