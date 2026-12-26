// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The model against the fake service on a socket of its own: orders while nobody looks, and letting go of the socket.
import Foundation
import Testing
@testable import ATSBVSC
@testable import VSCControl

/// tests/fake_service.py as a process, with every order it gets on its standard output.
final class FakeService {
    let path = NSTemporaryDirectory() + "vsc-" + UUID().uuidString.prefix(8) + ".sock"
    private let process = Process()
    private let output = Pipe()

    init(_ options: String...) throws {
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = ["python3", URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("fake_service.py").path, path, "--log"] + options
        process.standardOutput = output
        try process.run()
        for _ in 0..<100 where !FileManager.default.fileExists(atPath: path) { usleep(50_000) }
    }

    /// Ends the fake service and gives the orders it got, one a line.
    func stop() -> [String] {
        process.terminate()
        process.waitUntilExit()
        try? FileManager.default.removeItem(atPath: path)
        return String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).split(separator: "\n").map(String.init)
    }
}

/// Waits, at most `seconds`, until `holds` says yes.
@MainActor func eventually(within seconds: Double = 3, _ holds: () -> Bool) async -> Bool {
    for _ in 0..<Int(seconds * 20) where !holds() { try? await Task.sleep(for: .milliseconds(50)) }
    return holds()
}

@MainActor @Test func looksOnceAndLetsGoWhileNobodyLooks() async throws {
    let fake = try FakeService("--out", "32", "--in", "4")
    let model = ServiceModel(path: fake.path)
    #expect(await eventually { model.usable })
    #expect(model.facts.channelsOut == 32 && model.facts.channelsIn == 4 && model.facts.outputs.count == 32)
    #expect(await eventually { !model.isConnected }, "one state is enough for the menu bar icon")
    #expect(model.levels.outputs.now.isEmpty, "no meters while nobody looks")
    _ = fake.stop()
}

@MainActor @Test func sendsAnOrderWhileNobodyLooks() async throws {
    let fake = try FakeService()
    let model = ServiceModel(path: fake.path)
    #expect(await eventually { model.usable && !model.isConnected })
    // What the menu of the menu bar icon does after its menu has closed: there is no connection any more.
    model.send(.on(false))
    #expect(await eventually { !model.facts.on }, "the order arrived, and its effect is known before the next slow look")
    #expect(await eventually { !model.isConnected }, "and the socket is let go again")
    #expect(fake.stop() == [#"{"on":false}"#])
}

@MainActor @Test func hearsARefusalWhileNobodyLooks() async throws {
    let fake = try FakeService("--refuse")
    let model = ServiceModel(path: fake.path)
    #expect(await eventually { model.usable && !model.isConnected })
    model.send(.rate(48000))
    #expect(await eventually { model.refusal != nil })
    #expect(model.summary.action == .dismiss)
    _ = fake.stop()
}

@MainActor @Test func staysConnectedAndFollowsTheLevelsWhileSomebodyLooks() async throws {
    let fake = try FakeService("--out", "64", "--in", "2")
    let model = ServiceModel(path: fake.path)
    model.setLive(true)
    #expect(await eventually { model.levels.outputs.now.count == 64 && model.levels.inputs.now.count == 2 })
    #expect(model.isConnected)
    model.setLive(false)
    #expect(!model.isConnected && model.levels.outputs.now.isEmpty)
    _ = fake.stop()
}

@MainActor @Test func letsGoOfAServiceOfAnotherVersionToo() async throws {
    let fake = try FakeService("--bad")
    let model = ServiceModel(path: fake.path)
    #expect(await eventually { model.link == .unreadable })
    #expect(await eventually { !model.isConnected }, "hidden, the socket is not kept for lines that cannot be read")
    _ = fake.stop()
}

@MainActor @Test func saysWhenTheServiceIsAway() async throws {
    let model = ServiceModel(path: NSTemporaryDirectory() + "vsc-nobody.sock")
    #expect(await eventually { model.link == .away })
    #expect(!model.usable && model.summary.action == .retry)
}

@MainActor @Test func asksBeforeAnInterruptionAndNotOtherwise() async throws {
    let fake = try FakeService()
    let model = ServiceModel(path: fake.path)
    #expect(await eventually { model.usable })
    model.ask(.latency(ms: 2))
    #expect(model.awaitingConfirmation == nil)
    model.ask(.channels(out: 32, in: 4))
    #expect(model.awaitingConfirmation == .channels(out: 32, in: 4), "audio runs in the fake service")
    #expect(await eventually { model.facts.latencyMs == 2 })
    #expect(fake.stop() == [#"{"latency_ms":2}"#], "what waits for a yes has not been sent")
}
