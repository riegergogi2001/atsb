// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The orders that the window sends to the service, each as one line of JSON (section 2 of interfaces.md).
import Foundation

/// Something the service is asked to do. Inputs are patched in a controller, so there is no order for them here.
public enum Order: Equatable, Sendable {
    /// Off: the service leaves the network.
    case on(Bool)
    /// The name of the device on the network.
    case name(String)
    /// 48000 or 96000.
    case rate(Int)
    /// How many channels the device sends and receives, 1 to 64 each.
    case channels(out: Int, in: Int)
    /// The reserve of the inputs: 1, 2, 5 or 10 ms.
    case latency(ms: Int)
    /// One direction on or off. The service refuses to turn off the last one.
    case transmit(Bool)
    case receive(Bool)
    /// Whether the device may lead the clock.
    case lead(ServiceState.Lead)
    /// Whether a controller may change the addresses of the two chosen interfaces.
    case remoteAddress(Bool)
    /// The interfaces of network A and B; an empty `b` is none.
    case networks(a: String, b: String)
    /// Output 1 and up, or 0 for all of them.
    case source(output: Int, ServiceState.Source)
    /// Kind, frequency and level of the test tone.
    case tone(ServiceState.Tone)
    /// Sets the counters of gaps, late and lost to zero.
    case resetCounts

    /// The highest level that the tone may be asked for; the service takes more as this.
    public static let loudestTone = -6.0

    /// The line as it goes to the socket, with its newline.
    public var line: Data {
        let object: [String: Any] = switch self {
        case .on(let on): ["on": on]
        case .name(let name): ["name": name]
        case .rate(let rate): ["rate": rate]
        case .channels(let out, let `in`): ["channels_out": out, "channels_in": `in`]
        case .latency(let ms): ["latency_ms": ms]
        case .transmit(let on): ["transmit": on]
        case .receive(let on): ["receive": on]
        case .lead(let lead): ["lead": lead.rawValue]
        case .remoteAddress(let allowed): ["remote_address": allowed]
        case .networks(let a, let b): ["networks": [a, b]]
        case .source(let output, let source): ["output": output, "source": source.rawValue]
        case .tone(let tone): ["tone": ["kind": tone.kind.rawValue, "hz": tone.hz, "dbfs": min(tone.dbfs, Self.loudestTone)]]
        case .resetCounts: ["reset_counts": true]
        }
        // These objects are always valid JSON, so this cannot fail.
        var data = (try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys])) ?? Data("{}".utf8)
        data.append(0x0A)
        return data
    }
}
