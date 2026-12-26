// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Who gets our audio: the requests of receivers, and the flows that come of them. No sockets here. Layouts: docs/protocol-notes.md and redundancy.md of the SD16 firmware.
use crate::wire::{r16, r32, Out};
use std::net::{Ipv4Addr, SocketAddrV4};

/// Flows at the same time, and those that one receiver may have of them: 64 channels, four to a flow. So nobody alone can take all.
pub const MOST: usize = 32;
const MOST_OF_ONE: usize = 16;

/// Audio for one receiver.
#[derive(Clone, PartialEq, Debug)]
pub struct Flow {
    /// Where it goes on each network; None: not there.
    pub to: [Option<SocketAddrV4>; 2],
    /// Samples a packet.
    pub samples: usize,
    /// Our channel in each slot, from 1; 0: silence.
    pub channels: Vec<u16>,
}

/// All flows, each in its place. Times are ns of any clock that does not jump.
#[derive(Default)]
pub struct Flows {
    pub(crate) places: [Option<Place>; MOST],
    /// Counts the flows that began: part of the handle, so that an old one is not taken for a new one.
    pub(crate) began: u32,
}

/// A flow that is there.
pub(crate) struct Place {
    pub flow: Flow,
    pub cookie: u32,
    pub seen: i64,
    /// The receiver gives signs of life, so it has to go on doing so.
    pub alive: bool,
}

const START: u16 = 0x0100;
const STOP: u16 = 0x0101;
const CHANGE: u16 = 0x0102;

/// Results of a request.
pub const OK: u16 = 1;
const UNKNOWN: u16 = 0x0022;
const NO_FLOW: u16 = 0x0102;
const OLD_HANDLE: u16 = 0x0103;
pub const BAD_FORMAT: u16 = 0x0301;
const OTHER_SLOTS: u16 = 0x0312;
pub const NO_ROOM: u16 = 0x0315;
const BAD_TARGET: u16 = 0x0321;

/// Channels in one flow.
pub const SLOTS_MOST: usize = 8;
const SAMPLES_LEAST: usize = 8;
const SAMPLES_MOST: usize = 64;
/// What fits an Ethernet frame behind the headers of IP and UDP.
const PACKET_MOST: usize = 1472;
/// So long after the last sign of life a flow ends. A receiver whose cable of A is out needs seconds until it speaks over B.
const SILENT: i64 = 10_000_000_000;
/// The same for one that never gave any: it asks again now and then, and three of those may be lost.
const FORGOTTEN: i64 = 120_000_000_000;

/// `n` channels at `at`: ours, and not all of them silence.
fn channels(d: &[u8], at: usize, n: usize, ours: u16) -> Result<Vec<u16>, u16> {
    let c: Vec<u16> = (0..n).map(|i| r16(d, at + 2 * i).ok_or(BAD_FORMAT)).collect::<Result<_, _>>()?;
    if c.iter().any(|c| *c > ours) || c.iter().all(|c| *c == 0) { Err(BAD_FORMAT) } else { Ok(c) }
}

/// Reads a START laid out for `nets` networks, of whose targets the first `count` are taken. The target on the network that asks must be the asker: nobody points our audio at
/// others. Of the other one we cannot know that; it has to be a single unit at least.
fn read_start(d: &[u8], nets: usize, count: usize, side: usize, from: Ipv4Addr, (rate, ours): (u32, u16)) -> Result<Flow, u16> {
    let word = |at| r16(d, at).map(usize::from).ok_or(BAD_FORMAT);
    let (slots, at) = (word(22)?, 24 + 2 * nets);
    if !(1..=SLOTS_MOST).contains(&slots) { return Err(NO_ROOM); }
    let c = channels(d, at, slots, ours)?;
    let samples = word(word(at + 2 * slots)? + 4)?;
    if r32(d, 12) != Some(rate) || r32(d, 16) != Some(24) || samples < SAMPLES_LEAST { return Err(BAD_FORMAT); }
    let mut to = [None; 2];
    for i in 0..count {
        let (t, on) = (word(24 + 2 * i)?, if nets == 1 { side } else { i });
        let (kind, port, ip) = (word(t)?, r16(d, t + 2).ok_or(BAD_FORMAT)?, Ipv4Addr::from(r32(d, t + 4).ok_or(BAD_FORMAT)?));
        if on != side && (port == 0 || ip.is_unspecified()) { continue; }           // it has two networks, and no address there now
        let right = if on == side { ip == from } else { !ip.is_loopback() && !ip.is_multicast() && !ip.is_broadcast() };
        if kind != 0x0802 || port == 0 || !right { return Err(BAD_TARGET); }
        to[on] = Some(SocketAddrV4::new(ip, port));
    }
    // Smaller packets than asked for are right too: the receiver sorts by date.
    Ok(Flow { to, samples: samples.min(SAMPLES_MOST).min((PACKET_MOST - crate::packet::HEAD) / 3 / slots), channels: c })
}

impl Flows {
    /// The answer to a request that came over network `side` from `from`; None: it is none. `rate` and `ours`: our rate and how many channels we have.
    pub fn request(&mut self, d: &[u8], side: usize, from: Ipv4Addr, now: i64, (rate, ours): (u32, u16)) -> Option<Vec<u8>> {
        if r16(d, 8)? != 0 { return None; }
        let d = d.get(..r16(d, 2)? as usize)?;
        let mut o = Out::default();
        o.bytes(d.get(..8)?).u16(0);
        let result = match r16(d, 6)? {
            START => self.start(&mut o, d, side, from, now, (rate, ours)),
            op @ (STOP | CHANGE) => self.change(&mut o, d, side, from, now, op == STOP, ours),
            _ => Err(UNKNOWN),
        };
        o.at16(2, o.d.len() as u16);
        o.at16(8, result.err().unwrap_or(OK));
        Some(o.d)
    }

    /// Everything is checked before a flow is touched.
    fn start(&mut self, o: &mut Out, d: &[u8], side: usize, from: Ipv4Addr, now: i64, have: (u32, u16)) -> Result<(), u16> {
        let mut nets = r16(d, 20).ok_or(BAD_FORMAT)? as usize;
        if !(1..=2).contains(&nets) { return Err(BAD_FORMAT); }
        let mut wish = read_start(d, nets, nets, side, from, have);
        // How a request with two networks looks nobody has seen yet. If it is not as we think, A plays all the same.
        if wish == Err(BAD_FORMAT) && nets == 2 && side == 0 {
            wish = read_start(d, 2, 1, side, from, have).or_else(|_| read_start(d, 1, 1, side, from, have));
            nets = 1;
        }
        let mut wish = wish?;
        // The same receiver: the same target on the network that asks; or, if it names both, on the other one, and it has got another address here.
        let by = |on: usize| self.places.iter().position(|p| wish.to[on].is_some() && p.as_ref().is_some_and(|p| p.flow.to[on] == wish.to[on]));
        let there = by(side).or_else(|| by(1 - side));
        let its = self.places.iter().flatten().filter(|p| p.flow.to[side].is_some_and(|t| *t.ip() == from)).count();
        let k = there.or_else(|| self.places.iter().position(Option::is_none).filter(|_| its < MOST_OF_ONE)).ok_or(NO_ROOM)?;
        match &mut self.places[k] {
            Some(p) if p.flow.samples == wish.samples && p.flow.channels == wish.channels => {
                if nets == 1 { wish.to[1 - side] = p.flow.to[1 - side]; }          // nothing is said about the other network
                p.flow = wish;
                p.seen = now;
            }
            p => {
                self.began += 1;
                *p = Some(Place { flow: wish, cookie: self.began << 8 | (now as u32 & 0xff), seen: now, alive: false });
            }
        }
        o.u16(k as u16 + 1).u32(self.places[k].as_ref().map_or(0, |p| p.cookie)).u16(nets as u16);
        for _ in 0..nets { o.u16(OK); }
        o.zeros(4);
        Ok(())
    }

    /// STOP and CHANGE, for the flow with the handle that START gave.
    fn change(&mut self, o: &mut Out, d: &[u8], side: usize, from: Ipv4Addr, now: i64, stop: bool, ours: u16) -> Result<(), u16> {
        let place = self.places.get_mut((r16(d, 10).ok_or(NO_FLOW)? as usize).wrapping_sub(1)).ok_or(NO_FLOW)?;
        let p = place.as_mut().filter(|p| p.flow.to[side].is_some_and(|t| *t.ip() == from)).ok_or(NO_FLOW)?;
        if r32(d, 12) != Some(p.cookie) { return Err(OLD_HANDLE); }
        if stop {
            *place = None;
            return Ok(());
        }
        let slots = p.flow.channels.len();
        if r16(d, 16) != Some(slots as u16) { return Err(OTHER_SLOTS); }
        p.flow.channels = channels(d, 18, slots, ours)?;
        p.seen = now;
        o.bytes(&d[10..16]).zeros(6);
        Ok(())
    }
    /// A receiver has shown over network `side` that it still listens.
    pub fn alive(&mut self, side: usize, from: SocketAddrV4, now: i64) {
        for p in self.places.iter_mut().flatten().filter(|p| p.flow.to[side] == Some(from)) { (p.seen, p.alive) = (now, true); }
    }
    /// Ends the flows that nobody listens to any more.
    pub fn tick(&mut self, now: i64) {
        for p in &mut self.places { if p.as_ref().is_some_and(|p| !p.flow.is_group() && now - p.seen > if p.alive { SILENT } else { FORGOTTEN }) { *p = None; } }
    }
    /// Ends all that go to one receiver, as when the rate changes: receivers ask again.
    pub fn clear(&mut self) { for p in &mut self.places { if p.as_ref().is_some_and(|p| !p.flow.is_group()) { *p = None; } } }
    /// The flows by their places.
    pub fn places(&self) -> Vec<Option<Flow>> { self.places.iter().map(|p| p.as_ref().map(|p| p.flow.clone())).collect() }
}

#[cfg(test)]
mod tests {
    use super::*;

    const S: i64 = 1_000_000_000;
    const A: Ipv4Addr = Ipv4Addr::new(10, 0, 0, 9);
    const B: Ipv4Addr = Ipv4Addr::new(10, 1, 0, 9);
    fn message(op: u16, content: &[u8]) -> Vec<u8> {
        let mut o = Out::default();
        o.u16(0x1102).u16(10 + content.len() as u16).u16(9).u16(op).u16(0).bytes(content);
        o.d
    }
    fn start(rate: u32, samples: u16, channels: &[u16], to: &[(Ipv4Addr, u16)]) -> Vec<u8> {
        let (n, t) = (channels.len(), to.len());
        let block = 24 + 2 * t + 2 * n + 2;
        let mut o = Out::default();
        o.u16(0).u32(rate).u32(24).u16(t as u16).u16(n as u16);
        for i in 0..t { o.u16((block + 6 + 8 * i) as u16); }
        for c in channels { o.u16(*c); }
        o.u16(block as u16).u32(0).u16(samples);
        for (ip, port) in to { o.u16(0x0802).u16(*port).bytes(&ip.octets()); }
        message(0x0100, &o.d)
    }
    fn result(a: &Option<Vec<u8>>) -> u16 { r16(a.as_ref().unwrap(), 8).unwrap() }
    fn all(f: &Flows) -> Vec<Flow> { f.places().into_iter().flatten().collect() }
    fn at(ip: Ipv4Addr, port: u16) -> Option<SocketAddrV4> { Some(SocketAddrV4::new(ip, port)) }

    #[test]
    fn one_network_gets_one_copy() {
        let mut f = Flows::default();
        let a = f.request(&start(96000, 16, &[1, 0, 4], &[(A, 14336)]), 0, A, 0, (96000, 4)).unwrap();
        assert_eq!((r16(&a, 8), r16(&a, 10), r16(&a, 16), r16(&a, 18), a.len()), (Some(1), Some(1), Some(1), Some(1), 24));
        assert_eq!(all(&f), [Flow { to: [at(A, 14336), None], samples: 16, channels: vec![1, 0, 4] }]);
        f.request(&start(96000, 16, &[2], &[(B, 14336)]), 1, B, 0, (96000, 4)).unwrap();
        assert_eq!(all(&f)[1].to, [None, at(B, 14336)]);
    }

    #[test]
    fn two_networks_get_a_copy_each_and_asking_again_changes_nothing() {
        let mut f = Flows::default();
        let q = start(96000, 16, &[1, 2], &[(A, 14336), (B, 14336)]);
        let a = f.request(&q, 0, A, 0, (96000, 4)).unwrap();
        assert_eq!((r16(&a, 16), r16(&a, 18), r16(&a, 20), a.len()), (Some(2), Some(1), Some(1), 26));
        let before = f.places();
        assert_eq!(before[0].as_ref().unwrap().to, [at(A, 14336), at(B, 14336)]);
        assert_eq!(f.request(&q, 0, A, S, (96000, 4)).unwrap()[10..16], a[10..16], "the same handle");
        f.request(&q, 1, B, S, (96000, 4)).unwrap();
        f.request(&start(96000, 16, &[1, 2], &[(B, 14336)]), 1, B, S, (96000, 4)).unwrap();
        assert_eq!(f.places(), before);
    }

    #[test]
    fn a_new_address_on_b_moves_only_that() {
        let mut f = Flows::default();
        f.request(&start(96000, 16, &[1], &[(A, 14336), (B, 14336)]), 0, A, 0, (96000, 4));
        let new = Ipv4Addr::new(10, 1, 0, 10);
        f.request(&start(96000, 16, &[1], &[(A, 14336), (new, 14336)]), 0, A, 0, (96000, 4));
        f.request(&start(96000, 16, &[1], &[(A, 14336), (Ipv4Addr::UNSPECIFIED, 0)]), 0, A, 0, (96000, 4));
        assert_eq!(all(&f).len(), 1);
        assert_eq!(all(&f)[0].to, [at(A, 14336), None], "no address on B now: A alone");
    }

    #[test]
    fn a_receiver_with_a_new_address_where_it_asks_keeps_its_flow() {
        let mut f = Flows::default();
        f.request(&start(96000, 16, &[1], &[(A, 14336), (B, 14336)]), 0, A, 0, (96000, 4));
        let (a, b) = (Ipv4Addr::new(10, 0, 0, 77), Ipv4Addr::new(10, 1, 0, 77));
        f.request(&start(96000, 16, &[1], &[(a, 14336), (B, 14336)]), 0, a, 0, (96000, 4));
        assert_eq!(all(&f).iter().map(|x| x.to).collect::<Vec<_>>(), [[at(a, 14336), at(B, 14336)]]);
        f.request(&start(96000, 16, &[2], &[(a, 14336), (b, 14336)]), 1, b, 0, (96000, 4));
        assert_eq!(all(&f).iter().map(|x| x.to).collect::<Vec<_>>(), [[at(a, 14336), at(b, 14336)]]);
        assert_eq!(all(&f)[0].channels, [2]);
    }

    #[test]
    fn a_receiver_that_begins_anew_gets_a_new_handle() {
        let mut f = Flows::default();
        let a = f.request(&start(96000, 16, &[1], &[(A, 14336)]), 0, A, 0, (96000, 4)).unwrap();
        let b = f.request(&start(96000, 16, &[2], &[(A, 14336)]), 0, A, 0, (96000, 4)).unwrap();
        assert_ne!(a[10..16], b[10..16]);
        assert_eq!(all(&f).len(), 1);
        assert_eq!(all(&f)[0].channels, [2]);
    }

    #[test]
    fn what_cannot_be_is_refused() {
        let mut f = Flows::default();
        for (why, q, r) in [
            ("rate", start(48000, 16, &[1], &[(A, 1)]), 0x0301),
            ("samples", start(96000, 4, &[1], &[(A, 1)]), 0x0301),
            ("channel", start(96000, 16, &[5], &[(A, 1)]), 0x0301),
            ("no channel", start(96000, 16, &[0, 0], &[(A, 1)]), 0x0301),
            ("slots", start(96000, 16, &[1; 9], &[(A, 1)]), 0x0315),
            ("somebody else", start(96000, 16, &[1], &[(Ipv4Addr::new(10, 0, 0, 1), 1)]), 0x0321),
            ("a group on B", start(96000, 16, &[1], &[(A, 1), (Ipv4Addr::new(224, 0, 0, 1), 1)]), 0x0321),
            ("this Mac on B", start(96000, 16, &[1], &[(A, 1), (Ipv4Addr::LOCALHOST, 1)]), 0x0321),
            ("port", start(96000, 16, &[1], &[(A, 0)]), 0x0321),
            ("code", message(0x0199, &[0; 20]), 0x0022),
        ] {
            assert_eq!(result(&f.request(&q, 0, A, 0, (96000, 4))), r, "{why}");
        }
        assert!(all(&f).is_empty());
    }

    #[test]
    fn sixteen_flows_and_no_more() {
        let mut f = Flows::default();
        for k in 0..17 { assert_eq!(result(&f.request(&start(96000, 16, &[1], &[(A, 14336 + k)]), 0, A, 0, (96000, 4))), if k < 16 { 1 } else { 0x0315 }); }
        assert_eq!(all(&f).len(), 16);
    }

    #[test]
    fn a_packet_fits_the_line() {
        let mut f = Flows::default();
        f.request(&start(96000, 200, &[1; 8], &[(A, 1)]), 0, A, 0, (96000, 4));
        assert!(crate::packet::HEAD + 3 * 8 * all(&f)[0].samples <= 1472);
    }

    #[test]
    fn stop_and_change_need_the_handle_and_the_receiver() {
        let mut f = Flows::default();
        let a = f.request(&start(96000, 16, &[1, 2], &[(A, 14336), (B, 14336)]), 0, A, 0, (96000, 4)).unwrap();
        let handle = &a[10..16];
        let change = |c: [u16; 3]| message(0x0102, &[handle, &c.map(u16::to_be_bytes).concat()].concat());
        assert_eq!(result(&f.request(&change([2, 3, 0]), 1, B, 0, (96000, 4))), 1);
        assert_eq!(all(&f)[0].channels, [3, 0]);
        assert_eq!(result(&f.request(&change([3, 3, 0]), 0, A, 0, (96000, 4))), 0x0312);
        assert_eq!(result(&f.request(&change([2, 9, 0]), 0, A, 0, (96000, 4))), 0x0301);
        let mut old = handle.to_vec();
        old[5] ^= 1;
        assert_eq!(result(&f.request(&message(0x0101, &old), 0, A, 0, (96000, 4))), 0x0103);
        assert_eq!(result(&f.request(&message(0x0101, handle), 0, Ipv4Addr::new(10, 0, 0, 66), 0, (96000, 4))), 0x0102, "somebody else");
        assert_eq!(result(&f.request(&message(0x0101, handle), 1, B, 0, (96000, 4))), 1);
        assert!(all(&f).is_empty());
        assert_eq!(result(&f.request(&message(0x0101, handle), 1, B, 0, (96000, 4))), 0x0102);
    }

    #[test]
    fn a_flow_ends_when_nobody_listens() {
        let mut f = Flows::default();
        let q = start(96000, 16, &[1], &[(A, 14336), (B, 14336)]);
        f.request(&q, 0, A, 0, (96000, 4));
        f.tick(119 * S);
        assert_eq!(all(&f).len(), 1, "it may never give a sign of life");
        f.alive(0, SocketAddrV4::new(A, 14336), 119 * S);
        f.alive(1, SocketAddrV4::new(B, 14336), 127 * S);
        f.alive(0, SocketAddrV4::new(A, 5), 130 * S);
        f.tick(136 * S);
        assert_eq!(all(&f).len(), 1, "a sign over B counts");
        f.tick(138 * S);
        assert!(all(&f).is_empty());
        f.request(&q, 0, A, 0, (96000, 4));
        f.tick(121 * S);
        assert!(all(&f).is_empty());
        f.request(&q, 0, A, 0, (96000, 4));
        f.clear();
        assert!(all(&f).is_empty());
    }

    #[test]
    fn two_networks_that_cannot_be_read_are_served_as_one() {
        let mut q = start(96000, 16, &[1], &[(A, 14336), (B, 14336)]);
        q[27] = 0xff;                            // the offset of the second target points outside
        let mut f = Flows::default();
        assert_eq!(result(&f.request(&q, 0, A, 0, (96000, 4))), 1);
        assert_eq!(all(&f)[0].to, [at(A, 14336), None]);
    }

    #[test]
    fn damaged_requests_do_no_harm() {
        let (mut f, mut seed) = (Flows::default(), 9u64);
        let q = start(96000, 16, &[1, 2, 3, 4], &[(A, 14336), (B, 14336)]);
        for n in 0..q.len() { assert!(f.request(&q[..n], 0, A, 0, (96000, 4)).is_none()); }
        for _ in 0..100_000 {
            let mut d = q.clone();
            for _ in 0..3 {
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                let at = (seed >> 33) as usize % d.len();
                d[at] = (seed >> 50) as u8;
            }
            f.request(&d, (seed >> 60) as usize & 1, A, 0, (96000, 4));
            assert!(all(&f).iter().all(|x| x.to[0].or(x.to[1]).is_some() && (8..=64).contains(&x.samples)));
        }
    }

    #[test]
    fn one_receiver_does_not_take_all_places() {
        let mut f = Flows::default();
        for k in 0..MOST as u16 { assert_eq!(result(&f.request(&start(96000, 16, &[1], &[(A, 2000 + k)]), 0, A, 0, (96000, 4))), if (k as usize) < MOST_OF_ONE { OK } else { NO_ROOM }, "{k}"); }
        assert_eq!(result(&f.request(&start(96000, 16, &[1], &[(A, 2000)]), 0, A, 0, (96000, 4))), OK, "one that it has");
        assert_eq!(result(&f.request(&start(96000, 16, &[1], &[(B, 2000)]), 0, B, 0, (96000, 4))), OK, "and there is room for others");
    }
}
