// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// What the window knows of the service, and when it talks to it: all the time while somebody looks, a short look every few seconds otherwise.
import Foundation
import Observation
import VSCControl

/// The state of the service for the views, and the way orders go out.
///
/// Split by how often things change, so that a view is redrawn only for what it shows: `levels` ten times a second, `traffic` and `counts` when a
/// figure changes, `facts` when something was set or happened.
@MainActor @Observable
final class ServiceModel {
    enum Link: Equatable {
        /// Nothing heard yet.
        case connecting
        case connected
        /// The service answers, but not with the lines of the contract.
        case unreadable
        /// Nobody listens on the socket.
        case away
    }

    /// Mbit/s of one network, to one decimal.
    struct Traffic: Equatable {
        var out = 0.0
        var `in` = 0.0
    }

    /// The counters of what went wrong. Apart from `facts`, because they run exactly when things are bad, and the lists need not be laid out for them.
    struct Counts: Equatable {
        var gaps = 0
        var late = 0
        var lost = 0
    }

    private(set) var link = Link.connecting
    /// The last state without levels, traffic and counters; `ServiceState.unknown` before the first one.
    private(set) var facts = ServiceState.unknown
    private(set) var traffic: [Traffic] = []
    private(set) var counts = Counts()
    /// The answer of the service to an order it did not carry out.
    private(set) var refusal: String?
    /// An order that waits for the user's yes.
    var awaitingConfirmation: Order?
    let levels = MeterLevels()

    /// Seconds between two looks while neither window nor menu is open: enough for the menu bar icon.
    private static let slowLook = 5
    /// The Mbit/s are taken from every tenth line.
    private static let trafficEvery = 10
    /// Seconds until the next try while the window is open and the service is away.
    private static let retryAfter = 3.0
    /// State lines to wait for after an order while nobody looks: the first one was on its way before the order, the answer comes with the next.
    private static let linesAfterOrder = 2

    @ObservationIgnored private let path: String
    @ObservationIgnored private var connection: ServiceConnection?
    /// Counts connections, so that a late event of an old one is not taken for news.
    @ObservationIgnored private var serial = 0
    @ObservationIgnored private var live = false
    /// State lines taken so far.
    @ObservationIgnored private var lines = 0
    /// State lines still awaited before a connection that nobody looks at is let go.
    @ObservationIgnored private var lingering = 0
    @ObservationIgnored private var timer: DispatchSourceTimer?

    init(path: String) {
        self.path = path
        setLive(false)
        connect()
    }

    /// True while orders can be sent.
    var usable: Bool { link == .connected }

    /// The socket is held now. While nobody looks it is held only for the moment of a look or of an order.
    var isConnected: Bool { connection != nil }

    /// `true` while the window is seen or a menu is open: stay connected and follow the levels. `false`: let go of the socket and only look now and then.
    func setLive(_ wanted: Bool) {
        timer?.cancel()
        timer = nil
        live = wanted
        if wanted {
            if connection == nil { connect() }
        } else {
            drop()
            levels.clear()
            let look = DispatchSource.makeTimerSource(queue: .main)
            look.schedule(deadline: .now() + .seconds(Self.slowLook), repeating: .seconds(Self.slowLook), leeway: .seconds(1))
            look.setEventHandler { [weak self] in MainActor.assumeIsolated { self?.connect() } }
            look.resume()
            timer = look
        }
    }

    /// Tries the service again now.
    func retry() {
        refusal = nil
        connect()
    }

    /// Sends an order, after a question when the state says that one is due.
    func ask(_ order: Order) {
        if facts.asksBefore(order) {
            awaitingConfirmation = order
        } else {
            send(order)
        }
    }

    /// Sends an order now. While nobody looks there is no connection: one is opened for the order and let go when its answer is in.
    func send(_ order: Order) {
        refusal = nil
        if connection == nil { connect() }
        if !live { lingering = Self.linesAfterOrder }
        connection?.send(order)
    }

    func dismissRefusal() {
        refusal = nil
    }

    private func connect() {
        drop()
        let id = serial
        let made = ServiceConnection(path: path) { [weak self] event in
            DispatchQueue.main.async { MainActor.assumeIsolated { self?.take(event, from: id) } }
        }
        connection = made
        made.open()
    }

    private func drop() {
        connection?.close()
        connection = nil
        serial += 1
    }

    private func take(_ event: ServiceConnection.Event, from id: Int) {
        guard id == serial else { return }
        switch event {
        case .state(let state):
            set(\.link, .connected)
            set(\.facts, state.settled)
            set(\.counts, Counts(gaps: state.gaps, late: state.late, lost: state.lost))
            // Once a second: a figure that changes ten times a second cannot be read, and each change lays out the window again.
            if lines % Self.trafficEvery == 0 || traffic.count != state.networks.count {
                set(\.traffic, state.networks.map { Traffic(out: ($0.outMbps * 10).rounded() / 10, in: ($0.inMbps * 10).rounded() / 10) })
            }
            lines += 1
            if live {
                levels.take(state)
            } else if lingering > 0 {
                lingering -= 1
            } else {
                drop()
            }
        case .refused(let text):
            refusal = text
        case .unreadable:
            set(\.link, .unreadable)
            // A look is over when it has an answer, whatever the answer is.
            if !live { drop() }
        case .closed:
            connection = nil
            set(\.link, .away)
            levels.clear()
            guard live else { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + Self.retryAfter) { [weak self] in
                MainActor.assumeIsolated {
                    guard let self, self.live, self.connection == nil else { return }
                    self.connect()
                }
            }
        }
    }

    /// Writes only what changed: an equal value would still redraw every view that reads it.
    private func set<Value: Equatable>(_ keyPath: ReferenceWritableKeyPath<ServiceModel, Value>, _ value: Value) {
        if self[keyPath: keyPath] != value { self[keyPath: keyPath] = value }
    }
}
