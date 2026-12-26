// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The thread that receives: takes the packets of all flows from both networks, and gives the merged audio on in its time. Like the sending thread it never waits for the others.
use crate::card::Dates;
use crate::clock::Map;
use crate::device::MOST;
use crate::feed::Feed;
use crate::merge::{Counts, Merge};
use crate::net::{self, now};
use crate::sender::{real_time, until};
use crate::inputs::PLACES;
use std::net::{SocketAddrV4, UdpSocket};
use std::sync::{Arc, Mutex};

const S: i64 = 1_000_000_000;

/// A flow that comes in: its sockets, one that hears both networks, or one for each group.
#[derive(Clone)]
pub struct Incoming { pub sockets: Vec<Arc<UdpSocket>>, pub slots: usize, pub inputs: [Option<usize>; MOST] }

/// All that the thread is told.
#[derive(Clone, Default)]
pub struct Orders {
    pub map: Option<Map>,
    pub rate: u32,
    /// So long after its date a sample is given on, ns: the time that packets have to arrive.
    pub latency: i64,
    pub flows: [Option<Incoming>; PLACES],
    /// How many inputs there are.
    pub inputs: usize,
    /// Number of the interface of each network.
    pub indexes: [Option<u32>; 2],
    /// Where the audio goes, at the rate of the network.
    pub feed: Option<Arc<Feed>>,
    /// Our sound card, once it has the time of the network.
    pub card: Option<Dates>,
}

/// Counted since the last look.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Stats {
    pub counts: Counts,
    /// Packets of each place over each network, and who sent the last one.
    pub arrived: [[(u32, Option<SocketAddrV4>); 2]; PLACES],
    /// Greatest sample of each input, full scale is 1.
    pub peaks: [f32; MOST],
}

impl Default for Stats {
    fn default() -> Self { Stats { counts: Counts::default(), arrived: Default::default(), peaks: [0.0; MOST] } }
}

impl Stats {
    fn add(&mut self, s: &mut Stats) {
        self.counts = self.counts.with(&s.counts);
        for (a, b) in self.arrived.iter_mut().flatten().zip(s.arrived.iter().flatten()) { *a = (a.0 + b.0, b.1.or(a.1)); }
        for (a, b) in self.peaks.iter_mut().zip(s.peaks) { *a = a.max(b); }
        *s = Stats::default();
    }
}

#[derive(Default)]
struct Shared { orders: Mutex<Option<Orders>>, /** Orders that the thread is done with: whoever gives new ones clears them away, since that takes time. */ done: Mutex<Option<Orders>>, stats: Mutex<Stats> }

/// The thread, seen from the others. It ends with the program.
pub struct Receiver { shared: Arc<Shared> }

impl Receiver {
    /// Starts the thread; it does nothing before the first orders.
    pub fn start() -> Receiver {
        let shared = Arc::new(Shared::default());
        let theirs = shared.clone();
        std::thread::spawn(move || run(theirs));
        Receiver { shared }
    }
    /// What it does from now on.
    pub fn order(&self, o: Orders) {
        let old = (self.shared.done.lock().unwrap().take(), self.shared.orders.lock().unwrap().replace(o));
        drop(old);        // here, with no lock held
    }
    /// What it has counted since the last call.
    pub fn take_stats(&self) -> Stats { std::mem::take(&mut *self.shared.stats.lock().unwrap()) }
}

fn run(shared: Arc<Shared>) {
    real_time();
    let (mut o, mut merge, mut st, mut d, mut out) = (Orders::default(), Merge::default(), Stats::default(), [0; 2048], Vec::with_capacity(8192));
    loop {
        if let (Ok(mut n), Ok(mut d)) = (shared.orders.try_lock(), shared.done.try_lock()) { if let (true, Some(n)) = (d.is_none(), n.take()) { *d = Some(std::mem::replace(&mut o, n)); } }
        if let Ok(mut s) = shared.stats.try_lock() { s.add(&mut st); }
        // In steps, and not for every packet: thousands of them a second would wake us as often. A quarter of the time that packets have to arrive does no harm.
        let idle = o.flows.iter().all(Option::is_none) && o.feed.is_none() && !o.card.is_some_and(|c| c.memory.is_running());
        until(now() + if idle { 20_000_000 } else { (o.latency / 4).clamp(250_000, 1_000_000) });
        for (place, f) in o.flows.iter().enumerate() {
            let Some(f) = f else { continue };
            for s in &f.sockets {
                while let Some(g) = net::receive(s, &mut d) {
                    // What comes from this Mac itself comes over loopback: as good as A.
                    let side = (Some(g.index) == o.indexes[1] && o.indexes[0] != o.indexes[1]) as usize;
                    let a = &mut st.arrived[place][side];
                    *a = (a.0 + 1, Some(g.from));
                    merge.take(&d[..g.len], side, o.rate, f.slots, &f.inputs);
                }
            }
        }
        let (Some(map), true) = (o.map, o.rate > 0) else { continue };
        let (t, rate) = (now(), o.rate as i64);
        let there = map.there(t) - o.latency;
        merge.play(there / S * rate + there % S * rate / S, o.inputs, &mut out);
        for (i, p) in st.peaks[..o.inputs].iter_mut().enumerate() { *p = out.iter().fold(*p, |p, f| p.max(f[i].abs())); }
        if let Some(f) = &o.feed { f.write(out.as_flattened(), MOST, t); }
        if let Some(c) = &o.card {
            // The sample of now: its sound left the sender `latency` ago.
            let first = there / S * rate + there % S * rate / S - out.len() as i64 + o.latency * rate / S - c.ahead;
            c.memory.give_in(first, &out, c.ins);
        }
        out.clear();
        st.counts = std::mem::take(&mut merge.counts).with(&st.counts);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::flows::Flow;
    use crate::lines::Line;
    use crate::net::{audio, interface, listener};
    use crate::sender::{self, Sender};
    use std::net::Ipv4Addr;
    use std::time::Duration;

    #[test]
    fn what_our_sender_sends_over_two_networks_is_heard_when_one_goes() {
        let l = interface("lo0").unwrap().index;
        let (s, r, feed) = (Sender::start(), Receiver::start(), Feed::new(96000));
        let map = Some(Map { at: now(), there: 3_000_000_000, speed: 1.0 });
        let sockets = [listener(0).unwrap(), listener(0).unwrap()].map(Arc::new);
        let to = [0, 1].map(|i| Some(std::net::SocketAddrV4::new(Ipv4Addr::LOCALHOST, sockets[i].local_addr().unwrap().port())));
        let mut o = sender::Orders { map, rate: 96000, outputs: 4, ..Default::default() };
        let line = to.map(|t| Some(Arc::new(audio(l, t).unwrap())));
        o.flows = vec![Some(Line { flow: Flow { to, samples: 32, channels: vec![2, 1] }, sockets: line })];
        (o.play[0].on, o.play[0].dbfs) = (true, -20.0);
        s.order(o.clone());
        let mut inputs = [None; MOST];
        (inputs[0], inputs[1]) = (Some(1), Some(0));
        let mut flows = [const { None }; PLACES];
        flows[0] = Some(Incoming { sockets: sockets.to_vec(), slots: 2, inputs });
        r.order(Orders { map, rate: 96000, latency: 5_000_000, flows, indexes: [Some(l), None], feed: Some(feed.clone()), card: None, inputs: 4 });
        std::thread::sleep(Duration::from_millis(300));
        r.take_stats();
        for side in [Some(0), None, Some(1)] {
            let mut p = o.clone();
            if let Some(i) = side { p.flows[0].as_mut().unwrap().sockets[i] = None; }
            s.order(p);
            std::thread::sleep(Duration::from_millis(400));
        }
        let st = r.take_stats();
        println!("{st:?}");
        assert!((st.peaks[0] - 0.1).abs() < 0.001 && st.peaks[1] == 0.0);
        assert!(st.counts.packets[0] > 4000 && st.counts.late == 0 && st.counts.damaged == 0);
        assert_eq!((st.counts.gaps, st.arrived[0][0].1.map(|a| *a.ip())), (0, Some(Ipv4Addr::LOCALHOST)));
        let mut reader = crate::feed::Reader::new(feed, 96000);
        reader.follow(now());
        let peak = (0..960).map(|_| reader.next()[0].abs()).fold(0.0, f32::max);
        assert!((peak - 0.1).abs() < 0.001, "{peak}");
    }

    #[test]
    fn what_a_program_plays_comes_back_bit_for_bit() {
        use crate::card::Card;
        use crate::shared::Shared;
        // This thread stands for that of Core Audio, which does not wait for others either.
        real_time();
        let l = interface("lo0").unwrap().index;
        for (rate, channels, latency) in [(96000, MOST as u16, 5_000_000i64), (48000, 2, 2_000_000)] {
            let (s, r, memory, t0) = (Sender::start(), Receiver::start(), Shared::create().unwrap(), now());
            let map = Map { at: t0, there: 3_000_000_000, speed: 1.0 };
            let mut card = Card::new(memory);
            card.turn(t0, Some(map), (channels, channels), rate);
            memory.set_running(true);
            let (dates, line) = (card.dates(), memory.line());
            let sample = |t: i64| line.sample + ((net::ticks(t) as i64 - line.host as i64) as f64 / line.ticks) as i64;
            // Four channels in a flow, as a receiver asks for them; each comes back on the input of the same number.
            let (mut lines, mut flows) = (vec![], [const { None }; PLACES]);
            for k in 0..(channels as usize).div_ceil(4) {
                let socket = Arc::new(listener(0).unwrap());
                let to = Some(SocketAddrV4::new(Ipv4Addr::LOCALHOST, socket.local_addr().unwrap().port()));
                let own: Vec<u16> = (1..=4).map(|c| c + 4 * k as u16).map(|c| if c > channels { 0 } else { c }).collect();
                let mut inputs = [None; MOST];
                for (slot, c) in own.iter().enumerate().filter(|c| *c.1 > 0) { inputs[*c as usize - 1] = Some(slot); }
                lines.push(Some(Line { flow: Flow { to: [to, None], samples: 32, channels: own }, sockets: [Some(Arc::new(audio(l, to).unwrap())), None] }));
                flows[k] = Some(Incoming { sockets: vec![socket], slots: 4, inputs });
            }
            let mut o = sender::Orders { map: Some(map), rate, flows: lines, card: dates, outputs: channels as usize, ..Default::default() };
            for p in &mut o.play { p.mac = true; }
            s.order(o);
            r.order(Orders { map: Some(map), rate, latency, flows, indexes: [Some(l), None], card: dates, inputs: channels as usize, ..Default::default() });
            // Every sample a number that only it has; written 10 ms before its time, as Core Audio does.
            let value = |t: i64, c: usize| ((t * MOST as i64 + c as i64) % 8_388_000 - 4_194_000) as f32 / 8_388_608.0;
            let frame = |t: i64| (0..channels as usize).map(|c| value(t, c)).collect::<Vec<_>>();
            let (mut written, mut read, late) = (sample(now()), sample(now()) + rate as i64 / 5, latency * rate as i64 / 1_000_000_000);
            let (first, mut right) = (read, 0);
            for k in 0..200 {
                // What comes before the first packets are there is no fault.
                if k == 40 { r.take_stats(); }
                let t = sample(now());
                while written < t + rate as i64 / 100 { memory.play(written, &frame(written)); written += 1; }
                // 3 ms after its time a program may read it.
                while read < t - 3 * rate as i64 / 1000 {
                    let got = memory.record(read, channels as usize);
                    assert_eq!(got, frame(read - late), "sample {read} of {rate} Hz, {} after the first", read - first);
                    (read, right) = (read + 1, right + 1);
                }
                std::thread::sleep(Duration::from_millis(2));
            }
            println!("{rate} Hz, {channels} channels: {right} frames the same, bit for bit");
            assert!(right > rate as i64 / 6);
            assert_eq!(r.take_stats().counts.gaps, 0);
        }
    }

    #[test]
    fn without_a_leader_programs_record_silence_and_no_echo() {
        use crate::shared::{Shared, RING};
        let memory = Shared::create().unwrap();
        memory.give_in(0, &vec![[0.25; MOST]; RING as usize], 4);
        let (r, card) = (Receiver::start(), Dates { memory, ahead: 0, outs: 4, ins: 4 });
        r.order(Orders { rate: 96000, latency: 5_000_000, inputs: 4, card: Some(card), ..Default::default() });
        std::thread::sleep(Duration::from_millis(100));
        assert_eq!((memory.record(5, 4), memory.record(RING + 5, 4)), (vec![0.25; 4], vec![0.0; 4]), "what came before, and then nothing");
        // The leader is there: sample 0 of the card is date 0, so now is sample 50 s.
        r.order(Orders { map: Some(Map { at: now(), there: 50 * S, speed: 1.0 }), rate: 96000, latency: 5_000_000, inputs: 4, card: Some(card), ..Default::default() });
        std::thread::sleep(Duration::from_millis(100));
        let first = 50 * 96000;
        assert!((first - 2000..first + 9000).all(|t| memory.record(t, 4) == [0.0; 4]));
    }
}
