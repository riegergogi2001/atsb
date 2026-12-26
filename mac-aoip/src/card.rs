// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The sound card's idea of time. Its samples are counted by a line of its own, which follows the time of the network slowly and never jumps, because programs that play would hear that.
//! Which sample stands for which date of the network is one number: sound is copied from one to the other as it is, never converted.
use crate::clock::Map;
use crate::net::ticks;
use crate::shared::{Line, Shared};

const S: f64 = 1e9;
/// A distance is made up for in this time, s, with at most so much speed.
const CATCH_UP: f64 = 4.0;
const MOST_PULL: f64 = 100e-6;
/// So far off, s, the network has another time: then other dates, and no hunt after them.
const JUMP: f64 = 0.004;

/// Where the audio threads find the sound of a date.
#[derive(Clone, Copy)]
pub struct Dates { pub memory: Shared, /** Date less sample. */ pub ahead: i64, pub outs: usize, pub ins: usize }

pub struct Card {
    pub memory: Shared,
    /// Out and in.
    channels: (u16, u16),
    rate: u32,
    /// The line: sample `base`, a part of it included, was at `at` of now(); samples a second of this Mac.
    at: i64,
    base: f64,
    speed: f64,
    ahead: Option<i64>,
}

/// A date of the network at `t` of this Mac, with its part.
fn date(m: &Map, t: i64, rate: u32) -> f64 { (m.there + ((t - m.at) as f64 * m.speed) as i64) as f64 / S * rate as f64 }

impl Card {
    pub fn new(memory: Shared) -> Card { Card { memory, channels: (0, 0), rate: 0, at: 0, base: 0.0, speed: 1.0, ahead: None } }

    /// The sample at `t`.
    fn sample(&self, t: i64) -> f64 { self.base + (t - self.at) as f64 / S * self.speed * self.rate as f64 }

    /// Ten times a second: the time goes on, and other channels or another rate begin anew. `map`: the time of the network, if it is known.
    pub fn turn(&mut self, t: i64, map: Option<Map>, channels: (u16, u16), rate: u32) {
        let anew = (channels, rate) != (self.channels, self.rate);
        if anew { *self = Card { channels, rate, at: t, ..Card::new(self.memory) }; }
        let sample = self.sample(t);
        (self.at, self.base) = (t, sample);
        // Without the network the last speed is the best that we know.
        if let Some(m) = map {
            let there = date(&m, t, rate);
            let off = self.ahead.map(|a| there - a as f64 - sample).filter(|o| o.abs() < JUMP * rate as f64);
            if off.is_none() { self.ahead = Some((there - sample).round() as i64); }
            self.speed = m.speed * (1.0 + (off.unwrap_or(0.0) / rate as f64 / CATCH_UP).clamp(-MOST_PULL, MOST_PULL));
        }
        // The next whole sample: the driver counts in those.
        let whole = sample.ceil();
        let l = Line { host: ticks(t + ((whole - sample) / self.speed / rate as f64 * S) as i64), sample: whole as i64, ticks: ticks(1_000_000_000_000) as f64 / 1000.0 / self.speed / rate as f64 };
        if anew { self.memory.begin(channels, rate, l) } else { self.memory.clock(l) }
    }

    /// Where the sound of the dates is; None before the network has a time.
    pub fn dates(&self) -> Option<Dates> { Some(Dates { memory: self.memory, ahead: self.ahead?, outs: self.channels.0 as usize, ins: self.channels.1 as usize }) }
    /// The rate that somebody has chosen for the device.
    pub fn take_wanted_rate(&self) -> Option<u32> { self.memory.take_wanted_rate() }
    /// Whether Core Audio has loaded the driver.
    pub fn has_driver(&self) -> bool { self.memory.has_driver() }
    /// Whether a program uses it.
    pub fn is_running(&self) -> bool { self.memory.is_running() }
}

#[cfg(test)]
mod tests {
    use super::*;

    const N: i64 = 100_000_000;

    /// The driver's reading of the line: the sample at `t`.
    fn read(l: Line, t: i64) -> f64 { l.sample as f64 + (ticks(t) as f64 - l.host as f64) / l.ticks }

    #[test]
    fn the_line_follows_the_network_without_a_jump() {
        let mut c = Card::new(Shared::create().unwrap());
        // The network runs 60 ppm fast; our idea of its time moves by up to 0.1 ms from one look to the next.
        let map = |k: i64| Map { at: k * N, there: 50_000_000_000 + (k * N) + k * N / 1_000_000 * 60 + [0, 40_000, -60_000, 20_000][k as usize % 4], speed: 1.00006 };
        c.turn(0, Some(map(0)), (4, 4), 96000);
        let (ahead, generation) = (c.dates().unwrap().ahead, c.memory.format());
        let mut last = c.memory.line();
        for k in 1..3000 {
            c.turn(k * N, Some(map(k)), (4, 4), 96000);
            let l = c.memory.line();
            assert!((read(l, k * N) - read(last, k * N)).abs() < 0.02, "{k}: a jump of {}", read(l, k * N) - read(last, k * N));
            assert!((l.ticks / last.ticks - 1.0).abs() < 60e-6);
            if k > 300 {
                let off = date(&map(k), k * N, 96000) - ahead as f64 - read(l, k * N);
                assert!(off.abs() < 20.0, "{k}: {off} samples off");
            }
            last = l;
        }
        assert_eq!((c.dates().unwrap().ahead, c.memory.format()), (ahead, generation), "the same dates all the time");
    }

    #[test]
    fn another_time_of_the_network_moves_the_dates_and_not_the_line() {
        let mut c = Card::new(Shared::create().unwrap());
        c.turn(0, None, (2, 2), 48000);
        assert!(c.dates().is_none());
        let g = c.memory.format();
        c.turn(N, Some(Map { at: N, there: 7_000_000_000, speed: 1.0 }), (2, 2), 48000);
        let before = (c.memory.line(), c.dates().unwrap().ahead);
        c.turn(2 * N, Some(Map { at: 2 * N, there: 900_000_000_000, speed: 1.0 }), (2, 2), 48000);
        assert!((read(c.memory.line(), 2 * N) - read(before.0, 2 * N)).abs() < 0.01);
        assert_eq!((c.dates().unwrap().ahead - before.1, c.memory.format()), (892_900 * 48, g));
        c.turn(3 * N, None, (2, 2), 48000);
        assert_eq!(c.dates().unwrap().ahead - before.1, 892_900 * 48, "a leader that is away for a moment changes nothing");
        c.turn(4 * N, None, (16, 3), 96000);
        assert_eq!((c.memory.format().1, c.memory.format().2), ((16, 3), 96000));
        assert_ne!(c.memory.format().0, g.0);
    }
}
