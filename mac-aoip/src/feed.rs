// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Sound on its way between a device of this Mac and the network, in either direction: a ring that one thread fills and one empties, and the change from the speed of the one to that of
//! the other. The two crystals never agree, so the reader follows how full the ring is, slowly enough that nobody hears it. No calls of the system here, and nobody waits for anybody.
use std::sync::atomic::{AtomicI64, AtomicU32, AtomicU64, Ordering};
use std::sync::Arc;

/// Channels of the ring: as many as we have outputs, and inputs.
pub const CHANNELS: usize = 4;
/// Frames that the ring holds.
const RING: usize = 1 << 14;
/// Samples around a place that make a new one, and places between two samples that are worked out beforehand.
const TAPS: usize = 48;
const PHASES: usize = 512;
/// So far behind the newest sample we read, ns: two of the usual buffers of 512 at 48 kHz, and some for a busy Mac.
const BEHIND: i64 = 28_000_000;
/// The most that the speed is changed by: twice what two bad crystals need.
const MOST_PULL: f64 = 400e-6;

/// What both ends share.
pub struct Feed {
    ring: Vec<[AtomicU32; CHANNELS]>,
    /// Frames written since the start.
    written: AtomicU64,
    /// Time of this Mac when the last of them was there, ns.
    at: AtomicI64,
    /// Frames a second of the Mac's device.
    pub rate: u32,
}

impl Feed {
    pub fn new(rate: u32) -> Arc<Feed> {
        Arc::new(Feed { ring: (0..RING).map(|_| Default::default()).collect(), written: AtomicU64::new(0), at: AtomicI64::new(0), rate })
    }
    /// Appends `frames` of `channels` samples each; what is more than CHANNELS is left out, fewer are repeated: left and right are on 1 and 2, and on 3 and 4. `at`: when they were there. Called by one thread only.
    pub fn write(&self, frames: &[f32], channels: usize, at: i64) {
        if channels == 0 { return; }
        let mut n = self.written.load(Ordering::Relaxed);
        for f in frames.chunks_exact(channels) {
            let place = &self.ring[n as usize % RING];
            for (c, p) in place.iter().enumerate() { p.store(f[c % channels].to_bits(), Ordering::Relaxed); }
            n += 1;
        }
        self.at.store(at, Ordering::Release);
        self.written.store(n, Ordering::Release);
    }

    /// Frames written, and when the last of them was there. Taken together: a write may come between.
    fn state(&self) -> (u64, i64) {
        let mut at = self.at.load(Ordering::Acquire);
        for _ in 0..3 {
            let n = self.written.load(Ordering::Acquire);
            let again = self.at.load(Ordering::Acquire);
            if again == at { return (n, at); }
            at = again;
        }
        (self.written.load(Ordering::Acquire), at)
    }
}

/// The end that reads, at `rate` of the network.
pub struct Reader {
    feed: Arc<Feed>,
    /// Weights of the samples around a place, for each of the places worked out beforehand, and one more to reach the next sample.
    table: Vec<[f32; TAPS]>,
    /// Where we read, in frames of the ring since its start, and how far one sample of the network goes.
    pos: f64,
    step: f64,
    /// The same without the correction.
    plain: f64,
    playing: bool,
    /// How far we are from where we should be, smoothed, and when that was looked at.
    off: f64,
    looked: i64,
    breaks: u64,
}

/// Time in which a distance is made up for, and over which it is smoothed, s.
const CATCH_UP: f64 = 2.0;
const SMOOTH: f64 = 0.2;

/// Weights of a low pass that ends at `cut` of the Mac's rate (0.5: half of it), with a Kaiser window: what lies above would come back as other tones.
fn table(cut: f64) -> Vec<[f32; TAPS]> {
    const BETA: f64 = 8.0;
    let bessel = |x: f64| (1..30).fold((1.0, 1.0), |(sum, t), k| { let t = t * (x / 2.0 / k as f64).powi(2); (sum + t, t) }).0;
    (0..=PHASES).map(|p| {
        let w: [f64; TAPS] = std::array::from_fn(|k| {
            let x = k as f64 - (TAPS / 2 - 1) as f64 - p as f64 / PHASES as f64;
            let edge = 1.0 - (x / (TAPS / 2) as f64).powi(2);
            let sinc = if x == 0.0 { 1.0 } else { let a = std::f64::consts::TAU * cut * x; a.sin() / a };
            if edge < 0.0 { 0.0 } else { sinc * bessel(BETA * edge.sqrt()) }
        });
        let sum: f64 = w.iter().sum();
        w.map(|v| (v / sum) as f32)
    }).collect()
}

impl Reader {
    pub fn new(feed: Arc<Feed>, rate: u32) -> Reader {
        let plain = feed.rate as f64 / rate as f64;
        Reader { table: table(0.46 / plain.max(1.0)), pos: 0.0, step: plain, plain, playing: false, off: 0.0, looked: 0, breaks: 0, feed }
    }
    /// Before the next samples are taken: follows the speed. `now`: time of this Mac.
    pub fn follow(&mut self, now: i64) {
        let (written, at) = self.feed.state();
        let (rate, behind) = (self.feed.rate as f64, BEHIND as f64 / 1e9 * self.feed.rate as f64);
        let goal = written as f64 + (now - at) as f64 / 1e9 * rate - behind;
        if !self.playing {
            if now - at > BEHIND / 2 || goal < TAPS as f64 { return; }
            (self.playing, self.pos, self.step, self.off) = (true, goal, self.plain, 0.0);
        } else if (goal - self.pos).abs() > behind / 2.0 && now - at <= BEHIND / 2 {
            self.stop();
        }
        let passed = (now - self.looked).clamp(0, 100_000_000) as f64 / 1e9;
        self.looked = now;
        self.off += (goal - self.pos - self.off) * (passed / SMOOTH).min(1.0);
        self.step = self.plain * (1.0 + (self.off / CATCH_UP / rate).clamp(-MOST_PULL, MOST_PULL));
    }

    fn stop(&mut self) {
        self.playing = false;
        self.breaks += 1;
    }
    /// The next frame; silence while the Mac gives none.
    pub fn next(&mut self) -> [f32; CHANNELS] {
        let mut out = [0.0; CHANNELS];
        if !self.playing { return out; }
        let (whole, part) = (self.pos as u64, self.pos.fract() * PHASES as f64);
        if whole + TAPS as u64 / 2 >= self.feed.written.load(Ordering::Acquire) {
            self.stop();
            return out;
        }
        let (a, b, between) = (&self.table[part as usize], &self.table[part as usize + 1], part.fract() as f32);
        let first = whole + 1 - (TAPS / 2) as u64;
        for k in 0..TAPS {
            let (w, place) = (a[k] + (b[k] - a[k]) * between, &self.feed.ring[(first + k as u64) as usize % RING]);
            for (o, p) in out.iter_mut().zip(place) { *o += w * f32::from_bits(p.load(Ordering::Relaxed)); }
        }
        self.pos += self.step;
        out
    }
    /// Takes its place anew at the next follow(), without counting that as a break: the network has another time.
    pub fn begin_again(&mut self) { self.playing = false; }
    /// How often it had to begin anew, because the Mac's sound came too late or stopped. The first time does not count.
    pub fn breaks(&self) -> u64 { self.breaks }
}

#[cfg(test)]
mod tests {
    use super::*;

    const S: f64 = 1e9;
    /// A device of `from` Hz that runs 80 ppm fast gives a sine of 997 Hz in buffers of 512, each up to 1 ms late; the network takes it at `to` Hz, 16 at a time. Seconds 10 to 12.
    fn through(from: u32, to: u32) -> (Vec<f64>, u64) {
        let (feed, mut out) = (Feed::new(from), vec![]);
        let mut r = Reader::new(feed.clone(), to);
        let (fast, mut n, mut seed) = (from as f64 * (1.0 + 80e-6), 0usize, 1u64);
        for k in 0..12 * to as usize / 16 {
            let now = (k * 16) as f64 / to as f64 * S;
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let late = if (seed >> 40) % 3 == 0 { 0.0 } else { 1e6 };
            while (n + 512) as f64 / fast * S + late <= now {
                let v: Vec<f32> = (n..n + 512).flat_map(|i| { let x = (i as f64 * 997.0 / from as f64 * std::f64::consts::TAU).sin() as f32 * 0.5; [x, -x] }).collect();
                n += 512;
                feed.write(&v, 2, (n as f64 / fast * S) as i64);
            }
            r.follow(now as i64);
            for _ in 0..16 {
                let [a, b, ..] = r.next();
                assert!((a + b).abs() < 1e-6);
                if k * 16 >= 10 * to as usize { out.push(a as f64); }
            }
        }
        (out, r.breaks())
    }

    /// What is left beside the best sine of any frequency near the right one, against it, dB.
    fn dirt(v: &[f64], rate: f64) -> f64 {
        let fit = |hz: f64| {
            // Least squares for a sine and a cosine, which are not quite independent in a piece of any length.
            let (mut c, mut s, mut all, mut cc, mut ss, mut cs) = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
            for (i, x) in v.iter().enumerate() {
                let (sin, cos) = (i as f64 * hz / rate * std::f64::consts::TAU).sin_cos();
                (c, s, all) = (c + x * cos, s + x * sin, all + x * x);
                (cc, ss, cs) = (cc + cos * cos, ss + sin * sin, cs + sin * cos);
            }
            1.0 - (c * c * ss + s * s * cc - 2.0 * c * s * cs) / (cc * ss - cs * cs) / all
        };
        let (mut lo, mut hi) = (996.5, 997.7);
        for _ in 0..60 { let (a, b) = (lo + (hi - lo) / 3.0, hi - (hi - lo) / 3.0); if fit(a) < fit(b) { hi = b } else { lo = a } }
        10.0 * fit((lo + hi) / 2.0).max(1e-12).log10()
    }

    #[test]
    fn a_sine_stays_a_sine_at_every_rate() {
        for (from, to) in [(48000, 96000), (96000, 96000), (44100, 96000), (96000, 48000), (48000, 48000)] {
            let (v, breaks) = through(from, to);
            let part = &v[..to as usize / 5];
            let d = dirt(part, to as f64);
            println!("{from} -> {to}: {d:.1} dB");
            assert!(d < -70.0, "{from} -> {to}: {d}");
            assert_eq!(breaks, 0);
            assert!((part.iter().fold(0.0f64, |a, b| a.max(b.abs())) - 0.5).abs() < 0.005);
        }
    }

    #[test]
    fn a_device_that_stops_is_silence_and_comes_back() {
        let feed = Feed::new(48000);
        let mut r = Reader::new(feed.clone(), 48000);
        let run = |r: &mut Reader, from: i64, to: i64, plays: bool| {
            let mut last = 0.0;
            for ms in from..to {
                if plays { feed.write(&[0.25; 48], 1, ms * 1_000_000); }
                r.follow(ms * 1_000_000);
                for _ in 0..48 { last = r.next()[1]; }
            }
            last
        };
        assert!((run(&mut r, 0, 200, true) - 0.25).abs() < 0.001, "one channel goes to all");
        assert_eq!(run(&mut r, 200, 400, false), 0.0);
        assert!((run(&mut r, 400, 600, true) - 0.25).abs() < 0.001);
        assert_eq!(r.breaks(), 1);
    }

    #[test]
    fn odd_buffers_do_no_harm() {
        let feed = Feed::new(48000);
        feed.write(&[], 2, 0);
        feed.write(&[1.0; 7], 0, 0);
        feed.write(&[1.0; 7], 3, 0);
        feed.write(&vec![1.0; 2 * RING * 3], 2, 0);
        let mut r = Reader::new(feed, 48000);
        r.follow(0);
        for _ in 0..100_000 { assert!(r.next()[0].is_finite()); }
    }
}
