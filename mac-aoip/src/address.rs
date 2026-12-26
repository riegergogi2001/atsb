// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Addresses of the two interfaces of this Mac, changed by a controller: only while the owner allows it, since whoever is on the audio network can ask and there is no password. What is
//! asked for is checked first; then macOS is told by its own tool, in a thread of its own, because that takes seconds.
use crate::net::Interface;
use crate::wire::{r16, r32};
use std::collections::HashMap;
use std::net::Ipv4Addr;
use std::process::Command;
use std::sync::{mpsc, Arc, Mutex};

const TOOL: &str = "/usr/sbin/networksetup";

/// What an interface is to get.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Wish {
    /// From a server, or found by itself.
    Automatic,
    /// `router` None: there is none.
    Fixed { ip: Ipv4Addr, mask: Ipv4Addr, router: Option<Ipv4Addr> },
}

/// Reads an order (record 0x0013): the network, 0 or 1, and what it is to get. A question has the same number and is shorter.
pub fn read(d: &[u8]) -> Option<(usize, Wish)> {
    let side = r16(d, 40).filter(|s| *s < 2)? as usize;
    let at = |i: usize| r32(d, i).map(Ipv4Addr::from);
    // The address of a name server at 52 is passed over: an audio network has none, and the Mac keeps its own.
    let (ip, mask, router) = (at(44)?, at(48)?, at(56)?);
    match r16(d, 42)? {
        0 => Some((side, Wish::Automatic)),
        2 => Some((side, Wish::Fixed { ip, mask, router: (!router.is_unspecified()).then_some(router) })),
        _ => None,
    }
}

/// Whether the address can be: that of a unit in a network of its own. `others`: the other interfaces of this Mac, whose traffic would go astray if two had the same network.
pub fn check(w: &Wish, others: &[Interface]) -> Result<(), String> {
    let Wish::Fixed { ip, mask, router } = *w else { return Ok(()) };
    let (i, m) = (u32::from(ip), u32::from(mask));
    if m.count_ones() != m.leading_ones() || !(8..=30).contains(&m.leading_ones()) { return Err(format!("{mask} is no subnet mask")); }
    if ip.is_loopback() || ip.is_multicast() || ip.octets()[0] == 0 || ip.octets()[0] >= 224 || i & !m == 0 || i & !m == !m { return Err(format!("{ip} with {mask} is no address for a device")); }
    if router.is_some_and(|r| u32::from(r) & m != i & m || r == ip) { return Err("the router is not in that network".into()); }
    let same = |o: &Interface| o.ip.is_some_and(|a| { let both = m & u32::from(o.mask); u32::from(a) & both == i & both });
    if others.iter().any(same) { return Err(format!("{ip} is in the network of another interface of this Mac")); }
    Ok(())
}

/// The name under which macOS keeps the settings of the interface `bsd`, out of what `networksetup -listnetworkserviceorder` says.
fn service<'a>(list: &'a str, bsd: &str) -> Option<&'a str> {
    let mut last = None;
    for line in list.lines() {
        if line.ends_with(&format!("Device: {bsd})")) { return last; }
        last = line.strip_prefix('(').and_then(|l| l.split_once(") ")).map(|l| l.1);
    }
    None
}

/// The arguments that give a wish to the tool.
fn arguments(service: &str, w: &Wish) -> Vec<String> {
    match w {
        Wish::Automatic => vec!["-setdhcp".into(), service.into()],
        Wish::Fixed { ip, mask, router } => vec!["-setmanual".into(), service.into(), ip.to_string(), mask.to_string(), router.map_or(String::new(), |r| r.to_string())],
    }
}

/// The thread that speaks with macOS.
pub struct Addresses { jobs: mpsc::Sender<(String, Option<Wish>)>, fixed: Arc<Mutex<HashMap<String, bool>>> }

impl Default for Addresses {
    fn default() -> Self {
        let (jobs, todo) = mpsc::channel::<(String, Option<Wish>)>();
        let fixed = Arc::new(Mutex::new(HashMap::new()));
        let found = fixed.clone();
        std::thread::spawn(move || for (bsd, wish) in todo {
            let run = |a: &[&str]| Command::new(TOOL).args(a).output().ok().map(|o| (o.status.success(), String::from_utf8_lossy(&o.stdout).into_owned()));
            let Some((_, list)) = run(&["-listnetworkserviceorder"]) else { continue };
            let Some(name) = service(&list, &bsd) else { continue };
            if let Some(w) = wish {
                let a = arguments(name, &w);
                match run(&a.iter().map(String::as_str).collect::<Vec<_>>()) {
                    Some((true, said)) if !said.contains("Error") => eprintln!("{bsd}: {w:?}, asked for by a controller"),
                    r => eprintln!("{bsd}: {w:?} was refused by macOS: {}", r.map_or(String::new(), |r| r.1)),
                }
            }
            if let Some((_, info)) = run(&["-getinfo", name]) { found.lock().unwrap().insert(bsd, info.starts_with("Manual")); }
        });
        Addresses { jobs, fixed }
    }
}

impl Addresses {
    /// Gives the interface `bsd` another address, soon.
    pub fn set(&self, bsd: &str, w: Wish) { let _ = self.jobs.send((bsd.into(), Some(w))); }
    /// Finds out how it gets its address, soon.
    pub fn look(&self, bsd: &str) { let _ = self.jobs.send((bsd.into(), None)); }
    /// Its address is a fixed one, as far as we know.
    pub fn is_fixed(&self, bsd: &str) -> bool { self.fixed.lock().unwrap().get(bsd).copied().unwrap_or(false) }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::Out;

    fn order(side: u16, mode: u16, ip: [u8; 4], mask: [u8; 4], router: [u8; 4]) -> Vec<u8> {
        let mut o = Out::default();
        o.zeros(40).u16(side).u16(mode).bytes(&ip).bytes(&mask).zeros(4).bytes(&router).zeros(8);
        o.d
    }
    fn fixed(ip: [u8; 4], mask: [u8; 4], router: Option<[u8; 4]>) -> Wish { Wish::Fixed { ip: ip.into(), mask: mask.into(), router: router.map(Ipv4Addr::from) } }
    const M: [u8; 4] = [255, 255, 255, 0];

    #[test]
    fn reads_orders_and_not_questions() {
        assert_eq!(read(&order(1, 2, [203, 0, 113, 5], M, [0; 4])), Some((1, fixed([203, 0, 113, 5], M, None))));
        assert_eq!(read(&order(0, 0, [0; 4], [0; 4], [0; 4])), Some((0, Wish::Automatic)));
        assert!(read(&order(2, 2, [203, 0, 113, 5], M, [0; 4])).is_none() && read(&order(0, 7, [0; 4], M, [0; 4])).is_none());
        let d = order(0, 2, [203, 0, 113, 5], M, [0; 4]);
        for n in 0..60 { assert_eq!(read(&d[..n]), None); }
    }

    #[test]
    fn only_what_can_be() {
        let other = Interface { index: 1, mac: [0; 6], ip: Some([198, 51, 100, 9].into()), mask: M.into() };
        assert!(check(&fixed([203, 0, 113, 5], M, Some([203, 0, 113, 1])), &[other]).is_ok() && check(&Wish::Automatic, &[other]).is_ok());
        for w in [
            fixed([198, 51, 100, 77], M, None), fixed([198, 51, 0, 1], [255, 255, 0, 0], None), fixed([203, 0, 113, 0], M, None), fixed([203, 0, 113, 255], M, None), fixed([224, 0, 0, 5], M, None),
            fixed([127, 0, 0, 5], M, None), fixed([0, 0, 0, 5], M, None), fixed([203, 0, 113, 5], [255, 0, 255, 0], None), fixed([203, 0, 113, 5], [0; 4], None), fixed([203, 0, 113, 5], [255; 4], None),
            fixed([203, 0, 113, 5], M, Some([203, 0, 114, 1])), fixed([203, 0, 113, 5], M, Some([203, 0, 113, 5])),
        ] { assert!(check(&w, &[other]).is_err(), "{w:?}"); }
    }

    #[test]
    fn tells_macos_the_right_service() {
        let list = "An asterisk (*) denotes that a network service is disabled.\n(1) Wi-Fi\n(Hardware Port: Wi-Fi, Device: en0)\n\n(2) USB LAN (left)\n(Hardware Port: USB LAN, Device: en7)\n\n(3) Slot\n(Hardware Port: Slot, Device: en70)\n";
        assert_eq!((service(list, "en7"), service(list, "en70"), service(list, "en8")), (Some("USB LAN (left)"), Some("Slot"), None));
        assert_eq!(arguments("X y", &fixed([203, 0, 113, 5], M, None)), ["-setmanual", "X y", "203.0.113.5", "255.255.255.0", ""]);
        assert_eq!(arguments("X y", &Wish::Automatic), ["-setdhcp", "X y"]);
    }
}
