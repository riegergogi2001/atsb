// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// One connection to the socket of the service: reads its lines, sends orders, and says once when it is over.
import Foundation

/// A connection that lives once. When it has said `.closed` it is finished; whoever wants the service again makes a new one.
/// It waits in the kernel for the next line and has no timer.
public final class ServiceConnection: @unchecked Sendable {
    public enum Event: Sendable {
        case state(ServiceState)
        /// The service could not carry out an order; its text is for people.
        case refused(String)
        /// A line that is not the contract: probably another version of the service.
        case unreadable
        /// Not reached, or gone. Nothing follows.
        case closed
    }

    /// Where the service listens unless it was started with another path.
    public static let standardPath = "/var/run/atsb-aoip/control.sock"

    // Only touched on `queue`: that is what makes this class safe to pass around.
    private let queue = DispatchQueue(label: "atsb.vsc.connection", qos: .utility)
    private let path: String
    private let onEvent: @Sendable (Event) -> Void
    private var descriptor: Int32 = -1
    private var reading: DispatchSourceRead?
    private var lines = LineSplitter()
    private var over = false

    /// `onEvent` is called on a queue of this connection.
    public init(path: String, onEvent: @escaping @Sendable (Event) -> Void) {
        self.path = path
        self.onEvent = onEvent
    }

    /// Connects and begins to read. A service that is not there gives `.closed` at once.
    public func open() {
        queue.async { self.connect() }
    }

    /// Writes an order. One that is given right after `open` goes out as soon as the service is reached; without a service it is dropped.
    public func send(_ order: Order) {
        queue.async {
            guard self.descriptor >= 0 else { return }
            let line = order.line
            let written = line.withUnsafeBytes { write(self.descriptor, $0.baseAddress, $0.count) }
            if written != line.count { self.finish() }
        }
    }

    /// Ends the connection without an event: the caller knows.
    public func close() {
        queue.async {
            self.over = true
            self.finish()
        }
    }

    private func connect() {
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let capacity = MemoryLayout.size(ofValue: address.sun_path)
        guard !over, path.utf8.count < capacity else { return finish() }
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: path.utf8) }

        let socket = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard socket >= 0 else { return finish() }
        var yes: Int32 = 1
        setsockopt(socket, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))
        let reached = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(socket, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
        guard reached == 0, fcntl(socket, F_SETFL, O_NONBLOCK) == 0 else {
            Darwin.close(socket)
            return finish()
        }
        descriptor = socket
        let source = DispatchSource.makeReadSource(fileDescriptor: socket, queue: queue)
        source.setEventHandler { [weak self] in self?.read() }
        source.setCancelHandler { Darwin.close(socket) }
        reading = source
        source.resume()
    }

    private func read() {
        var buffer = [UInt8](repeating: 0, count: LineSplitter.limit)
        let count = Darwin.read(descriptor, &buffer, buffer.count)
        if count > 0 {
            for line in lines.feed(Data(buffer[..<count])) where !over { onEvent(Self.event(of: line)) }
        } else if count == 0 || (errno != EAGAIN && errno != EINTR) {
            finish()
        }
    }

    /// What one line of the service means.
    static func event(of line: Data) -> Event {
        struct Refusal: Decodable { let error: String }
        if let state = try? ServiceState.decode(line: line) { return .state(state) }
        if let refusal = try? JSONDecoder().decode(Refusal.self, from: line) { return .refused(refusal.error) }
        return .unreadable
    }

    private func finish() {
        reading?.cancel()
        reading = nil
        descriptor = -1
        if !over {
            over = true
            onEvent(.closed)
        }
    }
}
