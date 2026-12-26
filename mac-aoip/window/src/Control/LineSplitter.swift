// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Cuts what comes from the socket into lines, and never keeps more than the contract allows for one.
import Foundation

/// Bytes in, whole lines out. A line longer than `limit` is dropped up to its newline.
public struct LineSplitter: Sendable {
    /// The longest line of the contract.
    public static let limit = 64 * 1024

    private var pending = Data()
    private var dropping = false

    /// A splitter that has seen nothing yet.
    public init() {}

    /// Takes the next bytes and gives the lines that are complete now, without their newline.
    public mutating func feed(_ bytes: Data) -> [Data] {
        var lines: [Data] = []
        var rest = bytes[...]
        while let end = rest.firstIndex(of: 0x0A) {
            if !dropping && pending.count + (end - rest.startIndex) <= Self.limit {
                lines.append(pending + rest[..<end])
            }
            pending.removeAll(keepingCapacity: true)
            dropping = false
            rest = rest[(end + 1)...]
        }
        if dropping || pending.count + rest.count > Self.limit {
            pending.removeAll(keepingCapacity: true)
            dropping = true
        } else {
            pending.append(rest)
        }
        return lines
    }
}
