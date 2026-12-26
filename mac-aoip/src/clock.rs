// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The time of the leader, worked out from the arrival of its Syncs on both networks. No I/O.
//!
//! A Sync comes later than it left, never earlier, and most of the delay is that of switches and of this Mac. So the earliest arrivals tell the time, and a line below all of
//! them tells how the two crystals drift apart. What remains is the shortest way through the network, some 0.1 ms: our idea of the time is late by that much, never early.
//! Which network a Sync came over does not matter: with one of them away the other one's go on.

const S: i64 = 1_000_000_000;
/// Syncs older than this are forgotten.
const WINDOW: i64 = 40 * S;
/// The earliest of so many ns decides on the time of now.
const RECENT: i64 = 8 * S;
/// So long we listen before we say what time it is, and so many Syncs it takes.
const FIRST_AFTER: i64 = 5 * S;
const FIRST_COUNT: usize = 12;
/// So far off is not a delay any more.
const TOO_FAR: i64 = 3_000_000;
/// So many of those in a row are another time, fewer a hiccup of the Mac.
const STRANGE: u32 = 4;
/// So far off no pause of this Mac explains: the second one decides, or packets would go on for a second with dates that nobody can use.
const IMPOSSIBLE: i64 = 100_000_000;
/// Two crystals of 100 ppm each.
const MOST_DRIFT: f64 = 200e-6;
/// More than WINDOW brings: a flood of messages does not fill the memory.
const MOST_SEEN: usize = 1024;

/// The leader's time as a line: `there` ns at `at` of this Mac, `speed` ns of the leader for each of ours.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Map { pub at: i64, pub there: i64, pub speed: f64 }

impl Map {
    /// The leader's time at `at` of this Mac.
    pub fn there(&self, at: i64) -> i64 { self.there + ((at - self.at) as f64 * self.speed) as i64 }
    /// When the leader's time is `there`, in that of this Mac.
    pub fn here(&self, there: i64) -> i64 { self.at + ((there - self.there) as f64 / self.speed) as i64 }
}

/// What the Syncs have shown.
#[derive(Default)]
pub struct Clock {
    /// (arrival, arrival less departure), in order of the arrival.
    seen: Vec<(i64, i64)>,
    strange: u32,
    map: Option<Map>,
}

impl Clock {
    /// A Sync that left at `left` of the leader has arrived at `at` of this Mac, both ns. True: the leader's time has turned out to be another one, all begins again.
    pub fn see(&mut self, at: i64, left: i64) -> bool {
        let behind = at - left;
        let usual = match self.map {
            Some(m) => Some(at - m.there(at)),
            None => self.seen.iter().map(|s| s.1).min(),
        };
        let mut again = false;
        if let Some(usual) = usual {
            let off = behind - usual;
            if off < -TOO_FAR && self.map.is_none() {
                self.seen.clear();       // what came until now was late
            } else if off.abs() > TOO_FAR {
                self.strange += 1;
                if self.strange < if off.abs() > IMPOSSIBLE { 2 } else { STRANGE } { return false; }
                *self = Clock::default();
                again = true;
            }
        }
        self.strange = 0;
        // The two networks may bring theirs the other way round.
        let place = self.seen.partition_point(|s| s.0 <= at);
        self.seen.insert(place, (at, behind));
        let now = self.seen[self.seen.len() - 1].0;
        let old = self.seen.iter().take_while(|s| now - s.0 > WINDOW).count().max(self.seen.len().saturating_sub(MOST_SEEN));
        self.seen.drain(..old);
        if now - self.seen[0].0 < FIRST_AFTER || self.seen.len() < FIRST_COUNT { return again; }
        let d = self.drift();
        let least = self.seen.iter().rev().take_while(|s| now - s.0 <= RECENT).map(|s| s.1 + (d * (now - s.0) as f64) as i64).min().unwrap_or(0);
        self.map = Some(Map { at: now, there: now - least, speed: 1.0 - d });
        again
    }

    /// The slope of the line below all points: the edge of their lower hull that spans the middle of the time.
    fn drift(&self) -> f64 {
        let first = self.seen[0];
        let mut hull: Vec<(f64, f64)> = Vec::new();
        for s in &self.seen {
            let p = ((s.0 - first.0) as f64, (s.1 - first.1) as f64);
            while let [.., a, b] = hull[..] {
                if (b.1 - a.1) * (p.0 - a.0) < (p.1 - a.1) * (b.0 - a.0) { break; }
                hull.pop();
            }
            // Two at the same moment: the lower one counts.
            match hull.last_mut() {
                Some(l) if l.0 == p.0 => l.1 = l.1.min(p.1),
                _ => hull.push(p),
            }
        }
        let middle = hull[hull.len() - 1].0 / 2.0;
        let edge = hull.windows(2).find(|w| w[1].0 >= middle).map_or(0.0, |w| (w[1].1 - w[0].1) / (w[1].0 - w[0].0));
        edge.clamp(-MOST_DRIFT, MOST_DRIFT)
    }
    /// Whether the last Sync was one that we believe: a leader with another time has to say it several times.
    pub fn believes(&self) -> bool { self.strange == 0 }
    /// The leader's time, once enough has been heard.
    pub fn map(&self) -> Option<Map> { self.map }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Syncs four times a second on each network named, each 0 to 0.5 ms late, by a leader that runs 100 ppm fast.
    struct World { seed: u64, base: i64 }
    impl World {
        fn delay(&mut self) -> i64 {
            self.seed = self.seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.seed >> 40) as i64 % 500_000
        }
        fn truth(&self, at: i64) -> i64 { self.base + at + at / 10_000 }
        fn run(&mut self, c: &mut Clock, from: i64, to: i64, networks: &[i64]) -> bool {
            let (mut t, mut again) = (from * S, false);
            while t < to * S {
                for n in networks {
                    let sent = t + n * 40_000_000;
                    again |= c.see(sent + self.delay(), self.truth(sent));
                }
                t += S / 4;
            }
            again
        }
    }

    #[test]
    fn finds_the_time_and_keeps_it_when_a_network_goes() {
        let (mut w, mut c) = (World { seed: 1, base: 7 * S }, Clock::default());
        assert!(c.map().is_none());
        w.run(&mut c, 0, 3, &[0, 1]);
        assert!(c.map().is_none(), "too early to say");
        for (from, to, networks) in [(3, 60, &[0i64, 1][..]), (60, 120, &[1]), (120, 180, &[0]), (180, 240, &[0, 1])] {
            for s in from..to {
                assert!(!w.run(&mut c, s, s + 1, networks));
                if s < 30 { continue; }
                let (at, m) = ((s + 1) * S, c.map().unwrap());
                let off = m.there(at) - w.truth(at);
                // Late by the luckiest delay of the last seconds; a packet has 1.3 ms to leave in, so this does no harm.
                assert!((-120_000..=20_000).contains(&off), "{s} s: {off} ns");
                assert!((m.here(m.there(at + S)) - at - S).abs() < 10);
            }
        }
    }

    #[test]
    fn three_late_syncs_are_a_hiccup_and_four_another_time() {
        let (mut w, mut c) = (World { seed: 2, base: 0 }, Clock::default());
        w.run(&mut c, 0, 20, &[0]);
        let (before, late) = (c.map().unwrap(), 10_000_000);
        for k in 0..3 { assert!(!c.see(20 * S + k, w.truth(20 * S) - late)); }
        assert_eq!(c.map().unwrap(), before);
        assert!(!w.run(&mut c, 21, 22, &[0]));
        for k in 0..3 { assert!(!c.see(22 * S + k, w.truth(22 * S) - late)); }
        assert!(c.see(22 * S + 3, w.truth(22 * S) - late));
        assert!(c.map().is_none(), "the old time is gone at once");
    }

    #[test]
    fn what_no_hiccup_explains_is_another_time_at_the_second_sync() {
        for left in [500 * S, -500 * S, 20 * S + 200_000_000] {
            let (mut w, mut c) = (World { seed: 2, base: 0 }, Clock::default());
            w.run(&mut c, 0, 20, &[0]);
            assert!(!c.see(20 * S, left), "one alone may be anything");
            assert!(c.see(20 * S + S / 4, left + S / 4));
            assert!(c.map().is_none());
        }
    }

    #[test]
    fn a_first_sync_that_was_very_late_does_no_harm() {
        let (mut w, mut c) = (World { seed: 3, base: 0 }, Clock::default());
        c.see(900_000_000, 0);
        w.run(&mut c, 1, 30, &[0, 1]);
        let off = c.map().unwrap().there(30 * S) - w.truth(30 * S);
        assert!(off.abs() < 50_000, "{off}");
    }
}
