// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The thread that sends: every packet of every flow in its time, once over each network. It never waits for anybody: new orders are taken when their lock is free, else at the next
//! packet.
use crate::card::Dates;
use crate::clock::Map;
use crate::feed::{Reader, CHANNELS};
use crate::device::MOST;
use crate::lines::Line;
use crate::net::{now, ticks};
use crate::order::Source;
use crate::packet;
use crate::tone::{Kind, Tone, FULL, START_DBFS};
use std::sync::{Arc, Mutex};

extern "C" {
    fn mach_wait_until(deadline: u64) -> libc::c_int;
    fn mach_thread_self() -> u32;
    fn thread_policy_set(thread: u32, flavor: u32, info: *const u32, count: u32) -> libc::c_int;
}

/// What one output plays: the tone while `on`, and the sound of the Mac while `mac`.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Play { pub on: bool, pub hz: f64, pub dbfs: f64, pub kind: Kind, pub mac: bool }

impl Default for Play {
    fn default() -> Self { Play { on: false, hz: 1000.0, dbfs: START_DBFS, kind: Kind::Sine, mac: false } }
}

impl Play {
    /// Where its sound comes from.
    pub fn source(&self) -> Source { if self.on { Source::Tone } else if self.mac { Source::Mac } else { Source::Off } }
}

/// All that the thread is told.
#[derive(Clone)]
pub struct Orders {
    /// The leader's time; None: nothing is sent.
    pub map: Option<Map>,
    pub rate: u32,
    pub flows: Vec<Option<Line>>,
    pub play: [Play; MOST],
    /// Our sound card, once it has the time of the network.
    pub card: Option<Dates>,
    /// How many outputs there are.
    pub outputs: usize,
}

impl Default for Orders {
    fn default() -> Self { Orders { map: None, rate: 0, flows: vec![], play: [Play::default(); MOST], card: None, outputs: 0 } }
}

/// Counted since the last look.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Stats {
    pub sent: [u64; 2],
    /// The system did not take them.
    pub failed: [u64; 2],
    /// Packets that left sooner than EARLIEST or later than LATEST after the date of their first sample.
    pub early: u64,
    pub late: u64,
    /// Never sent, because this Mac was away for longer than a packet is good for.
    pub skipped: u64,
    /// The least and the greatest of those times, ns.
    pub least: i64,
    pub worst: i64,
    /// Greatest sample of each output.
    pub peaks: [i32; MOST],
    /// How often the sound of the Mac had to begin anew.
    pub breaks: u64,
}

pub const EARLIEST: i64 = 200_000;
pub const LATEST: i64 = 1_500_000;

/// The thread, seen from the others. It ends with the program.
pub struct Sender { shared: Arc<Shared> }

#[derive(Default)]
struct Shared {
    /// New orders, until the thread has taken them.
    orders: Mutex<Option<Orders>>,
    /// Orders that the thread is done with: whoever gives new ones clears them away, since that takes time.
    done: Mutex<Option<Orders>>,
    /// The same for the sound of the Mac.
    reader: Mutex<Option<Option<Reader>>>,
    stats: Mutex<Stats>,
}

impl Default for Stats {
    fn default() -> Self { Stats { sent: [0; 2], failed: [0; 2], early: 0, late: 0, skipped: 0, least: i64::MAX, worst: 0, peaks: [0; MOST], breaks: 0 } }
}

impl Stats {
    /// Adds `st`, which begins again.
    pub fn add(&mut self, st: &mut Stats) {
        for i in 0..2 { self.sent[i] += st.sent[i]; self.failed[i] += st.failed[i]; }
        for (a, b) in self.peaks.iter_mut().zip(st.peaks) { *a = (*a).max(b); }
        self.breaks += st.breaks;
        (self.early, self.late, self.skipped) = (self.early + st.early, self.late + st.late, self.skipped + st.skipped);
        (self.least, self.worst) = (self.least.min(st.least), self.worst.max(st.worst));
        *st = Stats::default();
    }
}

const S: i64 = 1_000_000_000;
/// So long after its last sample a packet leaves: the clock may be 0.12 ms late, and a packet that comes too early is as bad as one too late.
const AFTER: i64 = 150_000;
/// A packet that is later than this is of no use to anybody: the next one that is.
const TOO_OLD: i64 = 10_000_000;
/// Longest sleep: new orders may come.
const NAP: i64 = 2_000_000;

/// When sample `date` begins, ns of the leader's time.
fn begins(date: i64, rate: i64) -> i64 { date / rate * S + date % rate * S / rate }

/// The samples of all outputs by their date, made once: every flow and both networks carry the same.
struct Samples {
    tones: [Tone; MOST],
    reader: Option<Reader>,
    card: Option<Dates>,
    /// Which outputs carry the sound of the Mac, and how far each has faded in, 0 to 1.
    mac: [bool; MOST],
    faded: [f32; MOST],
    ring: Vec<[i32; MOST]>,
    /// The first date that is not made yet.
    made: i64,
    outputs: usize,
    /// Where the sound of the card was taken last: elsewhere all begins anew.
    taken: Option<(i64, usize)>,
}
const RING: i64 = 4096;
/// Made at the start and with another time: enough for the longest packets of all flows, whose dates differ.
const FIRST: i64 = 256;

impl Samples {
    fn at(&self, date: i64) -> &[i32; MOST] { &self.ring[(date % RING) as usize] }
    /// Makes everything before `end`. After a pause or with another time nobody needs what lies between.
    fn make(&mut self, end: i64, rate: u32, st: &mut Stats) {
        let anew = (end - self.made).abs() > RING / 2;
        if anew { self.made = end - FIRST; }
        // What was played while nobody took it, before a leader was there or for other dates, must not be heard later.
        let at = self.card.map(|c| (c.ahead, c.outs));
        if let Some(c) = self.card.filter(|_| anew || at != self.taken) { c.memory.forget_out(c.outs); }
        self.taken = at;
        let before = self.reader.as_ref().map_or(0, Reader::breaks);
        if let Some(r) = self.reader.as_mut().filter(|_| self.made < end) { r.follow(now()); }
        let step = 1.0 / (rate as f32 * 0.01);
        while self.made < end {
            let mac = self.reader.as_mut().map_or([0.0; CHANNELS], Reader::next);
            let mut card = [0.0; MOST];
            if let Some(c) = &self.card { c.memory.take_out(self.made - c.ahead, &mut card[..c.outs]); }
            let mut s = [0; MOST];
            for (c, s) in s[..self.outputs].iter_mut().enumerate() {
                self.faded[c] = (self.faded[c] + if self.mac[c] { step } else { -step }).clamp(0.0, 1.0);
                // More than full scale is cut, as every converter does.
                // By 2^23 and not by the greatest number: then 24 bits come out as they went in.
                let mac = ((mac[c % CHANNELS] + card[c]) * self.faded[c]) as f64 * 8_388_608.0;
                *s = (self.tones[c].next(rate) as f64 + mac).round().clamp(-FULL, FULL) as i32;
            }
            for (p, v) in st.peaks[..self.outputs].iter_mut().zip(s) { *p = (*p).max(i32::abs(v)); }
            self.ring[(self.made % RING) as usize] = s;
            self.made += 1;
        }
        if let Some(r) = &mut self.reader {
            st.breaks += r.breaks() - before;
            // What was made at once has run ahead of the Mac.
            if anew { r.begin_again(); }
        }
    }
}

impl Samples {
    /// While nobody listens to us: what programs play is taken all the same, for the meters, and so that it is not heard later. Without such a program and without a tone there is
    /// nothing to do.
    fn idle(&mut self, o: &Orders, t: i64, st: &mut Stats) {
        let Some(m) = o.map.filter(|_| o.rate > 0 && (o.play.iter().any(|p| p.on) || self.card.is_some_and(|c| c.memory.is_running()))) else { return };
        let (rate, there) = (o.rate as i64, m.there(t) - AFTER);
        self.make((there / S * rate + there % S * rate / S).max(0), o.rate, st);
    }
}

/// As the audio threads of the system: a little work in every third of a millisecond, and that on time.
pub fn real_time() {
    const TIME_CONSTRAINT: u32 = 2;
    let p = [ticks(333_000) as u32, ticks(60_000) as u32, ticks(200_000) as u32, 1];
    // SAFETY: four numbers, as this policy has them. If it is refused the thread is an ordinary one, and `late` counts.
    unsafe { thread_policy_set(mach_thread_self(), TIME_CONSTRAINT, p.as_ptr(), p.len() as u32) };
}

fn run(shared: Arc<Shared>) {
    real_time();
    let mut o = Orders::default();
    let mut source = Samples { tones: std::array::from_fn(|_| Tone::default()), reader: None, card: None, mac: [false; MOST], faded: [0.0; MOST], ring: vec![[0; MOST]; RING as usize], made: 0, outputs: 0, taken: None };
    // Date of the next packet of each flow, in its number of samples.
    let mut next = [None::<i64>; crate::flows::MOST];
    let (mut st, mut d) = (Stats::default(), Vec::with_capacity(1500));
    loop {
        if let (Ok(mut n), Ok(mut d)) = (shared.orders.try_lock(), shared.done.try_lock()) {
            if let (true, Some(n)) = (d.is_none(), n.take()) { *d = Some(take(&mut o, n, &mut next, &mut source)); }
        }
        if let Ok(mut r) = shared.reader.try_lock() { if let Some(r) = r.take() { source.reader = r; } }
        if let Ok(mut s) = shared.stats.try_lock() { s.add(&mut st); }
        let t = now();
        let Some((k, date, due, map)) = o.map.filter(|_| o.rate > 0).and_then(|m| first(&o, &m, t, &mut next, &mut st).map(|(k, date, due)| (k, date, due, m))) else {
            source.idle(&o, t, &mut st);
            until(t + NAP);
            continue;
        };
        if due > t {
            until(due.min(t + NAP));
            if now() < due { continue; }
        }
        let Some(Line { flow: f, sockets }) = &o.flows[k] else { continue };
        source.make(date + f.samples as i64, o.rate, &mut st);
        packet::write(&mut d, date, o.rate, f.channels.len(), f.samples, |s, i| match f.channels[s] { 0 => 0, c => source.at(date + i as i64)[c as usize - 1] });
        for (side, s) in sockets.iter().enumerate() {
            let Some(s) = s else { continue };
            if s.send(&d).is_ok_and(|n| n == d.len()) { st.sent[side] += 1; } else { st.failed[side] += 1; }
        }
        next[k] = Some(date / f.samples as i64 + 1);
        let age = map.there(now()) - begins(date, o.rate as i64);
        st.early += (age < EARLIEST) as u64;
        st.late += (age > LATEST) as u64;
        (st.least, st.worst) = (st.least.min(age), st.worst.max(age));
    }
}

/// Sleeps until `t` of now().
pub fn until(t: i64) {
    // SAFETY: sleeps.
    unsafe { mach_wait_until(ticks(t)) };
}

/// New orders, for the old ones. A flow that only got another target or channel goes on with its dates.
fn take(o: &mut Orders, new: Orders, next: &mut [Option<i64>; crate::flows::MOST], source: &mut Samples) -> Orders {
    for (k, n) in next.iter_mut().enumerate() {
        let samples = |o: &Orders| o.flows.get(k).and_then(|f| f.as_ref()).map(|l| l.flow.samples);
        if samples(o) != samples(&new) || o.rate != new.rate { *n = None; }
    }
    // With another time the dates begin anew, and nothing was missed.
    if let (Some(a), Some(b)) = (&o.map, &new.map) { if (a.there(b.at) - b.there).abs() > TOO_OLD { *next = Default::default(); } }
    (source.mac, source.card, source.outputs) = (new.play.map(|p| p.mac), new.card, new.outputs);
    for (c, p) in new.play.iter().enumerate() { if o.play[c] != *p { source.tones[c].set(p.on, p.hz, p.dbfs, p.kind); } }
    std::mem::replace(o, new)
}

/// The packet that is due first: place of its flow, date, time of this Mac. At the start, after a pause of the Mac and with another time a flow goes on with the next one that is of use.
fn first(o: &Orders, m: &Map, t: i64, next: &mut [Option<i64>; crate::flows::MOST], st: &mut Stats) -> Option<(usize, i64, i64)> {
    let rate = o.rate as i64;
    o.flows.iter().enumerate().take(next.len()).filter_map(|(k, f)| {
        let f = &f.as_ref()?.flow;
        let samples = f.samples as i64;
        let wait = samples * S / rate + AFTER;
        let due = |n: i64| m.here(begins(n * samples, rate) + wait);
        if let Some(n) = next[k].filter(|n| (-S..=TOO_OLD).contains(&(t - due(*n)))) { return Some((k, n * samples, due(n))); }
        let there = (m.there(t) - wait).max(0);
        let n = (there / S * rate + there % S * rate / S) / samples + 1;
        if let Some(old) = next[k] { st.skipped += (n - old).max(0) as u64; }
        next[k] = Some(n);
        Some((k, n * samples, due(n)))
    }).min_by_key(|x| x.2)
}

impl Sender {
    pub fn start() -> Sender {
        let shared = Arc::new(Shared::default());
        let theirs = shared.clone();
        std::thread::spawn(move || run(theirs));
        Sender { shared }
    }
    /// The sound of the Mac from now on, None: there is none. Made by the caller, since that takes longer than the thread has.
    pub fn listen(&self, r: Option<Reader>) { *self.shared.reader.lock().unwrap() = Some(r); }
    pub fn order(&self, o: Orders) {
        let old = (self.shared.done.lock().unwrap().take(), self.shared.orders.lock().unwrap().replace(o));
        drop(old);        // here, with no lock held
    }
    pub fn take_stats(&self) -> Stats { std::mem::take(&mut *self.shared.stats.lock().unwrap()) }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::flows::Flow;
    use crate::net::{audio, interface, receive};
    use crate::wire::r32;
    use std::net::UdpSocket;
    use std::time::Duration;

    /// Every packet that waits.
    fn packets(s: &UdpSocket, all: &mut Vec<Vec<u8>>) {
        let mut d = [0; 2000];
        while let Some(g) = receive(s, &mut d) { all.push(d[..g.len].to_vec()); }
    }
    fn date(d: &[u8], rate: i64) -> i64 { r32(d, 1).unwrap() as i64 * rate + r32(d, 5).unwrap() as i64 }
    fn there(s: &UdpSocket) -> Option<std::net::SocketAddrV4> { Some(format!("127.0.0.1:{}", s.local_addr().unwrap().port()).parse().unwrap()) }

    fn line(l: u32, to: [Option<std::net::SocketAddrV4>; 2], samples: usize, channels: Vec<u16>) -> Option<Line> {
        Some(Line { sockets: to.map(|t| t.map(|_| Arc::new(audio(l, t).unwrap()))), flow: Flow { to, samples, channels } })
    }

    #[test]
    fn both_networks_get_the_same_without_a_hole() {
        let l = interface("lo0").unwrap().index;
        let (a, b, one) = (audio(l, None).unwrap(), audio(l, None).unwrap(), audio(l, None).unwrap());
        let mut o = Orders { map: Some(Map { at: now(), there: 5_000_000_000, speed: 1.0001 }), rate: 96000, outputs: 4, ..Orders::default() };
        o.flows = vec![
            line(l, [there(&a), there(&b)], 16, vec![1, 0, 2, 1]),
            None,
            line(l, [None, there(&one)], 60, vec![1]),
        ];
        o.play[0].on = true;
        let s = Sender::start();
        s.order(o.clone());
        let (mut got_a, mut got_b, mut got_one) = (vec![], vec![], vec![]);
        let steps = if std::env::var("LONG").is_ok() { 6000 } else { 600 };
        for step in 0..steps {
            if step == steps / 3 { o.flows[0].as_mut().unwrap().sockets[0] = None; s.order(o.clone()); }
            if step == steps / 2 { o.flows[0].as_mut().unwrap().sockets[0] = Some(Arc::new(audio(l, there(&a)).unwrap())); s.order(o.clone()); }
            std::thread::sleep(Duration::from_millis(10));
            packets(&a, &mut got_a);
            packets(&b, &mut got_b);
            packets(&one, &mut got_one);
        }
        let st = s.take_stats();
        println!("{st:?}");
        // Without a hole on B, whatever happened to A; a pause of the Mac shows as skipped, never as a wrong date.
        for (got, n) in [(&got_b, 16), (&got_one, 60)] {
            let holes: i64 = got.windows(2).map(|w| (date(&w[1], 96000) - date(&w[0], 96000)) / n - 1).inspect(|h| assert!(*h >= 0)).sum();
            assert!(holes as u64 <= st.skipped, "{holes}");
        }
        assert!(got_b.len() > steps * 55, "{}", got_b.len());
        // Every packet on A is one of B, byte for byte, and A missed the time that it was away.
        let by_date: std::collections::HashMap<i64, &Vec<u8>> = got_b.iter().map(|d| (date(d, 96000), d)).collect();
        let same = got_a.iter().filter(|d| by_date.get(&date(d, 96000)).is_some_and(|x| x == d)).count();
        assert!(same > got_a.len() * 9 / 10 && got_a.iter().all(|d| by_date.get(&date(d, 96000)).is_none_or(|x| *x == d)), "{same} of {}", got_a.len());
        let share = got_a.len() as f64 / got_b.len() as f64;
        assert!((0.75..0.9).contains(&share), "{share}");
        assert!(got_b.last().unwrap()[9..].iter().any(|x| *x != 0), "the tone is there");
        // Different packet sizes carry the same tone.
        let sample = |d: &[u8], slots: usize, k: usize| d[9 + 3 * slots * k..][..3].to_vec();
        let mid = &got_one[got_one.len() / 2];
        for k in 0..60 {
            let at = date(mid, 96000) + k as i64;
            let Some(p) = by_date.get(&(at / 16 * 16)) else { continue };
            assert_eq!(sample(mid, 1, k), sample(p, 4, (at % 16) as usize));
        }
        assert_eq!(st.early, 0);
        assert_eq!(st.failed, [0, 0]);
    }

    #[test]
    fn another_time_gives_no_packet_with_an_old_date() {
        let l = interface("lo0").unwrap().index;
        let a = audio(l, None).unwrap();
        let (s, start) = (Sender::start(), now());
        let mut o = Orders { map: Some(Map { at: start, there: 900_000_000_000, speed: 1.0 }), rate: 48000, outputs: 4, ..Orders::default() };
        o.flows = vec![line(l, [there(&a), None], 16, vec![1])];
        let mut got = vec![];
        for to in [900i64, 50, 400] {
            o.map = Some(Map { at: now(), there: to * 1_000_000_000 + 500_000_000, speed: 1.0 });
            s.order(o.clone());
            std::thread::sleep(Duration::from_millis(100));
            packets(&a, &mut got);
        }
        o.map = None;
        s.order(o);
        std::thread::sleep(Duration::from_millis(50));
        packets(&a, &mut got);
        let mut seconds: Vec<u32> = got.iter().map(|d| r32(d, 1).unwrap()).collect();
        seconds.dedup();
        assert_eq!(seconds, [900, 50, 400]);
        assert_eq!(s.take_stats().skipped, 0, "another time is no pause");
        std::thread::sleep(Duration::from_millis(50));
        let n = got.len();
        packets(&a, &mut got);
        assert_eq!(got.len(), n, "without a time nothing is sent");
    }

    #[test]
    fn the_sound_of_the_mac_is_on_the_outputs_that_want_it() {
        let l = interface("lo0").unwrap().index;
        let (a, feed, s) = (audio(l, None).unwrap(), crate::feed::Feed::new(96000), Sender::start());
        let mut o = Orders { map: Some(Map { at: now(), there: 7_000_000_000, speed: 1.0 }), rate: 96000, outputs: 4, ..Orders::default() };
        o.flows = vec![line(l, [there(&a), None], 16, vec![1, 2, 3])];
        (o.play[0].mac, o.play[1].mac) = (true, true);
        s.listen(Some(Reader::new(feed.clone(), 96000)));
        s.order(o);
        let mut got = vec![];
        for _ in 0..60 {
            feed.write(&[0.25, -0.5].repeat(480), 2, now());
            std::thread::sleep(Duration::from_millis(5));
            packets(&a, &mut got);
        }
        let d = got.last().unwrap();
        let value = |slot: usize| (r32(d, 9 + 3 * slot).unwrap() as i32) >> 8;
        assert!((value(0) - 2097151).abs() < 3000 && (value(1) + 4194303).abs() < 6000 && value(2) == 0, "{} {} {}", value(0), value(1), value(2));
    }

    #[test]
    fn what_was_played_without_a_leader_is_never_heard() {
        let l = interface("lo0").unwrap().index;
        let memory = crate::shared::Shared::create().unwrap();
        for t in 0..crate::shared::RING { memory.play(t, &[0.5; 4]); }
        let (a, s) = (audio(l, None).unwrap(), Sender::start());
        let mut o = Orders { rate: 96000, card: Some(Dates { memory, ahead: 777, outs: 4, ins: 4 }), outputs: 4, ..Orders::default() };
        for p in &mut o.play { p.mac = true; }
        o.flows = vec![line(l, [there(&a), None], 16, vec![1])];
        s.order(o.clone());
        std::thread::sleep(Duration::from_millis(100));
        let mut got = vec![];
        for (k, ahead) in [777, 5000].into_iter().enumerate() {
            // Then a leader is there; and later the dates lie elsewhere on the samples, with old sound again.
            (o.map, o.card) = (Some(Map { at: now(), there: (k as i64 + 1) * 50_000_000_000, speed: 1.0 }), Some(Dates { memory, ahead, outs: 4, ins: 4 }));
            s.order(o.clone());
            std::thread::sleep(Duration::from_millis(250));
            o.map = None;
            s.order(o.clone());
            std::thread::sleep(Duration::from_millis(50));
            packets(&a, &mut got);
            assert!(got.len() > 1000 && got.iter().all(|d| d[9..].iter().all(|b| *b == 0)), "{} packets", got.len());
            got.clear();
            for t in 0..crate::shared::RING { memory.play(t, &[0.5; 4]); }
        }
    }
}
