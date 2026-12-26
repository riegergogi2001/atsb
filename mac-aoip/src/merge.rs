// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The audio of both networks as one: every sample goes to its date, the first copy counts, and what has come from neither network is silence, counted. No sockets here.
use crate::device::MOST;
use crate::wire::r32;

/// Dates that are kept: 85 ms at 96 kHz.
const RING: i64 = 8192;
const INPUTS: usize = MOST;

/// Counted since the last look.
#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub struct Counts {
    /// Packets from each network.
    pub packets: [u64; 2],
    /// Samples of an input that plays that neither network has brought.
    pub gaps: u64,
    /// Packets whose time was over, or far ahead: a sender with another clock.
    pub late: u64,
    /// What is no audio packet.
    pub damaged: u64,
}

impl Counts {
    /// Both together.
    pub fn with(self, o: &Counts) -> Counts {
        Counts { packets: [self.packets[0] + o.packets[0], self.packets[1] + o.packets[1]], gaps: self.gaps + o.gaps, late: self.late + o.late, damaged: self.damaged + o.damaged }
    }
}

/// The audio of all flows by its date.
pub struct Merge {
    ring: Vec<[f32; INPUTS]>,
    /// The date that each place has been filled for, by input.
    filled: Vec<[i64; INPUTS]>,
    /// The next date to be played.
    played: i64,
    /// Date of the last sample of each input: silence after it is an end, not a gap.
    last: [i64; INPUTS],
    pub counts: Counts,
}

impl Default for Merge {
    fn default() -> Self { Merge { ring: vec![[0.0; INPUTS]; RING as usize], filled: vec![[i64::MIN; INPUTS]; RING as usize], played: 0, last: [i64::MIN; INPUTS], counts: Counts::default() } }
}

impl Merge {
    /// Takes a packet of a flow with `slots` channels that came over network `side`. `inputs`: the slot of each input.
    pub fn take(&mut self, d: &[u8], side: usize, rate: u32, slots: usize, inputs: &[Option<usize>; INPUTS]) {
        let frame = 3 * slots;
        let (Some(2), Some(second), Some(sample)) = (d.first(), r32(d, 1), r32(d, 5)) else { return self.counts.damaged += 1 };
        let audio = &d[9..];
        if frame == 0 || audio.is_empty() || audio.len() % frame != 0 || sample >= rate { return self.counts.damaged += 1; }
        self.counts.packets[side] += 1;
        let (first, length) = (second as i64 * rate as i64 + sample as i64, (audio.len() / frame) as i64);
        // The second copy of what has been played already is no loss.
        if first + length > self.played + RING || (first < self.played && !self.has_come(first, inputs)) { self.counts.late += 1; }
        if first + length > self.played + RING { return; }
        // Only those that are meant: with 16 channels there are flows of four.
        let mut meant = [(0, 0); INPUTS];
        let mut n = 0;
        for (i, slot) in inputs.iter().enumerate() { if let Some(s) = slot.filter(|s| *s < slots) { (meant[n], n) = ((i, 3 * s), n + 1); } }
        for (k, f) in audio.chunks_exact(frame).enumerate() {
            let date = first + k as i64;
            if date < self.played { continue; }
            let place = (date % RING) as usize;
            for &(i, at) in &meant[..n] {
                let v = &f[at..at + 3];
                if self.filled[place][i] == date { continue; }
                self.filled[place][i] = date;
                self.ring[place][i] = (i32::from_be_bytes([v[0], v[1], v[2], 0]) >> 8) as f32 / 8_388_608.0;
                self.last[i] = self.last[i].max(date);
            }
        }
    }

    /// Sample `date` has come before, for every input that is meant.
    fn has_come(&self, date: i64, inputs: &[Option<usize>; INPUTS]) -> bool { (0..INPUTS).filter(|i| inputs[*i].is_some()).all(|i| self.filled[date.rem_euclid(RING) as usize][i] == date) }

    /// Gives everything before `until` to `out`, for the first `n` inputs; the others are silent. After a pause, or with another time, it begins there anew.
    pub fn play(&mut self, until: i64, n: usize, out: &mut Vec<[f32; INPUTS]>) {
        if (until - self.played).abs() > RING / 2 { (self.played, self.last) = (until, [i64::MIN; INPUTS]); }
        for date in self.played..until {
            let place = (date % RING) as usize;
            let (filled, there, mut f) = (&self.filled[place][..n], &self.ring[place][..n], [0.0; INPUTS]);
            for i in 0..n { if filled[i] == date { f[i] = there[i]; } else { self.counts.gaps += (self.last[i] > date) as u64; } }
            out.push(f);
        }
        self.played = self.played.max(until);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::packet;

    const MAP: [Option<usize>; INPUTS] = {
        let mut m = [None; INPUTS];
        (m[0], m[2]) = (Some(1), Some(0));
        m
    };
    /// Sample `date` of slot `s` is a number that only it has.
    fn value(date: i64, s: usize) -> i32 { (date % 100_000 * 2 + s as i64 + 1) as i32 }
    fn packet(date: i64, n: usize) -> Vec<u8> {
        let mut d = vec![];
        packet::write(&mut d, date, 96000, 2, n, |s, k| value(date + k as i64, s));
        d
    }
    fn right(out: &[[f32; INPUTS]], from: i64) -> bool { out.iter().enumerate().all(|(k, f)| f[4..] == [0.0; INPUTS - 4] && f[..4] == [1, 0].map(|s| value(from + k as i64, s) as f32 / 8388608.0).map(|v| [v, 0.0]).concat()[..]) }

    fn begin() -> (Merge, Vec<[f32; INPUTS]>) {
        let (mut m, mut out) = (Merge::default(), vec![]);
        m.play(95_000, INPUTS, &mut out);
        out.clear();
        (m, out)
    }

    #[test]
    fn each_network_alone_and_both_give_every_sample_once() {
        for ways in [[true, false], [false, true], [true, true]] {
            let (mut m, mut out) = begin();
            // Over the end of a second; packets of B come later and in another order.
            for k in 0..200i64 {
                if ways[0] { m.take(&packet(95_000 + 16 * k, 16), 0, 96000, 2, &MAP); }
                if ways[1] { m.take(&packet(95_000 + 16 * (k ^ 1), 16), 1, 96000, 2, &MAP); }
            }
            m.play(95_000 + 3200, INPUTS, &mut out);
            assert!(out.len() == 3200 && right(&out, 95_000), "{ways:?}");
            assert_eq!((m.counts.gaps, m.counts.late, m.counts.packets), (0, 0, ways.map(|w| if w { 200 } else { 0 })));
        }
    }

    #[test]
    fn a_change_from_one_network_to_the_other_is_not_heard() {
        let (mut m, mut out) = begin();
        for k in 0..400i64 {
            if k < 200 { m.take(&packet(95_000 + 16 * k, 16), 0, 96000, 2, &MAP); }
            if k >= 198 { m.take(&packet(95_000 + 16 * k, 16), 1, 96000, 2, &MAP); }
            m.play(95_000 + 16 * k + 8, INPUTS, &mut out);
        }
        assert!(right(&out, 95_000));
        assert_eq!(m.counts.gaps, 0);
    }

    #[test]
    fn what_neither_brings_is_silence_and_counted_once() {
        let (mut m, mut out) = begin();
        for k in [0i64, 1, 3] { m.take(&packet(95_000 + 16 * k, 16), 0, 96000, 2, &MAP); }
        m.play(95_064, INPUTS, &mut out);
        assert!(right(&out[..32], 95_000) && out[32..48].iter().all(|f| *f == [0.0; INPUTS]) && right(&out[48..], 95_048));
        assert_eq!(m.counts.gaps, 32, "16 samples of two inputs");
        m.play(97_000, INPUTS, &mut out);
        assert_eq!(m.counts.gaps, 32, "the end of the audio is no gap");
        m.take(&packet(95_000, 16), 1, 96000, 2, &MAP);
        assert_eq!(m.counts.late, 0, "a second copy is not needed any more");
        m.take(&packet(95_032, 16), 1, 96000, 2, &MAP);
        assert_eq!(m.counts.late, 1);
    }

    #[test]
    fn another_time_begins_anew() {
        let (mut m, mut out) = begin();
        m.take(&packet(95_000, 16), 0, 96000, 2, &MAP);
        m.play(9_000_000, INPUTS, &mut out);
        assert!(out.len() <= RING as usize / 2);
        out.clear();
        m.take(&packet(9_000_000, 16), 0, 96000, 2, &MAP);
        m.play(9_000_016, INPUTS, &mut out);
        assert!(right(&out, 9_000_000));
        m.play(5_000, INPUTS, &mut out);
        m.take(&packet(5_000, 16), 0, 96000, 2, &MAP);
        out.clear();
        m.play(5_016, INPUTS, &mut out);
        assert!(right(&out, 5_000));
    }

    #[test]
    fn what_is_no_audio_does_no_harm() {
        let (mut m, mut out) = begin();
        let p = packet(95_000, 16);
        for n in 0..p.len() { m.take(&p[..n], 0, 96000, 2, &MAP); }
        let mut wrong = p.clone();
        wrong[5..9].copy_from_slice(&96_000u32.to_be_bytes());
        m.take(&wrong, 0, 96000, 2, &MAP);
        wrong[1..5].copy_from_slice(&[255; 4]);
        m.take(&wrong, 0, 96000, 2, &MAP);
        m.take(&p, 0, 96000, 0, &MAP);
        m.take(&p, 0, 96000, 2, &[Some(9); INPUTS]);
        m.play(95_016, INPUTS, &mut out);
        assert!(m.counts.damaged > 0);
    }
}
