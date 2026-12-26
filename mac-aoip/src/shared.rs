// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The memory that the driver and the service share, as driver/shared.h lays it out; a test compares every place with that file. What it means: interfaces.md, section 1.
use crate::device::MOST;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering::*};

/// Frames in each ring.
pub const RING: i64 = 16384;
/// Bytes of all of it.
const SIZE: usize = 8_404_992;

#[repr(C)]
struct Memory {
    magic: AtomicU32,
    version: AtomicU32,
    size: AtomicU32,
    generation: AtomicU32,
    channels_out: AtomicU32,
    rate: AtomicU32,
    clock_seq: AtomicU32,
    channels_in: AtomicU32,
    anchor_host: AtomicU64,
    anchor_sample: AtomicU64,
    ticks_per_frame: AtomicU64,
    service_beat: AtomicU64,
    in_until: AtomicU64,
    reserved1: [u8; 56],
    wanted_rate: AtomicU32,
    running: AtomicU32,
    driver_beat: AtomicU64,
    reserved2: [u8; 16384 - 144],
    /// Samples as bits: the other side writes them while we read, and only an atomic may do that.
    /// Frames lie close together: with `n` channels frame `t` begins at `t % RING * n`.
    out: [AtomicU32; MOST * RING as usize],
    input: [AtomicU32; MOST * RING as usize],
}
const _: () = assert!(size_of::<Memory>() == SIZE);

/// A place in time for the device: its sample `sample` begins at `host` (ticks of the Mac's clock), and a frame lasts `ticks`.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Line { pub host: u64, pub sample: i64, pub ticks: f64 }

/// The memory. It lives as long as the program, so it can be given to every thread.
#[derive(Clone, Copy)]
pub struct Shared(&'static Memory);

extern "C" {
    fn atsb_share_create() -> *const Memory;
    fn atsb_share_serve(s: *const Memory) -> i32;
}

impl Shared {
    /// New memory, which nobody else has yet.
    pub fn create() -> Option<Shared> {
        // SAFETY: made by service_side.c with the size and layout of Memory, never given back.
        unsafe { atsb_share_create().as_ref() }.map(Shared)
    }

    /// Gives it to the driver whenever that asks. Only for a process that launchd has started with the name of the service: any other is ended by XPC.
    pub fn serve(self) -> std::io::Result<()> {
        // SAFETY: the memory lives as long as the program.
        match unsafe { atsb_share_serve(self.0) } { 0 => Ok(()), e => Err(std::io::Error::from_raw_os_error(e)) }
    }

    /// Other channels or another rate, with the line that holds from now on: the driver begins anew.
    pub fn begin(self, (outs, ins): (u16, u16), rate: u32, l: Line) {
        let g = self.0.generation.load(Relaxed) | 1;
        self.0.generation.store(g, Release);
        self.0.channels_out.store(outs as u32, Relaxed);
        self.0.channels_in.store(ins as u32, Relaxed);
        self.0.in_until.store(0, Relaxed);
        self.0.rate.store(rate, Relaxed);
        self.clock(l);
        self.0.generation.store(g.wrapping_add(1), Release);
    }

    /// The time from now on, and that we are there.
    pub fn clock(self, l: Line) {
        let m = self.0;
        let q = m.clock_seq.load(Relaxed);
        m.clock_seq.store(q.wrapping_add(1), SeqCst);
        m.anchor_host.store(l.host, Relaxed);
        m.anchor_sample.store(l.sample as u64, Relaxed);
        m.ticks_per_frame.store(l.ticks.to_bits(), Relaxed);
        m.clock_seq.store(q.wrapping_add(2), SeqCst);
        m.service_beat.store(crate::net::ticks(crate::net::now()), Release);
    }

    /// A program uses the device.
    pub fn is_running(self) -> bool { self.0.running.load(Relaxed) != 0 }

    /// The rate that somebody has chosen in Audio MIDI Setup, once.
    pub fn take_wanted_rate(self) -> Option<u32> { Some(self.0.wanted_rate.swap(0, AcqRel)).filter(|r| *r != 0) }

    /// Core Audio has loaded the driver, and it uses this memory.
    pub fn has_driver(self) -> bool {
        const AWAY: i64 = 3_000_000_000;
        let beat = self.0.driver_beat.load(Relaxed);
        beat != 0 && crate::net::now() - crate::net::ns(beat) < AWAY
    }

    /// What programs play at sample `t`, a value for each channel of `v`, and silence in its place: what nobody writes again is not to be heard again.
    pub fn take_out(self, t: i64, v: &mut [f32]) {
        // A plain load and store and no swap, which costs ten times as much: only the driver writes here too, and never the sample of now.
        let from = &self.0.out[frame(t, v.len())..];
        for (v, p) in v.iter_mut().zip(from) {
            *v = f32::from_bits(p.load(Relaxed));
            p.store(0, Relaxed);
        }
    }

    /// Throws away all that programs have played on `n` channels and nobody has taken: after a pause it would be heard as if it were new.
    pub fn forget_out(self, n: usize) { for p in &self.0.out[..n * RING as usize] { p.store(0, Relaxed); } }

    /// What programs record from sample `first` on, on `n` channels. What was not given before that is silence.
    pub fn give_in(self, first: i64, frames: &[[f32; MOST]], n: usize) {
        let m = self.0;
        let until = m.in_until.load(Relaxed) as i64;
        for t in until.max(first - RING)..first { for p in &m.input[frame(t, n)..][..n] { p.store(0, Relaxed); } }
        for (t, f) in (first..).zip(frames) { for (p, v) in m.input[frame(t, n)..].iter().zip(&f[..n]) { p.store(v.to_bits(), Relaxed); } }
        m.in_until.store((first + frames.len() as i64) as u64, Release);
    }
}

/// Where the frame of sample `t` begins, with `n` channels.
fn frame(t: i64, n: usize) -> usize { t.rem_euclid(RING) as usize * n }

#[cfg(test)]
pub mod tests {
    use super::*;
    use std::mem::offset_of;

    impl Shared {
        /// The driver's side, for tests: plays `v` at sample `t`, and what is recorded there.
        pub fn play(self, t: i64, v: &[f32]) { for (p, v) in self.0.out[frame(t, v.len())..].iter().zip(v) { p.store(v.to_bits(), Relaxed); } }
        pub fn record(self, t: i64, n: usize) -> Vec<f32> {
            if t >= self.0.in_until.load(Relaxed) as i64 { return vec![0.0; n]; }
            self.0.input[frame(t, n)..][..n].iter().map(|p| f32::from_bits(p.load(Relaxed))).collect()
        }
        pub fn driver_beats(self) { self.0.driver_beat.store(crate::net::ticks(crate::net::now()), Relaxed); }
        pub fn set_running(self, on: bool) { self.0.running.store(on as u32, Relaxed); }
        pub fn want_rate(self, r: u32) { self.0.wanted_rate.store(r, Relaxed); }
        pub fn format(self) -> (u32, (u32, u32), u32) { (self.0.generation.load(Relaxed), (self.0.channels_out.load(Relaxed), self.0.channels_in.load(Relaxed)), self.0.rate.load(Relaxed)) }
        pub fn line(self) -> Line { Line { host: self.0.anchor_host.load(Relaxed), sample: self.0.anchor_sample.load(Relaxed) as i64, ticks: f64::from_bits(self.0.ticks_per_frame.load(Relaxed)) } }
    }

    #[test]
    fn every_place_is_that_of_the_driver() {
        let header = include_str!("../driver/shared.h");
        let ours = [
            ("magic", offset_of!(Memory, magic)), ("version", offset_of!(Memory, version)), ("size", offset_of!(Memory, size)), ("generation", offset_of!(Memory, generation)),
            ("channels_out", offset_of!(Memory, channels_out)), ("channels_in", offset_of!(Memory, channels_in)), ("in_until", offset_of!(Memory, in_until)), ("driver_beat", offset_of!(Memory, driver_beat)), ("rate", offset_of!(Memory, rate)), ("clock_seq", offset_of!(Memory, clock_seq)), ("anchor_host", offset_of!(Memory, anchor_host)),
            ("anchor_sample", offset_of!(Memory, anchor_sample)), ("ticks_per_frame", offset_of!(Memory, ticks_per_frame)), ("service_beat", offset_of!(Memory, service_beat)),
            ("wanted_rate", offset_of!(Memory, wanted_rate)), ("running", offset_of!(Memory, running)), ("out", offset_of!(Memory, out)), ("in", offset_of!(Memory, input)),
        ];
        for (name, at) in ours { assert!(header.contains(&format!("offsetof(atsb_shared, {name}) == {at}, ")), "{name} {at}"); }
        assert_eq!(header.matches("_Static_assert(offsetof(").count(), ours.len(), "the header has a field that is not here");
        assert!(header.contains(&format!("#define ATSB_SHARED_BYTES {SIZE}u")));
    }

    #[test]
    fn a_sample_is_heard_once_and_generations_are_even() {
        let s = Shared::create().unwrap();
        assert_eq!(s.format().0 % 2, 1, "the driver waits");
        let l = Line { host: 5, sample: 7, ticks: 250.0 };
        s.begin((4, 3), 96000, l);
        assert_eq!((s.format().0 % 2, s.format().1, s.format().2, s.line()), (0, (4, 3), 96000, l));
        s.play(RING + 3, &[1.0, 2.0, 3.0, 4.0]);
        let take = |t| { let mut v = [9.0; 4]; s.take_out(t, &mut v); v };
        assert_eq!((take(2), take(3), take(3), take(4)), ([0.0; 4], [1.0, 2.0, 3.0, 4.0], [0.0; 4], [0.0; 4]));
        s.want_rate(48000);
        assert_eq!((s.take_wanted_rate(), s.take_wanted_rate()), (Some(48000), None));
        assert!(!s.has_driver());
        s.driver_beats();
        assert!(s.has_driver());
    }

    #[test]
    fn after_a_pause_nothing_old_is_there() {
        let s = Shared::create().unwrap();
        for t in 0..RING { s.play(t, &[0.5; 3]); }
        s.forget_out(3);
        let mut v = [9.0; 3];
        assert!((0..RING).all(|t| { s.take_out(t, &mut v); v == [0.0; 3] }));
        let full = vec![[0.25; MOST]; RING as usize];
        s.give_in(1000, &full, 2);
        assert_eq!((s.record(1000, 2), s.record(1000 + RING, 2)), (vec![0.25; 2], vec![0.0; 2]), "and nothing that is not there yet");
        // 300 samples were never given.
        let first = 1000 + RING + 300;
        s.give_in(first, &full[..10], 2);
        for (t, v) in [(first - 301, 0.25), (first - 300, 0.0), (first - 1, 0.0), (first, 0.25), (first + 9, 0.25), (first + 10, 0.0)] { assert_eq!(s.record(t, 2), [v; 2], "{t}"); }
    }
}
