// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The levels of all channels and their held peaks. Kept apart from the rest of the state, so that ten new levels a second redraw the meters and nothing else.
import Observation
import VSCControl

/// What the meters draw. Changes only when a level really changed: silence costs nothing.
@MainActor @Observable
final class MeterLevels {
    /// The channels of one direction.
    struct Bank: Equatable {
        /// dBFS of the last line of the service.
        private(set) var now: [Double] = []
        /// The highest level of the last `holdLines` lines.
        private(set) var held: [Double] = []
        private var age: [Int] = []

        /// 1.5 s at ten lines a second.
        static let holdLines = 15

        mutating func take(_ levels: [Double]) {
            if levels.count != now.count {
                held = levels
                age = Array(repeating: 0, count: levels.count)
            }
            now = levels
            for n in levels.indices {
                if levels[n] >= held[n] {
                    held[n] = levels[n]
                    age[n] = 0
                } else if age[n] >= Self.holdLines {
                    held[n] = levels[n]
                    age[n] = 0
                } else if held[n] > ServiceState.silence {
                    age[n] += 1
                }
            }
        }
    }

    private(set) var outputs = Bank()
    private(set) var inputs = Bank()
    /// The held peaks as figures. Renewed on every third line only: figures cannot be read faster, and drawing text is what costs most.
    private(set) var outputFigures: [Double] = []
    private(set) var inputFigures: [Double] = []
    @ObservationIgnored private var lines = 0

    private static let figuresEvery = 3

    func take(_ state: ServiceState) {
        var next = outputs
        next.take(state.outputs.map(\.peakDb))
        if next != outputs { outputs = next }
        next = inputs
        next.take(state.inputs.map(\.peakDb))
        if next != inputs { inputs = next }
        if lines % Self.figuresEvery == 0 || outputFigures.count != outputs.held.count || inputFigures.count != inputs.held.count {
            if outputFigures != outputs.held { outputFigures = outputs.held }
            if inputFigures != inputs.held { inputFigures = inputs.held }
        }
        lines += 1
    }

    func clear() {
        if outputs != Bank() { outputs = Bank() }
        if inputs != Bank() { inputs = Bank() }
        if !outputFigures.isEmpty { outputFigures = [] }
        if !inputFigures.isEmpty { inputFigures = [] }
    }
}
