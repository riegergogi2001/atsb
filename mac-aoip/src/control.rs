// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Adapted, by way of the SD16 firmware, from Inferno-FPGA, Copyright 2025-2026 Nick, Apache-2.0: LICENSES/Inferno-FPGA-NOTICE.txt
//! Answers to the requests of a controller about names, channels, flows and properties, and who we are. They are those of the SD16 firmware (arc.c there), which a controller has
//! accepted; tests/against_firmware.py compares both.
use crate::control_inputs;
use crate::device::{good_name, ports, Device, LATENCY_NS, MODEL, MOST, NAME_MOST};
use crate::flows::{self, Flow};
use crate::inputs::{View, PLACES};
use crate::multicast;
use crate::order::Order;
use crate::wire::{r16, r32, Out};
use std::net::SocketAddrV4;

/// The answer to a request, and what it orders. `cmc`: it came to the port that says who we are. `flows`: the places, None: free. `inputs`: what each is subscribed to. No answer to what is no request.
pub fn request(d: &[u8], cmc: bool, dev: &Device, ip: [u8; 4], flows: &[Option<Flow>], inputs: &[Option<View>; MOST]) -> (Option<Vec<u8>>, Option<Order>) {
    let none = (None, None);
    let (Some(len), Some(op), Some(0)) = (r16(d, 2), r16(d, 6), r16(d, 8)) else { return none };
    let Some(d) = d.get(..len as usize).filter(|d| d.len() >= HEAD) else { return none };
    if cmc && op != 0x1001 { return none; }
    let mut o = Out::default();
    o.bytes(&d[..8]).u16(0);
    let (result, order) = if cmc { (identity(&mut o, dev, ip), None) } else { answer(&mut o, op, d, dev, flows, inputs) };
    // Lists of flows come as version 0x2801, as from genuine units.
    if (op == 0x2200 || op == 0x3200) && r16(&o.d, 0) == Some(0x2809) { o.d[1] = 1; }
    o.at16(2, o.d.len() as u16);
    o.at16(8, result);
    (Some(o.d), order)
}

const HEAD: usize = 10;
/// Results of a request: done, and not understood.
pub const OK: u16 = 1;
pub const UNKNOWN: u16 = 0x0022;
/// What real units answer when a service is not there.
const NO_SERVICE: u16 = 0x0030;
/// Properties, each with a value of 16 bits, or with bit 15 of its number set the offset of a longer one behind the list. The third: 3 if it can be set.
const PROPERTIES: [(u16, u16, u16); 27] = [
    (0x8020, VALUES, 1), (0x8021, VALUES + 4, 3), (0x0022, 1, 3), (0x0023, 24, 3), (0x0024, 1, 1), (0x0201, 1, 3), (0x8204, VALUES + 20, 3), (0x8205, VALUES + 24, 3), (0x020a, 0, 1),
    (0x020b, 0, 1), (0x0210, 16, 3), (0x0211, 16, 3), (0x0212, 48, 3), (0x0213, 8, 1), (0x0214, 16, 1), (0x8301, VALUES + 24, 3), (0x8306, VALUES + 20, 1), (0x8302, VALUES + 28, 1),
    (0x8321, VALUES + 32, 1), (0x0310, 16, 1), (0x0311, 8, 1), (0x0312, 48, 1), (0x0303, 4, 3), (0x83f0, VALUES + 36, 1), (0x0601, 0, 1), (0x0309, 3, 1), (0x0209, 1, 1),
];
/// Where the longer values begin: rate, clock domain (16 bytes, the default one), least latency, latency, most, 2 ms, 5.
const VALUES: u16 = 12 + 4 * 27;
/// Latencies that can be chosen, ns.
pub const LATENCIES: [u32; 4] = [1_000_000, 2_000_000, 5_000_000, 10_000_000];

/// Who we are, one address, and where we take requests for records.
fn identity(o: &mut Out, dev: &Device, ip: [u8; 4]) -> u16 {
    o.zeros(2).bytes(&dev.id()).bytes(&[0, 1, 0, 0]).bytes(&ip).u16(ports::INFO + dev.ports_moved).zeros(2);
    OK
}

/// Appends the content of the answer to code `op`.
fn answer(o: &mut Out, op: u16, d: &[u8], dev: &Device, flows: &[Option<Flow>], inputs: &[Option<View>; MOST]) -> (u16, Option<Order>) {
    let count = |o: &mut Out| { o.u8(PROPERTIES.len() as u8); };
    match op {
        // How much of everything there is. The first word: a controller can make multicast flows (0x0020); names for channels it cannot give.
        0x1000 => {
            for v in [0x20, dev.outs(), dev.ins(), 4, 8, 8, flows::MOST as u16, PLACES as u16, dev.outs() + dev.ins(), 1, 1] { o.u16(v); }
            o.zeros(24);
        }
        0x1001 => return rename(d),
        0x1002 => { o.text(&dev.name); }
        0x1003 => {
            for v in [0x1c, 0x1c, 0x28, 124, 125 + MODEL.len() as u16] { o.u16(v); }
            o.zeros(8).bytes(&[5, 0, 0, 60, 0, 92, 0, 60]).zeros(4).bytes(&[0x0a, 0x0a, 0, 0, 0x04, 0x04, 0, 0, 0x28, 0x09, 0x02, 0x04, 0x12, 0, 0x10, 0x04]).zeros(4);
            for _ in 0..2 { o.bytes(dev.name.as_bytes()).zeros(NAME_MOST + 1 - dev.name.len()); }
            o.text(MODEL);
            o.text(":1");
        }
        0x1100 => {
            count(o);
            count(o);
            for (number, value, _) in PROPERTIES { o.u16(number).u16(value); }
            o.u32(dev.rate).zeros(16).u32(LATENCIES[0]).u32(dev.latency_ns).u32(LATENCIES[3]).u32(2_000_000).u32(5);
        }
        0x1101 => return latency(o, d),
        0x1102 => {
            o.u8(0);
            count(o);
            for (number, _, access) in PROPERTIES { o.u16(number).u16(access); }
        }
        0x2000 | 0x2010 => channels(o, op == 0x2010, r16(d, 12).unwrap_or(1).max(1), dev),
        0x2201 => {
            let (result, make) = multicast::read(d, flows, dev.rate, dev.outs());
            if result != OK { return (result, None); }
            o.u16(make.len() as u16).u16(0);
            for (id, _) in &make { o.u16(*id); }
            return (OK, Some(Order::Multicast { make, end: vec![] }));
        }
        // How many, 0, their numbers. Also one that is not there is done: a refusal is asked again without end.
        0x2202 => {
            let end: Vec<u16> = (0..r16(d, 10).unwrap_or(0) as usize).map_while(|i| r16(d, 14 + 2 * i)).filter(|id| *id > 0).collect();
            return (OK, (!end.is_empty()).then_some(Order::Multicast { make: vec![], end }));
        }
        0x2200 => list_flows(o, r16(d, 12).unwrap_or(1).max(1), dev, flows),
        0x3000 => return (control_inputs::list(o, r16(d, 12).unwrap_or(1).max(1), dev, inputs), None),
        0x2032 | 0x2204 => { o.zeros(2); }
        // Two places, none used, as from a genuine unit without a flow: which flows bring our inputs is not told yet.
        0x3200 => { o.u8(2).zeros(5); }
        0x3010 | 0x3014 => return control_inputs::subscribe(op, d, dev.ins()),
        // The UDP ports that receivers use. Without it a controller speaks of different clock domains.
        0x3300 => { o.bytes(&[0x38, 0, 0x38, 0xfd, 0x38, 0xfe, 0x38, 0xff]); }
        0x2320 | 0x4100 => return (NO_SERVICE, None),
        _ => return (UNKNOWN, None),
    }
    (OK, None)
}

fn rename(d: &[u8]) -> (u16, Option<Order>) {
    let text = &d[HEAD..];
    let name = match text.iter().position(|c| *c == 0) {
        _ if text.is_empty() => MODEL,
        Some(0) => MODEL,
        Some(n) => std::str::from_utf8(&text[..n]).unwrap_or(""),
        None => "",
    };
    if good_name(name) { (OK, Some(Order::Name(name.into()))) } else { (UNKNOWN, None) }
}

/// A list of properties like that of 0x1100; those that are no latency are passed over. The answer is the content again.
fn latency(o: &mut Out, d: &[u8]) -> (u16, Option<Order>) {
    let mut found = None;
    for i in 0..d.get(HEAD + 1).copied().unwrap_or(0) as usize {
        let (Some(number), Some(at)) = (r16(d, HEAD + 2 + 4 * i), r16(d, HEAD + 4 + 4 * i)) else { return (UNKNOWN, None) };
        if number != 0x8205 && number != 0x8301 { continue; }
        found = r32(d, at as usize).filter(|ns| at as usize >= HEAD + 2 && LATENCIES.contains(ns));
        if found.is_none() { return (UNKNOWN, None); }
    }
    let Some(ns) = found else { return (UNKNOWN, None) };
    o.bytes(&d[HEAD..]);
    (OK, Some(Order::Latency(ns)))
}

/// The 16 bytes that lists of channels refer to: rate and sample format.
pub fn format(o: &mut Out, dev: &Device) { o.u32(dev.rate).bytes(&[1, 1, 0, 24, 4, 0, 0, 24, 0, 24, 0, 4]); }

/// Our channels from `first` on: number, format and name, or for `given` the names that a controller could have given: the same.
fn channels(o: &mut Out, given: bool, first: u16, dev: &Device) {
    let (n, size) = ((dev.outs() + 1).saturating_sub(first), if given { 6 } else { 8 });
    o.u8(n as u8).u8(n as u8);
    let list = o.d.len();
    o.zeros(n as usize * size);
    let form = o.d.len() as u16;
    if given { o.zeros(4); } else { format(o, dev); }
    for i in 0..n {
        let (at, c) = (list + i as usize * size, first + i);
        o.at16(at, c);
        o.at16(at + 2, if given { c } else { 7 });
        if !given { o.at16(at + 4, form); }
        let name = o.text(&format!("{c:02}"));
        o.at16(at + size - 2, name);
    }
}

/// The flows in use. One network is shown of each, A or else B: how two would look is a guess.
fn list_flows(o: &mut Out, first: u16, dev: &Device, flows: &[Option<Flow>]) {
    // As many places as the SD16 firmware has, which controllers have read; more only when they are needed.
    let places = if flows.iter().flatten().count() > 8 { flows::MOST } else { 8 };
    o.u8(places as u8).u8(0).zeros(2 * places);
    let mut n = 0;
    for (k, f) in flows.iter().enumerate().skip(first as usize - 1).take(flows::MOST) {
        let Some(f) = f else { continue };
        let Some(to) = f.to[0].or(f.to[1]) else { continue };
        let to: SocketAddrV4 = to;
        let name = o.text(&format!("{:02}", k + 1));
        let at = o.align4().d.len();
        // 0x11: made by a receiver, unicast; 0x02: by a controller, to a group; 24 bits, one target
        o.u16(k as u16 + 1).u16(if f.is_group() { 0x02 } else { 0x11 }).u32(dev.rate).u32(24).u16(1).u16(f.channels.len() as u16).u16(0);
        for c in &f.channels { o.u16(*c); }
        o.u16(0).align4();
        let target = o.d.len() as u16;
        o.at16(at + 16, target);
        o.at16(at + 18 + 2 * f.channels.len(), target + 8);
        o.u16(0x0802).u16(to.port()).bytes(&to.ip().octets()).bytes(&[0x0a, 0, 0, 1, 0, 0, 0, 0]).u16(f.samples as u16).u16(name).u32(LATENCY_NS).zeros(4);
        o.at16(HEAD + 2 + 2 * n, at as u16);
        n += 1;
    }
    o.d[HEAD + 1] = n as u8;
}

#[cfg(test)]
mod tests {
    use super::*;

    const NONE: [Option<View>; MOST] = [const { None }; MOST];
    fn device() -> Device { Device::new("ATSB-MAC", [0, 1, 2, 3, 4, 5], 96000).unwrap() }
    fn ask(code: u16, content: &[u8]) -> Vec<u8> {
        let mut o = Out::default();
        o.u16(0x2809).u16(10 + content.len() as u16).u16(0x1234).u16(code).u16(0).bytes(content);
        o.d
    }
    fn answer(d: &[u8]) -> (Vec<u8>, Option<Order>) {
        let (a, o) = request(d, false, &device(), [10, 0, 0, 7], &[], &NONE);
        (a.unwrap(), o)
    }

    #[test]
    fn a_name_is_taken_or_refused_whole() {
        let (a, o) = answer(&ask(0x1001, b"Stage-1\0"));
        assert_eq!((r16(&a, 8), o), (Some(1), Some(Order::Name("Stage-1".into()))));
        assert_eq!(answer(&ask(0x1001, b"\0")).1, Some(Order::Name(crate::device::MODEL.into())), "none is the default");
        for n in [&b"bad name\0"[..], b"no-end", b"-x\0", &[b'x'; 40]] {
            let (a, o) = answer(&ask(0x1001, n));
            assert_eq!((r16(&a, 8), o), (Some(0x22), None));
        }
    }

    #[test]
    fn a_latency_is_taken() {
        let mut c = vec![1, 1, 0x83, 0x01, 0, 16];
        c.extend(2_000_000u32.to_be_bytes());
        let (a, o) = answer(&ask(0x1101, &c));
        assert_eq!((&a[10..], o), (&c[..], Some(Order::Latency(2_000_000))));
        c[5] = 17;
        assert_eq!(answer(&ask(0x1101, &c)).1, None, "the value would lie outside");
        c[5] = 16;
        c[6] = 0xff;
        assert_eq!(answer(&ask(0x1101, &c)).1, None);
    }

    #[test]
    fn what_we_do_not_know_gets_an_error_and_what_is_no_request_nothing() {
        assert_eq!(r16(&answer(&ask(0x7777, b"")).0, 8), Some(0x22));
        let mut d = ask(0x1000, b"");
        d[9] = 1;
        assert_eq!(request(&d, false, &device(), [0; 4], &[], &NONE).0, None, "an answer of somebody");
        assert_eq!(request(&ask(0x1000, b""), true, &device(), [0; 4], &[], &NONE).0, None);
        assert!(request(&ask(0x1001, b""), true, &device(), [0; 4], &[], &NONE).0.is_some());
    }

    #[test]
    fn damaged_requests_do_no_harm() {
        let mut seed = 5u64;
        let mut random = |n: usize| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) as usize % n
        };
        let codes = [0x1000, 0x1001, 0x1002, 0x1003, 0x1100, 0x1101, 0x1102, 0x2000, 0x2010, 0x2200, 0x2201, 0x3000, 0x3010, 0x3014, 0x3200, 0x3300];
        let flow = Some(Flow { to: [None, Some(SocketAddrV4::new([10, 0, 0, 9].into(), 14336))], samples: 16, channels: vec![1, 2, 0, 4] });
        for _ in 0..100_000 {
            let mut c: Vec<u8> = (0..random(40)).map(|_| if random(3) == 0 { random(256) as u8 } else { random(24) as u8 }).collect();
            c.truncate(random(41));
            let mut d = ask(codes[random(codes.len())], &c);
            if random(4) == 0 { let n = random(d.len() + 1); d.truncate(n); }
            if let (Some(a), _) = request(&d, random(9) == 0, &device(), [10, 0, 0, 7], &[flow.clone(), None], &NONE) {
                assert_eq!(r16(&a, 2), Some(a.len() as u16));
                assert!(a.len() < 1400);
            }
        }
    }
}
