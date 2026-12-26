// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The test tone of one output: off until somebody asks for it, never louder than MOST_DBFS, and without a click.

/// Loudest level that can be chosen, dB below full scale: people stand in front of what plays it.
pub const MOST_DBFS: f64 = -6.0;
/// Level after a start.
pub const START_DBFS: f64 = -40.0;
/// Full scale of 24 bits.
pub const FULL: f64 = 8388607.0;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind { Sine, Pink }

/// The generator of one output.
#[derive(Clone)]
pub struct Tone {
    /// What sounds now, and what was asked for. Kind and frequency change only while it is silent.
    now: (Kind, f64),
    wish: (Kind, f64),
    /// Peak of now and where it goes, by `step` a sample; full scale is 1.
    gain: f64,
    goal: f64,
    step: f64,
    phase: f64,
    seed: u32,
    pink: [f64; 3],
}

/// A fade takes this part of a second.
const FADES_A_SECOND: f64 = 100.0;

impl Default for Tone {
    fn default() -> Self {
        Tone { now: (Kind::Sine, 1000.0), wish: (Kind::Sine, 1000.0), gain: 0.0, goal: 0.0, step: 0.0, phase: 0.0, seed: 0x1234567, pink: [0.0; 3] }
    }
}

impl Tone {
    /// What it plays from now on, after a fade of 10 ms. A frequency outside of 20 to 20000 Hz and a level above MOST_DBFS are brought back to the limit.
    pub fn set(&mut self, on: bool, hz: f64, dbfs: f64, kind: Kind) {
        let hz = if hz.is_nan() { 1000.0 } else { hz.clamp(20.0, 20000.0) };
        let dbfs = if dbfs.is_nan() { START_DBFS } else { dbfs.min(MOST_DBFS) };
        self.wish = (kind, hz);
        self.goal = if on { 10f64.powf(dbfs / 20.0) } else { 0.0 };
        self.step = self.goal.max(self.gain) * FADES_A_SECOND;
    }
    /// The next sample, 24 bits with sign.
    pub fn next(&mut self, rate: u32) -> i32 {
        if self.gain == 0.0 {
            if self.goal == 0.0 { return 0; }
            if self.now != self.wish { (self.now, self.phase) = (self.wish, 0.0); }
        }
        let (goal, step) = (if self.now == self.wish { self.goal } else { 0.0 }, self.step / rate as f64);
        self.gain += (goal - self.gain).clamp(-step, step);
        let wave = match self.now {
            (Kind::Sine, hz) => {
                self.phase = (self.phase + hz / rate as f64).fract();
                (self.phase * std::f64::consts::TAU).sin()
            }
            (Kind::Pink, _) => self.noise(),
        };
        (wave * self.gain * FULL) as i32
    }

    /// Pink noise, -3 dB an octave: white noise through three low passes, with the numbers that Paul Kellet published. Its rare peaks are cut at full scale.
    fn noise(&mut self) -> f64 {
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        let w = self.seed as f64 / u32::MAX as f64 * 2.0 - 1.0;
        for (p, (keep, take)) in self.pink.iter_mut().zip([(0.99765, 0.0990460), (0.96300, 0.2965164), (0.57000, 1.0526913)]) { *p = *p * keep + w * take; }
        ((self.pink.iter().sum::<f64>() + w * 0.1848) * 0.2).clamp(-1.0, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn play(t: &mut Tone, n: usize) -> Vec<i32> { (0..n).map(|_| t.next(96000)).collect() }
    fn peak(v: &[i32]) -> i32 { v.iter().map(|s| s.abs()).max().unwrap() }

    #[test]
    fn is_silent_until_asked() { assert_eq!(peak(&play(&mut Tone::default(), 1000)), 0); }

    #[test]
    fn has_the_level_asked_for() {
        let mut t = Tone::default();
        t.set(true, 1000.0, -40.0, Kind::Sine);
        play(&mut t, 2000);
        assert!((peak(&play(&mut t, 960)) - 83886).abs() <= 1);
    }

    #[test]
    fn is_never_louder_than_allowed() {
        for (kind, level) in [(Kind::Sine, 0.0), (Kind::Pink, 0.0), (Kind::Sine, f64::NAN), (Kind::Sine, f64::INFINITY)] {
            let mut t = Tone::default();
            t.set(true, 1000.0, level, kind);
            assert!(peak(&play(&mut t, 96000)) <= (FULL * 0.5012) as i32, "{kind:?} {level}");
        }
    }

    #[test]
    fn has_the_frequency_asked_for_within_limits() {
        for (asked, crossings) in [(1000.0, 1000), (1.0, 20), (90000.0, 20000), (f64::NAN, 1000)] {
            let mut t = Tone::default();
            t.set(true, asked, -20.0, Kind::Sine);
            play(&mut t, 1000);
            let v = play(&mut t, 96000);
            let up = v.windows(2).filter(|w| w[0] < 0 && w[1] >= 0).count() as i32;
            assert!((up - crossings).abs() <= 1, "{asked}: {up}");
        }
    }

    #[test]
    fn fades_without_a_click() {
        let mut t = Tone::default();
        t.set(true, 100.0, -6.0, Kind::Sine);
        let mut v = play(&mut t, 3333);
        t.set(false, 100.0, -6.0, Kind::Sine);
        v.extend(play(&mut t, 960));
        // A sine of 100 Hz moves by 27500 a sample at most, the fade of 960 samples adds 4400.
        assert!(v.windows(2).all(|w| (w[1] - w[0]).abs() < 32000));
        assert!(peak(&v[2000..]) > 4000000);
        assert_eq!(peak(&play(&mut t, 100)), 0);
    }

    #[test]
    fn pink_noise_is_there_and_falls_with_the_frequency() {
        let mut t = Tone::default();
        t.set(true, 1000.0, -20.0, Kind::Pink);
        play(&mut t, 1000);
        let v = play(&mut t, 96000);
        let power = |d: usize| v.windows(d + 1).map(|w| ((w[d] - w[0]) as f64).powi(2)).sum::<f64>();
        assert!(peak(&v) > 100000);
        // White noise has the same difference at every distance; pink has a larger one the further apart.
        assert!(power(100) > 1.5 * power(1));
    }
}
