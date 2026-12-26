// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The state line of the service, as section 2 of interfaces.md gives it. Nothing here is made up: a line that does not fit is refused whole.
import Foundation

/// Everything the service says about itself, ten times a second.
public struct ServiceState: Decodable, Equatable, Sendable {
    /// `leading`: this device is the leader of the clock, which is as good as locked.
    public enum Clock: String, Decodable, Sendable { case locked, leading, heard, none }
    /// Whether this device may lead the clock: never, while no other does, or before all that are not preferred too.
    public enum Lead: String, Decodable, Sendable { case never, auto, prefer }
    /// `running`: a program uses the device. `away`: not installed, not loaded by Core Audio, or of another version.
    public enum Driver: String, Decodable, Sendable { case running, ready, away }
    /// What an output plays: the programs of the Mac, the test tone, or nothing.
    public enum Source: String, Decodable, Sendable { case mac, tone, off }

    /// One of the two networks. An empty `interface` is "none chosen".
    public struct Network: Decodable, Equatable, Sendable {
        /// `inUse`: audio really passes over it, by the word of the system and of the receivers.
        public enum State: String, Decodable, Sendable {
            case inUse = "in use", noAddress = "no address", notUsed = "not used"
        }
        /// The name of the system for it, for example en7.
        public var interface: String
        /// Its name for people.
        public var label: String
        /// Its IPv4 address, empty when it has none.
        public var ip: String
        /// Mbit/s as the system reports it, 0 when unknown.
        public var speed: Int
        /// The interface is a USB adapter: too uneven to lead the clock through it, and packets can come late over it.
        public var usb: Bool
        public var state: State
        /// What we send over it now, in Mbit/s.
        public var outMbps: Double
        /// What we receive over it now, in Mbit/s.
        public var inMbps: Double
    }

    /// An interface of the Mac that may be chosen for a network.
    public struct Interface: Decodable, Equatable, Sendable {
        /// The name of the system, which is what an order names.
        public var interface: String
        /// Its name for people.
        public var label: String
        /// Its IPv4 address, empty when it has none.
        public var ip: String
    }

    /// A receiver of an output, and the networks it asked for.
    public struct Receiver: Decodable, Equatable, Sendable {
        /// The name or address of the receiving device, or "Multicast".
        public var unit: String
        /// The networks it takes the output over, in the words of the service: "A and B", "A only", "B only".
        public var ways: String

        /// The word of `ways` for both networks.
        public static let bothWays = "A and B"
    }

    /// One channel that this device sends.
    public struct Output: Decodable, Equatable, Sendable {
        public var source: Source
        /// The highest level since the last line, in dBFS; `silence` and below is none.
        public var peakDb: Double
        /// Who receives it; empty when nobody does.
        public var to: [Receiver]
    }

    /// The channel of another device that an input is patched to.
    public struct Origin: Decodable, Equatable, Sendable {
        /// The name of the channel at its device, for example "01" or "Vox 1".
        public var channel: String
        /// The name of the sending device.
        public var unit: String
    }

    /// One channel that this device receives.
    public struct Input: Decodable, Equatable, Sendable {
        /// How the patch of an input stands: over which networks it arrives, or why it does not.
        public enum State: String, Decodable, Sendable {
            case both = "A and B", aOnly = "A only", bOnly = "B only", askedFor = "asked for", notFound = "not found"
            case otherRate = "other rate", noConnection = "no connection", refused, notPatched = ""
        }
        /// The highest level since the last line, in dBFS.
        public var peakDb: Double
        /// What it is patched to, nil when to nothing.
        public var from: Origin?
        public var state: State

        /// Audio arrives.
        public var isHeard: Bool { [.both, .aOnly, .bOnly].contains(state) }
    }

    /// The test tone as it is set; whether an output plays it is that output's `source`.
    public struct Tone: Codable, Equatable, Sendable {
        /// A sine, or pink noise.
        public enum Kind: String, Codable, Sendable { case sine, pink }
        public var kind: Kind
        /// The frequency of the sine, 20 to 20000.
        public var hz: Double
        /// The level, -60 to -6.
        public var dbfs: Double

        /// A tone to ask the service for.
        public init(kind: Kind, hz: Double, dbfs: Double) {
            self.kind = kind
            self.hz = hz
            self.dbfs = dbfs
        }
    }

    /// The version of the service.
    public var version: String
    /// Off: the service has left the network and sends nothing.
    public var on: Bool
    /// The name of the device on the network.
    public var name: String
    /// 48000 or 96000.
    public var rate: Int
    /// How many channels the device sends, 1 to 64: so many entries has `outputs`.
    public var channelsOut: Int
    /// How many channels the device receives, 1 to 64: so many entries has `inputs`.
    public var channelsIn: Int
    /// The reserve of the inputs: 1, 2, 5 or 10.
    public var latencyMs: Int
    /// Outputs are sent. Off makes the device 0 x n; never off together with `receive`.
    public var transmit: Bool
    /// Inputs are received.
    public var receive: Bool
    /// How our clock stands to the clock of the network.
    public var clock: Clock
    /// What was set for leading the clock; see `effectiveLead` for what it comes to.
    public var lead: Lead
    /// The identity of the clock leader, empty when there is none.
    public var leader: String
    /// How the sound card stands in Core Audio.
    public var driver: Driver
    /// A controller may change the addresses of the two chosen interfaces.
    public var remoteAddress: Bool
    /// Network A, then B.
    public var networks: [Network]
    /// What may be chosen for them.
    public var interfaces: [Interface]
    /// The channels sent, the first one first.
    public var outputs: [Output]
    /// The channels received.
    public var inputs: [Input]
    /// The test tone as it is set.
    public var tone: Tone
    /// Samples that neither network brought, since `since`.
    public var gaps: Int
    /// Packets that came after their time.
    public var late: Int
    /// Packets that this Mac did not send.
    public var lost: Int
    /// The time of day at which the counters were last zero.
    public var since: String

    /// The level below which the service means silence.
    public static let silence = -120.0

    /// What the window shows before the service has said anything: four empty channels, nothing chosen.
    public static let unknown = ServiceState(
        version: "", on: false, name: "", rate: 0, channelsOut: 4, channelsIn: 4, latencyMs: 0, transmit: true, receive: true, clock: .none, lead: .never, leader: "", driver: .away, remoteAddress: false, networks: [], interfaces: [],
        outputs: Array(repeating: Output(source: .off, peakDb: silence, to: []), count: 4),
        inputs: Array(repeating: Input(peakDb: silence, from: nil, state: .notPatched), count: 4),
        tone: Tone(kind: .sine, hz: 0, dbfs: -60), gaps: 0, late: 0, lost: 0, since: "")

    /// Reads one line of the service. Throws when it is not the contract.
    public static func decode(line: Data) throws -> ServiceState {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(ServiceState.self, from: line)
    }

    /// The same state without what moves all the time (levels, Mbit/s and the counters), so that two of them are equal as long as nothing was set and nothing changed.
    public var settled: ServiceState {
        var copy = self
        for n in copy.outputs.indices { copy.outputs[n].peakDb = Self.silence }
        for n in copy.inputs.indices { copy.inputs[n].peakDb = Self.silence }
        for n in copy.networks.indices {
            copy.networks[n].outMbps = 0
            copy.networks[n].inMbps = 0
        }
        (copy.gaps, copy.late, copy.lost) = (0, 0, 0)
        return copy
    }

    /// The clock is good enough to send and receive.
    public var clockHolds: Bool { clock == .locked || clock == .leading }

    /// The outputs carry audio now: somebody receives them, or a program plays.
    public var transmitCarries: Bool { on && transmit && (driver == .running || outputs.contains { !$0.to.isEmpty }) }

    /// The inputs carry audio now.
    public var receiveCarries: Bool {
        on && receive && (driver == .running || inputs.contains(where: \.isHeard))
    }

    /// True when carrying out `order` would be heard as a break, so that the window asks first.
    public func isInterrupted(by order: Order) -> Bool {
        switch order {
        case .rate, .channels, .networks: transmitCarries || receiveCarries
        case .transmit(false): transmitCarries
        case .receive(false): receiveCarries
        default: false
        }
    }

    /// True when the user is asked before `order` goes out: it would interrupt audio, or it opens this Mac to the audio network.
    public func asksBefore(_ order: Order) -> Bool {
        order == .remoteAddress(true) || isInterrupted(by: order)
    }

    /// What the device receives and sends as it really is, inputs first: "0 x 4" has no inputs and four outputs.
    public var size: String { "\(receive ? channelsIn : 0) x \(transmit ? channelsOut : 0)" }
}
