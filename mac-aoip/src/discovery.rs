// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Adapted, by way of the SD16 firmware, from Inferno-FPGA, Copyright 2025-2026 Nick, Apache-2.0: LICENSES/Inferno-FPGA-NOTICE.txt
//! Our records in discovery (mDNS), and the answers to questions about them. No sockets here. The records are those of the SD16 firmware (mdns.c there), with our own ports.
use crate::device::{ports, Device, LATENCY_NS, MAKER, MODEL};
use crate::dns::{name_at, put_name};
use crate::multicast::{Group, PORT as PORT_MEDIA};
use crate::wire::{hex, r16, Out};

pub const GROUP: [u8; 4] = [224, 0, 0, 251];
pub const PORT: u16 = 5353;

/// The packets that answer the question `q`; none if it is not about us. `ip`: our address on the network that asks.
pub fn answers(q: &[u8], d: &Device, ip: [u8; 4]) -> Vec<Vec<u8>> {
    let mut wanted: Vec<Packet> = Vec::new();
    if r16(q, 2).is_none_or(|flags| flags & 0x8000 != 0) { return vec![]; }
    let mut at = 12;
    for _ in 0..r16(q, 4).unwrap_or(0).min(QUESTIONS_MOST) {
        let Some((name, end)) = name_at(q, at) else { break };
        if q.len() < end + 4 { break; }
        at = end + 4;
        for p in packets(d) { if p.is_about(&name, d) && !wanted.contains(&p) { wanted.push(p); } }
    }
    wanted.iter().map(|p| p.build(d, ip, false)).collect()
}
/// Takes back the multicast flow `g`, which was there until now.
pub fn goodbye_group(d: &Device, ip: [u8; 4], g: &Group) -> Vec<u8> { Packet::Bundle(g.id).build(&Device { groups: vec![g.clone()], ..d.clone() }, ip, true) }
/// All that we have to say, for a start.
pub fn everything(d: &Device, ip: [u8; 4]) -> Vec<Vec<u8>> { packets(d).map(|p| p.build(d, ip, false)).collect() }
/// The same, taken back, but for the list of services: that is every device's.
pub fn goodbye(d: &Device, ip: [u8; 4]) -> Vec<Vec<u8>> { packets(d).filter(|p| *p != Packet::Services).map(|p| p.build(d, ip, true)).collect() }

/// Looked at in one datagram.
const QUESTIONS_MOST: u16 = 32;
const SERVICES: &str = "_services._dns-sd._udp.local";
const ARC: &str = "_netaudio-arc._udp.local";
const CMC: &str = "_netaudio-cmc._udp.local";
const CHANNELS: &str = "_netaudio-chan._udp.local";
const BUNDLES: &str = "_netaudio-bund._udp.local";
const A: u16 = 1;
const PTR: u16 = 12;
const TXT: u16 = 16;
const SRV: u16 = 33;

/// One of our packets, each with all that belongs together: a receiver that gets a text without its port would ask at the usual one, which is not ours.
#[derive(Clone, Copy, PartialEq)]
enum Packet { Host, Arc, Cmc, /** The channels from this one on, as many as LISTED. */ List(u16), Services, Channel(u16), /** A multicast flow by its number. */ Bundle(u16) }
/// Channels in one packet of the list: all 16 would not fit.
const LISTED: u16 = 8;

fn packets(d: &Device) -> impl Iterator<Item = Packet> + use<'_> {
    let channels = (1..=d.outs()).step_by(LISTED as usize).map(Packet::List).chain((1..=d.outs()).map(Packet::Channel)).filter(|_| d.sounds);
    let bundles = d.groups.iter().map(|g| Packet::Bundle(g.id)).filter(|_| d.sounds);
    [Packet::Host, Packet::Arc, Packet::Cmc, Packet::Services].into_iter().chain(channels).chain(bundles)
}

/// A record. What only we have (all but PTR) replaces what others remember.
fn record(o: &mut Out, name: &str, kind: u16, gone: bool, content: impl FnOnce(&mut Out)) {
    put_name(o, name);
    let life = if gone { 0 } else if kind == PTR { 4500 } else { 120 };
    o.u16(kind).u16(if kind == PTR { 1 } else { 0x8001 }).u32(life);
    let at = o.d.len();
    o.u16(0);
    content(o);
    o.at16(at, (o.d.len() - at - 2) as u16);
}

impl Packet {
    fn name(self, d: &Device) -> String {
        match self {
            Packet::Host => format!("{}.local", d.name),
            Packet::Arc => format!("{}.{ARC}", d.name),
            Packet::Cmc => format!("{}.{CMC}", d.name),
            Packet::List(_) => CHANNELS.into(),
            Packet::Services => SERVICES.into(),
            Packet::Channel(c) => format!("{c:02}@{}.{CHANNELS}", d.name),
            Packet::Bundle(id) => format!("{id}@{}.{BUNDLES}", d.name),
        }
    }

    /// `name` in small letters.
    fn is_about(self, name: &str, d: &Device) -> bool { name == self.name(d).to_lowercase() || (self == Packet::Arc && name == ARC) || (self == Packet::Cmc && name == CMC) || (matches!(self, Packet::Bundle(_)) && name == BUNDLES) }

    fn build(self, d: &Device, ip: [u8; 4], gone: bool) -> Vec<u8> {
        let (mut o, name, host) = (Out::default(), self.name(d), Packet::Host.name(d));
        let maker = format!("mf={MAKER}|model=_{}", hex(MODEL.as_bytes()));
        let (port, texts, list) = match self {
            Packet::Arc => (ports::ARC, format!("arcp_vers=2.8.9|arcp_min=0.2.4|router_vers=4.4.0|router_info={MODEL}|{maker}"), Some(ARC)),
            Packet::Cmc => (ports::CMC, format!("id={}|process=0|cmcp_vers=1.2.0|cmcp_min=1.0.0|server_vers=4.1.0|channels=0x6000004d|{maker}", hex(&d.id())), Some(CMC)),
            Packet::Channel(c) => {
                // Its place in a multicast flow: then receivers join that and ask us for nothing.
                let place = |g: &Group| Some(format!("|b.{}={}", g.id, g.channels.iter().position(|x| *x == c)? + 1));
                let in_group = d.groups.iter().find_map(place).unwrap_or_default();
                let two = if d.two_networks { "|nred=1" } else { "" };
                (ports::FLOW, format!("txtvers=2|dbcp1=0x1200|id={c}|dbcp=0x1004|rate={}|en=24|pcm=3 4|enc=24|latency_ns={LATENCY_NS}|fpp=16,16|nchan={}{in_group}{two}|at2", d.rate, d.outs().min(8)), None)
            }
            Packet::Bundle(id) => match d.groups.iter().find(|g| g.id == id) {
                Some(g) => (PORT_MEDIA, format!("txtvers=1|id={id}|nchan={}|latency_ns={LATENCY_NS}|fpp={}|rate={}|enc=24|at2|a.0={}|p.0={PORT_MEDIA}", g.channels.len(), g.samples, d.rate, g.ip), Some(BUNDLES)),
                None => (0, String::new(), None),
            },
            _ => (0, String::new(), None),
        };
        // Number 0, a response that decides; how many answers and how many records beside them come at the end.
        o.u16(0).u16(0x8400).zeros(8);
        let (mut answer, mut beside) = (0, 1);
        let mut pointer = |o: &mut Out, from: &str, to: &str| { answer += 1; record(o, from, PTR, gone, |o| put_name(o, to)); };
        if let Some(l) = list { pointer(&mut o, l, &name); }
        match self {
            Packet::Host => { answer = 1; beside = 0; }
            Packet::List(first) => (first..=d.outs().min(first + LISTED - 1)).for_each(|c| pointer(&mut o, CHANNELS, &Packet::Channel(c).name(d))),
            Packet::Services => [ARC, CMC, CHANNELS].iter().chain((!d.groups.is_empty()).then_some(&BUNDLES)).for_each(|s| pointer(&mut o, SERVICES, s)),
            _ => {
                answer += 2;
                record(&mut o, &name, SRV, gone, |o| { o.zeros(4).u16(if port == PORT_MEDIA { port } else { port + d.ports_moved }); put_name(o, &host); });
                record(&mut o, &name, TXT, gone, |o| texts.split('|').for_each(|t| { o.u8(t.len() as u8).bytes(t.as_bytes()); }));
            }
        }
        record(&mut o, &host, A, gone, |o| { o.bytes(&ip); });
        o.at16(6, answer);
        o.at16(10, beside);
        o.d
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::r32;

    /// What stands behind the @ in the name of a channel.
    const CHAN: &str = "atsb-mac._netaudio-chan._udp.local";
    const IP: [u8; 4] = [10, 0, 0, 7];
    fn device() -> Device { Device { sounds: true, ..Device::new("ATSB-MAC", [0, 1, 2, 3, 4, 5], 96000).unwrap() } }
    fn question(name: &str, kind: u16) -> Vec<u8> {
        let mut o = Out::default();
        o.zeros(4).u16(1).zeros(6);
        put_name(&mut o, name);
        o.u16(kind).u16(1);
        o.d
    }
    /// (name, kind, life, content) of every record.
    fn records(d: &[u8]) -> Vec<(String, u16, u32, Vec<u8>)> {
        assert_eq!((r16(d, 2), r16(d, 4), r16(d, 8)), (Some(0x8400), Some(0), Some(0)));
        let (mut at, mut all) = (12, vec![]);
        for _ in 0..r16(d, 6).unwrap() + r16(d, 10).unwrap() {
            let (name, next) = name_at(d, at).unwrap();
            let n = r16(d, next + 8).unwrap() as usize;
            all.push((name, r16(d, next).unwrap(), r32(d, next + 4).unwrap(), d[next + 10..next + 10 + n].to_vec()));
            at = next + 10 + n;
        }
        assert_eq!(at, d.len());
        all
    }
    fn service(found: &[Vec<u8>], name: &str) -> (u16, Vec<String>) {
        let all: Vec<_> = found.iter().flat_map(|p| records(p)).collect();
        let get = |k| all.iter().find(|r| r.0 == name && r.1 == k).unwrap_or_else(|| panic!("{name} {k}")).3.clone();
        let (srv, mut t, mut texts) = (get(33), &get(16)[..], vec![]);
        assert_eq!(name_at(&srv, 6).unwrap().0, "atsb-mac.local");
        assert!(all.iter().any(|r| r.0 == "atsb-mac.local" && r.1 == 1 && r.3 == IP));
        while let [n, rest @ ..] = t {
            texts.push(String::from_utf8(rest[..*n as usize].to_vec()).unwrap());
            t = &rest[*n as usize..];
        }
        (r16(&srv, 4).unwrap(), texts)
    }

    #[test]
    fn a_service_is_found_with_our_ports() {
        for (s, port, has) in [("arc", 24440, "router_info=ATSB-MAC"), ("cmc", 24800, "id=020102fffe030405")] {
            for asked in [format!("_netaudio-{s}._udp.local"), format!("atsb-MAC._netaudio-{s}._udp.local")] {
                let found = answers(&question(&asked, 12), &device(), IP);
                let (p, t) = service(&found, &format!("atsb-mac._netaudio-{s}._udp.local"));
                assert_eq!(p, port);
                assert!(t.iter().any(|x| x == has), "{t:?}");
            }
        }
    }

    #[test]
    fn a_channel_has_its_port_and_text_together() {
        let found = answers(&question(&format!("03@{CHAN}"), 16), &device(), IP);
        assert_eq!(found.len(), 1);
        let (p, t) = service(&found, &format!("03@{CHAN}"));
        assert_eq!(p, 24456);
        for x in ["id=3", "rate=96000", "enc=24", "nchan=4", "latency_ns=2000000", "fpp=16,16"] { assert!(t.contains(&x.to_string()), "{x}: {t:?}"); }
        assert!(!t.iter().any(|x| x.starts_with("nred")));
        let mut two = device();
        two.two_networks = true;
        assert!(service(&answers(&question(&format!("03@{CHAN}"), 16), &two, IP), &format!("03@{CHAN}")).1.contains(&"nred=1".to_string()));
    }

    #[test]
    fn channels_are_not_shown_before_they_can_sound() {
        let mut d = device();
        d.sounds = false;
        for q in ["_netaudio-chan._udp.local".to_string(), format!("03@{CHAN}")] { assert!(answers(&question(&q, 255), &d, IP).is_empty()); }
        assert!(!everything(&d, IP).iter().flat_map(|p| records(p)).any(|r| r.0.ends_with("-chan._udp.local")));
        assert_eq!(answers(&question("_netaudio-arc._udp.local", 12), &d, IP).len(), 1, "a controller sees us all the same");
    }

    #[test]
    fn the_list_of_channels_has_all() {
        let found = answers(&question("_netaudio-chan._udp.local", 12), &device(), IP);
        let all: Vec<_> = found.iter().flat_map(|p| records(p)).filter(|r| r.1 == 12).map(|r| name_at(&r.3, 0).unwrap().0).collect();
        assert_eq!(all, ["01", "02", "03", "04"].map(|c| format!("{c}@{CHAN}")));
    }

    #[test]
    fn sixteen_channels_are_all_there_and_fit() {
        let d = Device { channels_out: 16, name: "n".repeat(31), ..device() };
        let found = answers(&question("_netaudio-chan._udp.local", 12), &d, IP);
        assert_eq!(found.iter().flat_map(|p| records(p)).filter(|r| r.1 == 12).count(), 16);
        assert!(everything(&d, IP).iter().all(|p| p.len() < 1400));
        assert_eq!(answers(&question(&format!("16@{}.{}", d.name, CHANNELS), 16), &d, IP).len(), 1);
    }

    #[test]
    fn a_unit_that_only_receives_shows_no_channel() {
        let d = Device { transmits: false, ..device() };
        assert!(answers(&question("_netaudio-chan._udp.local", 12), &d, IP).is_empty() && answers(&question(&format!("01@{CHAN}"), 16), &d, IP).is_empty());
        assert_eq!(answers(&question("_netaudio-arc._udp.local", 12), &d, IP).len(), 1);
    }

    #[test]
    fn a_multicast_flow_is_found_by_our_own_search() {
        use crate::search::{question as ask, read, Found};
        let g = Group { id: 16, ip: [239, 255, 70, 5].into(), samples: 32, channels: vec![4, 2] };
        let d = Device { groups: vec![g.clone()], ..device() };
        let Found::Here(c) = read(&answers(&ask("02", "ATSB-MAC", false), &d, IP)[0], "02", "ATSB-MAC", false) else { panic!() };
        assert_eq!(c.bundle, Some(("16".into(), 2)));
        let Found::Here(c) = read(&answers(&ask("01", "ATSB-MAC", false), &d, IP)[0], "01", "ATSB-MAC", false) else { panic!() };
        assert_eq!(c.bundle, None);
        let Found::Here(b) = read(&answers(&ask("16", "ATSB-MAC", true), &d, IP)[0], "16", "ATSB-MAC", true) else { panic!() };
        assert_eq!((b.groups[0], b.port, b.slots, b.samples, b.rate, b.bits24), (Some(g.ip), 4321, 2, 32, 96000, true));
        assert_eq!(read(&goodbye_group(&device(), IP, &g), "16", "ATSB-MAC", true), Found::Gone);
        assert_eq!(answers(&question("_netaudio-bund._udp.local", 12), &d, IP).len(), 1);
    }

    #[test]
    fn others_get_nothing() {
        for n in ["atsb-mac2.local", &format!("05@{CHAN}"), &format!("00@{CHAN}"), &format!("01@x{CHAN}"), "_http._tcp.local", "local"] {
            assert!(answers(&question(n, 255), &device(), IP).is_empty(), "{n}");
        }
        let mut response = question("atsb-mac.local", 1);
        response[2] = 0x84;
        assert!(answers(&response, &device(), IP).is_empty());
        let q = question("atsb-mac.local", 1);
        assert_eq!(answers(&q, &device(), IP).len(), 1);
        for n in 0..q.len() { assert!(answers(&q[..n], &device(), IP).is_empty()); }
    }

    #[test]
    fn many_questions_get_one_answer_each() {
        let mut q = question("atsb-mac.local", 1);
        let one = q[12..].to_vec();
        for _ in 0..200 { q.extend(&one); }
        q[4..6].copy_from_slice(&201u16.to_be_bytes());
        assert_eq!(answers(&q, &device(), IP).len(), 1);
    }

    #[test]
    fn goodbye_takes_back_what_was_said() {
        let names = |v: Vec<Vec<u8>>| v.iter().flat_map(|p| records(p)).filter(|r| r.1 != 1).map(|r| (r.0, r.1)).collect::<Vec<_>>();
        assert!(goodbye(&device(), IP).iter().flat_map(|p| records(p)).all(|r| r.2 == 0));
        let mut said = names(everything(&device(), IP));
        said.retain(|r| r.0 != SERVICES);
        assert_eq!(names(goodbye(&device(), IP)), said, "the list of services is that of every device");
        assert!(everything(&device(), IP).iter().all(|p| p.len() < 1400));
    }
}
