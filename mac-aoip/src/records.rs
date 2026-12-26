// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Adapted, by way of the SD16 firmware, from Inferno-FPGA, Copyright 2025-2026 Nick, Apache-2.0: LICENSES/Inferno-FPGA-NOTICE.txt
//! What we say about ourselves again and again, to groups: a controller builds its list from it. The records are those of the SD16 firmware (info.c there); tests/against_firmware.py
//! compares both. What a Mac does not have (lights, a fixed address to set, a restart) is not offered.
use crate::order::Order;
use crate::ptp::STRATUM;
use crate::time::Lead;
use crate::device::{Device, MAKER, MODEL, MOST, RATES};
use crate::inputs::PLACES;
use crate::wire::{r16, r32, Out};

pub const GROUP: [u8; 4] = [224, 0, 0, 231];
pub const PORT: u16 = 8702;
pub const HEARTBEAT_GROUP: [u8; 4] = [224, 0, 0, 233];
pub const HEARTBEAT_PORT: u16 = 8708;
/// The records that are repeated, one after the other.
pub const REPEATED: [u16; 8] = [0x60, 0xc0, 0x11, 0x20, 0x80, 0x82, 0x84, 0x1009];
/// Said when something about our inputs has changed: a controller reads them again.
pub const INPUTS_CHANGED: u16 = 0x0102;
/// Said when a multicast flow has begun or ended.
pub const FLOWS_CHANGED: u16 = 0x0104;
/// Said once when the latency, or the name, has changed.
pub const PROPERTIES_CHANGED: u16 = 0x0106;
pub const NAME_CHANGED: u16 = 0x0120;
/// A peak that is none.
pub const NO_PEAK: u8 = 253;

/// One of our networks. `speed` in Mb/s, 0 without a link: a controller calls such a one unavailable. `traffic`: bytes a second out and in, errors out and in.
#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub struct Interface { pub ip: [u8; 4], pub mask: [u8; 4], pub router: [u8; 4], pub up: bool, /** Its address is a fixed one. */ pub fixed: bool, pub speed: u16, pub traffic: [u32; 4] }

/// What changes while we run.
#[derive(Clone, PartialEq, Debug)]
pub struct State {
    pub networks: [Interface; 2],
    /// Address of the clock that we follow, and whether we know its time well enough to send.
    pub leader: Option<[u8; 6]>,
    pub locked: bool,
    /// That clock is ours; and whether we may lead, and want to before others.
    pub leads: bool,
    pub lead: Lead,
    /// A controller may give our interfaces other addresses.
    pub addresses: bool,
    /// How much faster the leader runs than this Mac, parts in 10^9.
    pub ppb: i32,
    /// Peak of each output, and of each input, in half dB below full scale; 0 is a clip, NO_PEAK nothing.
    pub peaks: [[u8; MOST]; 2],
}

/// Record `kind`, a whole datagram; None: we have no such one. `seq`: counted by the caller for each network.
pub fn record(kind: u16, d: &Device, s: &State, seq: u16) -> Option<Vec<u8>> {
    let mut o = head(0xffff, 0x072a0000 | kind as u32, 0, d, seq);
    match kind {
        0x60 => board(&mut o, s.addresses),
        0xc0 => product(&mut o, d),
        0x11 => interfaces(&mut o, d, s),
        0x20 => clock(&mut o, d, s),
        // The rates: how many, the one in use, the one wanted, and that it can be changed.
        0x80 => {
            o.bytes(&[0, 24, 0, RATES.len() as u8]).u32(d.rate).u32(d.rate).bytes(&[0, 2, 0, 0]);
            for r in RATES { o.u32(r); }
        }
        // One format.
        0x82 => { o.bytes(&[0, 24, 0, 1, 0, 0, 0, 24]).zeros(4).bytes(&[0, 2, 0, 0, 0, 0, 0, 24]); }
        // Pull-ups: the same in every real unit, also in those without any.
        0x84 => { o.bytes(&[0, 48, 0, 5]).zeros(8).bytes(&[0, 2, 0, 0, 0, 0, 0, 1]).zeros(27).bytes(&[1, 0, 0, 0, 2, 0, 0, 0, 3, 0, 0, 0, 4]); }
        // A lock: none.
        0x1009 => { o.zeros(16); }
        // Bytes that follow, and a bit for each input, in words of 16.
        INPUTS_CHANGED => {
            let bytes = 2 * (d.ins() as usize).div_ceil(16).max(1);
            let all = u64::MAX.checked_shr(64 - d.ins() as u32).unwrap_or(0);
            o.bytes(&[0, bytes as u8]).bytes(&all.to_le_bytes()[..bytes]);
        }
        PROPERTIES_CHANGED | NAME_CHANGED | FLOWS_CHANGED => {}
        _ => return None,
    }
    Some(end(o))
}

/// Header of every record. The text stands in the packets of every maker.
fn head(start: u16, kind: u32, more: u32, d: &Device, seq: u16) -> Out {
    let mut o = Out::default();
    o.u16(start).u16(0).u16(seq).u16(0).bytes(&d.id()).bytes(b"Audinate").u32(kind).u32(more);
    o
}

fn end(mut o: Out) -> Vec<u8> {
    o.at16(2, o.d.len() as u16);
    o.d
}

fn padded(o: &mut Out, s: &str, n: usize) { o.bytes(s.as_bytes()).zeros(n - s.len()); }

/// Our version as the four bytes of a record: major, minor, patch in 16 bits.
fn version() -> [u8; 4] {
    let mut n = env!("CARGO_PKG_VERSION").split('.').map(|x| x.parse::<u16>().unwrap_or(0));
    let mut next = || n.next().unwrap_or(0);
    let (a, b, c) = (next(), next(), next());
    [a as u8, b as u8, (c >> 8) as u8, c as u8]
}

/// Versions of the protocols, as real units say them; the model; what we can do: a rate to choose (8), a maker (0x1000), a fixed address (0x4000) if
/// that is allowed.
fn board(o: &mut Out, addresses: bool) {
    o.bytes(&[4, 1, 0, 6, 4, 1, 0, 3, 0, 0, 0, 0]);
    padded(o, MODEL, 8);
    o.bytes(&[0, 0, if addresses { 0x50 } else { 0x10 }, 0x08]).zeros(11).u8(2).zeros(3).bytes(&[1, 1]).zeros(6).u8(1).zeros(8);
    padded(o, MODEL, 8 + 122);
    o.bytes(&[0, 0x1f]).zeros(12);
}

fn product(o: &mut Out, d: &Device) {
    let v = version();
    padded(o, MAKER, 8);
    padded(o, MODEL, 8);
    o.bytes(&d.id()).bytes(&v).bytes(&v).zeros(12);
    padded(o, MAKER, 128);
    padded(o, MODEL, 128);
    o.bytes(&v);
    padded(o, env!("CARGO_PKG_VERSION"), 32);
}

/// Our networks: speed in Mb/s, address found by itself (1) or fixed (3). With two of them: redundant, set (2) and in force (1).
fn interfaces(o: &mut Out, d: &Device, s: &State) {
    let [a, b] = s.networks;
    let one = |o: &mut Out, mac: &[u8; 6], n: &Interface| { o.bytes(&[0, if n.fixed { 3 } else { 1 }]).bytes(mac).bytes(&n.ip).bytes(&n.mask).zeros(4).bytes(&n.router); };
    o.bytes(&[0, 1 + d.two_networks as u8, 0, 0, 0, 0]).u16(a.speed);
    one(o, &d.mac[0], &a);
    if d.two_networks {
        o.zeros(2).u16(b.speed);
        one(o, &d.mac[1], &b);
        o.bytes(&[0, 24, 0, 76, 0, 3]).zeros(50);
    } else {
        o.bytes(&[0, 24, 0, 48]).zeros(28);
    }
}

/// The clock, PTP version 1: is it right, whom we follow, state of our port on each network. 0x20 in the flags: we only follow, so a controller does not offer to prefer us.
fn clock(o: &mut Out, d: &Device, s: &State) {
    const LISTENS: u8 = 4;
    const LEADS: u8 = 6;
    const PASSIVE: u8 = 7;
    const FOLLOWS: u8 = 9;
    const DISABLED: u8 = 3;
    const NO_LINK: u8 = 2;
    let leader = s.leader.unwrap_or_default();
    let id = |m: [u8; 6]| [m[0], m[1], m[2], 0xff, 0xfe, m[3], m[4], m[5]];
    let used = |i: usize| s.networks[i].up;
    let port = |i: usize| match s.leader {
        _ if i == 1 && !used(1) => DISABLED,
        None => LISTENS,
        _ if s.leads => LEADS,
        Some(_) if used(i) && (i == 0 || !used(0)) => FOLLOWS,
        Some(_) => PASSIVE,
    };
    let away = |i: usize| if used(i) { 0 } else { NO_LINK };
    let (state, control) = if s.locked { (3, 3) } else if s.leader.is_none() { (2, 1) } else { (2, 2) };
    o.bytes(&[0, state, 0, control]).zeros(2).u8((s.lead == Lead::Prefer) as u8).u8(if s.leads { STRATUM } else { 0xff }).u32(s.ppb as u32);
    o.bytes(&d.mac[0]).zeros(2).bytes(&leader).zeros(2).bytes(&leader).zeros(2);
    if d.two_networks {
        o.bytes(&[0, 2, 0, 0x38, 0, port(0)]).zeros(3).u8(port(1));
    } else {
        o.bytes(&[0, 1, 0, 0x34, 0, port(0)]);
    }
    o.bytes(&[0, 0, 0x02, if s.lead == Lead::Never { 0x34 } else { 0x14 }]).zeros(9).u8(2).zeros(17).u8(!s.locked as u8);
    if d.two_networks {
        o.bytes(&[0, 0, 0, 0x64, 0x0c, 0, 0, 0, 0, 0x0c, 0, 0x8c, 0, 0x20, 0, 2, 0, 0, 0, 0x6c, 0x10, 0, 0, away(0)]);
        o.bytes(&[0, 1, 1, 2, 1, 0, 0, 0, 0, 4, 0, port(0), 0, 7, 0, away(1), 0, 2, 1, 2, 1, 0, 0, 0, 0, 4, 0, port(1), 0, 7, 0, 2, 0, 7, 0, 0xac, 0, 4]);
    } else {
        o.bytes(&[0, 0, 0, 0x60, 0x0c, 0, 0, 0, 0, 0x0c, 0, 0x78, 0, 0x20, 0, 1, 0, 0, 0, 0x68, 0x10, 0, 0, 0, 0, 1, 1, 2, 1, 0, 0, 0, 0, 4]);
        o.bytes(&[0, FOLLOWS, 0, 7, 0, 1, 0, 7, 0, 0x98, 0, 4]);        // always so in the firmware, whatever the port does
    }
    o.bytes(&d.id()).bytes(&id(leader)).bytes(&id(leader));
    o.bytes(if d.two_networks { &[0, 1, 0, 2, 0, 1, 0, 3] } else { &[0, 1, 0, 0] });
}
/// The heartbeat, once a second.
pub fn heartbeat(d: &Device, s: &State, seq: u16) -> Vec<u8> {
    let mut o = head(0xfffe, 0x00080001, 0x10000000, d, seq);
    // Each part: length, kind, 4, length of the content, number, 0, content. Deviation of the clock; traffic of each network; peaks of outputs and inputs.
    o.bytes(&[0, 16, 0x80, 1, 0, 4, 0, 4]).u16(seq).u16(0).u32(s.ppb as u32);
let used = &s.networks[..1 + d.two_networks as usize];
    o.bytes(&[0, 20 + 16 * used.len() as u8, 0x80, 0, 0, 4, 0, 4]).u16(seq).u16(0).bytes(&[0, 16, 0, 0, 0, used.len() as u8, 0, 16]);
    for v in used.iter().flat_map(|n| n.traffic) { o.u32(v); }
    let (outs, ins) = (d.outs() as usize, d.ins() as usize);
    let n = (outs + ins).next_multiple_of(4);
    o.bytes(&[0, 24 + n as u8, 0x80, 2, 0, 4, 0, 12 + n as u8]).u16(seq).u16(0).bytes(&[0, outs as u8, 0, 0, 0, ins as u8, 0, 0, 0, 24, 0, 0]).bytes(&s.peaks[0][..outs]).bytes(&s.peaks[1][..ins]).align4();
    // Delay and late packets of the flows to us: not told yet, 0.
    let (f, bytes) = (PLACES as u8, 4 * PLACES as u8);
    o.bytes(&[0, 24 + bytes, 0x80, 3, 0, 4, 0, 12 + bytes]).u16(seq).u16(0).bytes(&[0, f, 0, 0, 0, 24, 0, 0]).u32(d.rate).zeros(bytes as usize);
    o.bytes(&[0, 20 + bytes, 0x80, 4, 0, 4, 0, 8 + bytes]).u16(seq).u16(0).bytes(&[0, f, 0, 0, 0, 20, 0, 0]).zeros(bytes as usize);
    end(o)
}
/// The record that a request on our port for records wants.
pub fn asked(req: &[u8]) -> Option<u16> {
    Some(match kind(req)?.0 { 0x61 => 0x60, 0xc1 => 0xc0, 0x13 => 0x11, 0x21 => 0x20, 0x81 => 0x80, 0x83 => 0x82, 0x85 => 0x84, 0x1008 => 0x1009, _ => return None })
}

/// Kind of a request, and all of it.
fn kind(req: &[u8]) -> Option<(u16, &[u8])> {
    let len = r16(req, 2).filter(|n| r16(req, 0) == Some(0xffff) && *n >= 32)?;
    let req = req.get(..len as usize)?;
    Some((r16(req, 26)?, req))
}
/// What such a request orders.
pub fn order(req: &[u8]) -> Option<Order> {
    match kind(req)? {
        (0x81, req) if r32(req, 32)? == 1 => r32(req, 36).filter(|hz| RATES.contains(hz)).map(Order::Rate),
        // Bit 1 of the 16 bits: the byte behind says whether we are preferred.
        (0x21, req) if req.len() >= 40 && r16(req, 32)? & 2 != 0 && req[36] < 2 => Some(Order::Preferred(req[36] == 1)),
        // Whether that is allowed the unit decides.
        (0x13, req) => crate::address::read(req).map(|(side, w)| Order::Address(side, w)),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ask(kind: u16, content: &[u8]) -> Vec<u8> {
        let mut o = Out::default();
        o.u16(0xffff).u16(32 + content.len() as u16).zeros(20).u32(0x072a0000 | kind as u32).zeros(4).bytes(content);
        o.d
    }

    #[test]
    fn a_rate_is_ordered_only_if_we_have_it() {
        let set = |hz: u32| ask(0x81, &[&[0, 0, 0, 1][..], &hz.to_be_bytes()].concat());
        assert_eq!((order(&set(48000)), order(&set(96000))), (Some(Order::Rate(48000)), Some(Order::Rate(96000))));
        for hz in [0, 44100, 88200, 192000] { assert_eq!(order(&set(hz)), None); }
        assert_eq!(order(&ask(0x81, &[0; 8])), None, "a question");
        for n in 0..40 { assert_eq!(order(&set(48000)[..n]), None); }
    }

    #[test]
    fn both_networks_say_speed_and_traffic() {
        let mut d = Device::new("ATSB-MAC", [0; 6], 96000).unwrap();
        let n = |speed, x| Interface { up: true, speed, traffic: [x, x + 1, x + 2, x + 3], ..Interface::default() };
        let s = State { networks: [n(1000, 70_000), n(100, 90_000)], leader: None, locked: false, leads: false, lead: Lead::Auto, addresses: false, ppb: 0, peaks: [[NO_PEAK; MOST]; 2] };
        let numbers = |r: &[u8], at: usize, n: usize| (0..n).map(|i| r32(r, at + 4 * i).unwrap()).collect::<Vec<_>>();
        let one = heartbeat(&d, &s, 1);
        assert_eq!((r16(&one, 48), r16(&one, 64), numbers(&one, 68, 4), r16(&one, 86)), (Some(36), Some(1), vec![70_000, 70_001, 70_002, 70_003], Some(0x8002)));
        d.two_networks = true;
        let two = heartbeat(&d, &s, 1);
        assert_eq!((r16(&two, 48), r16(&two, 64), numbers(&two, 68, 8)), (Some(52), Some(2), vec![70_000, 70_001, 70_002, 70_003, 90_000, 90_001, 90_002, 90_003]));
        assert_eq!((r16(&two, 102), two.len()), (Some(0x8002), one.len() + 16));
        let r = record(0x11, &d, &s, 1).unwrap();
        assert_eq!((r16(&r, 38), r16(&r, 66)), (Some(1000), Some(100)));
    }

    #[test]
    fn a_controller_can_prefer_us() {
        assert_eq!(order(&ask(0x21, &[0, 2, 0, 0, 1, 0, 0, 0])), Some(Order::Preferred(true)));
        assert_eq!(order(&ask(0x21, &[0, 2, 0, 0, 0, 0, 0, 0])), Some(Order::Preferred(false)));
        for c in [&[0u8, 1, 0, 0, 1, 0, 0, 0][..], &[0, 2, 0, 0, 2, 0, 0, 0], &[0, 2, 0, 0], &[]] { assert_eq!(order(&ask(0x21, c)), None); }
    }

    #[test]
    fn a_question_names_its_record() {
        for (q, r) in [(0x61, 0x60), (0xc1, 0xc0), (0x13, 0x11), (0x21, 0x20), (0x81, 0x80), (0x83, 0x82), (0x85, 0x84), (0x1008, 0x1009)] { assert_eq!(asked(&ask(q, &[])), Some(r)); }
        assert_eq!(asked(&ask(0x90, &[0; 4])), None);
        for n in 0..32 { assert_eq!(asked(&ask(0x61, &[])[..n]), None); }
    }

    #[test]
    fn every_input_has_its_bit() {
        let mut d = Device::new("X", [0; 6], 96000).unwrap();
        let s = State { networks: Default::default(), leader: None, locked: false, leads: false, lead: Lead::Auto, addresses: false, ppb: 0, peaks: [[NO_PEAK; MOST]; 2] };
        for (n, bits) in [(4, &[0, 2, 15, 0][..]), (16, &[0, 2, 255, 255]), (17, &[0, 4, 255, 255, 1, 0]), (64, &[0, 8, 255, 255, 255, 255, 255, 255, 255, 255])] {
            d.channels_in = n;
            assert_eq!(&record(INPUTS_CHANGED, &d, &s, 1).unwrap()[32..32 + bits.len()], bits, "{n}");
        }
    }
}
