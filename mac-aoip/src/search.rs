// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Finds the sender of a channel: one question in discovery, and the reading of the record that answers it. No sockets here. Fields: docs/protocol-notes.md of the SD16 firmware.
use crate::dns::{name_at, put_name};
use crate::wire::{r16, r32, Out};
use std::net::Ipv4Addr;

const CHANNELS: &str = "_netaudio-chan._udp.local";
const BUNDLES: &str = "_netaudio-bund._udp.local";
const TXT: u16 = 16;
const SRV: u16 = 33;

/// What a sender says about one of its channels, or about a multicast flow (bundle).
#[derive(Clone, Default, PartialEq, Debug)]
pub struct Record {
    /// Number of the channel at the sender.
    pub id: u16,
    /// Channels that fit one flow.
    pub slots: u16,
    pub rate: u32,
    /// Least samples a packet that it likes to send.
    pub samples: u16,
    /// Port for requests; of a bundle that of the audio.
    pub port: u16,
    pub bits24: bool,
    /// It can send over two networks.
    pub two: bool,
    /// The bundle that has the channel, and the place there, from 1.
    pub bundle: Option<(String, u16)>,
    /// Groups of a bundle on A and on B.
    pub groups: [Option<Ipv4Addr>; 2],
}

/// What a response says about a channel.
#[derive(Clone, PartialEq, Debug)]
pub enum Found { Nothing, Gone, Here(Record) }

fn full(name: &str, unit: &str, bundle: bool) -> String { format!("{name}@{unit}.{}", if bundle { BUNDLES } else { CHANNELS }) }

/// The question for a channel, or a bundle, of `unit`.
pub fn question(name: &str, unit: &str, bundle: bool) -> Vec<u8> {
    let mut o = Out::default();
    o.zeros(4).u16(2).zeros(6);
    for kind in [TXT, SRV] {
        put_name(&mut o, &full(name, unit, bundle));
        o.u16(kind).u16(1);
    }
    o.d
}

/// What the response `d` says about it.
pub fn read(d: &[u8], name: &str, unit: &str, bundle: bool) -> Found {
    let (wanted, usual) = (full(name, unit, bundle).to_lowercase(), crate::inputs::FLOW_PORT);
    if r16(d, 2).is_none_or(|flags| flags & 0x8000 == 0) { return Found::Nothing; }
    let (mut at, mut r, mut found) = (12, Record { port: usual, ..Record::default() }, Found::Nothing);
    for _ in 0..r16(d, 4).unwrap_or(0) {
        let Some((_, end)) = name_at(d, at) else { return Found::Nothing };
        at = end + 4;
    }
    // Until the end of the packet, whatever the counts say.
    while let Some((owner, end)) = name_at(d, at) {
        let (Some(kind), Some(life), Some(n)) = (r16(d, end), r32(d, end + 4), r16(d, end + 8)) else { break };
        let Some(content) = d.get(end + 10..end + 10 + n as usize) else { break };
        at = end + 10 + n as usize;
        if owner != wanted || (kind != TXT && kind != SRV) { continue; }
        if life == 0 { return Found::Gone; }
        if kind == SRV {
            if let Some(p) = r16(content, 4) { if !bundle { r.port = p; } }
        } else {
            texts(content, &mut r);
            found = Found::Here(Record::default());
        }
    }
    if found == Found::Nothing { found } else { Found::Here(r) }
}

/// The entries key=value of a text.
fn texts(mut d: &[u8], r: &mut Record) {
    while let [n, rest @ ..] = d {
        let Some(entry) = rest.get(..*n as usize) else { return };
        d = &rest[*n as usize..];
        let Some((key, v)) = std::str::from_utf8(entry).ok().and_then(|t| t.split_once('=')) else { continue };
        let first = |v: &str| v.split(',').next().unwrap_or("").parse::<u32>().unwrap_or(0);
        let number = |v: &str| first(v).try_into().unwrap_or(0u16);
        let group = |v: &str| v.parse::<Ipv4Addr>().ok().filter(|g| g.octets()[0] == 239);
        match key {
            "id" => r.id = number(v),
            "nchan" => r.slots = number(v),
            "rate" => r.rate = first(v),
            "fpp" => r.samples = number(v),
            "enc" => r.bits24 = v.split(',').any(|x| x == "24"),
            "nred" => r.two = number(v) > 0,
            "p.0" => r.port = number(v),
            "a.0" => r.groups[0] = group(v),
            "a.1" => r.groups[1] = group(v),
            // The first bundle is as good as any.
            _ => if let (Some(b), None) = (key.strip_prefix("b."), &r.bundle) { if number(v) > 0 { r.bundle = Some((b.into(), number(v))); } },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{device::Device, discovery};

    fn sender(two: bool) -> Device { Device { sounds: true, two_networks: two, ..Device::new("Desk-1", [0; 6], 96000).unwrap() } }

    #[test]
    fn our_own_sender_is_found_by_our_question() {
        let q = question("03", "DESK-1", false);
        let answer = &discovery::answers(&q, &sender(true), [10, 0, 0, 1])[0];
        let Found::Here(r) = read(answer, "03", "desk-1", false) else { panic!() };
        assert_eq!(r, Record { id: 3, slots: 4, rate: 96000, samples: 16, port: 24456, bits24: true, two: true, bundle: None, groups: [None; 2] });
        let Found::Here(r) = read(&discovery::answers(&q, &sender(false), [0; 4])[0], "03", "Desk-1", false) else { panic!() };
        assert!(!r.two);
        assert_eq!(read(answer, "04", "Desk-1", false), Found::Nothing);
        assert_eq!(read(answer, "03", "Desk-2", false), Found::Nothing);
        for n in 0..answer.len() { read(&answer[..n], "03", "Desk-1", false); }
    }

    #[test]
    fn a_goodbye_is_told_from_silence() {
        assert!(discovery::goodbye(&sender(true), [0; 4]).iter().any(|d| read(d, "01", "Desk-1", false) == Found::Gone));
        assert_eq!(read(&question("01", "Desk-1", false), "01", "Desk-1", false), Found::Nothing);
    }

    #[test]
    fn a_channel_in_a_bundle_and_the_bundle() {
        let response = |name: String, texts: &[&str]| {
            let mut o = Out::default();
            o.u16(0).u16(0x8400).u16(0).u16(1).zeros(4);
            put_name(&mut o, &name);
            o.u16(TXT).u16(0x8001).u32(120).u16(texts.iter().map(|t| t.len() as u16 + 1).sum());
            for t in texts { o.u8(t.len() as u8).bytes(t.as_bytes()); }
            o.d
        };
        let Found::Here(r) = read(&response(full("Kick", "S", false), &["id=7", "enc=16,24", "b.2=5", "b.3=1", "nchan=8"]), "kick", "s", false) else { panic!() };
        assert_eq!((r.id, r.bits24, r.bundle), (7, true, Some(("2".into(), 5))));
        let Found::Here(r) = read(&response(full("2", "S", true), &["a.0=239.255.3.4", "a.1=239.254.3.4", "p.0=4321", "nchan=8", "rate=48000", "enc=16"]), "2", "S", true) else { panic!() };
        assert_eq!((r.groups, r.port, r.bits24), ([Some(Ipv4Addr::new(239, 255, 3, 4)), Some(Ipv4Addr::new(239, 254, 3, 4))], 4321, false));
        let Found::Here(r) = read(&response(full("2", "S", true), &["a.0=1.1.1.1", "a.1=nonsense", "p.0=99999999"]), "2", "S", true) else { panic!() };
        assert_eq!(r.groups, [None; 2], "no group");
    }
}
