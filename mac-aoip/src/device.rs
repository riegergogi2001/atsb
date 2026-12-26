// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! What we are on the audio network, in one place: discovery, the answers to a controller and the records must all say the same, or a controller lists us and drops us again.

/// The most channels that we can have in each direction. Any number from 1 on can be chosen, for each direction by itself.
pub const MOST: usize = 64;
/// Longest name, without its final zero.
pub const NAME_MOST: usize = 31;
/// Maker and model in the records, 8 characters at most each.
pub const MAKER: &str = "ATSB";
pub const MODEL: &str = "ATSB-MAC";
pub const RATES: [u32; 2] = [48000, 96000];
/// What a receiver should allow for us, ns. The SD16 firmware can give 224 samples at most, 2.3 ms at 96 kHz.
pub const LATENCY_NS: u32 = 2_000_000;

/// Our UDP ports. The usual ones (4440, 4455, 8800, 8700) belong to Dante Virtual Soundcard on the same Mac; every one of ours is announced.
pub mod ports {
    /// Requests about channels.
    pub const ARC: u16 = 24440;
    /// Requests for audio.
    pub const FLOW: u16 = 24456;
    /// Who we are.
    pub const CMC: u16 = 24800;
    /// Requests for records.
    pub const INFO: u16 = 24700;
}

use crate::multicast::Group;

#[derive(Clone, Debug, PartialEq)]
pub struct Device {
    pub name: String,
    /// Our address as a unit, for each network. Not that of the interface: Dante Virtual Soundcard answers for that one.
    pub mac: [[u8; 6]; 2],
    pub rate: u32,
    /// Channels in each direction, and whether we transmit and receive at all: one of them may be off, then a controller sees none of its channels.
    pub channels_out: u16,
    pub channels_in: u16,
    pub transmits: bool,
    pub receives: bool,
    /// Latency that a controller has set, ns.
    pub latency_ns: u32,
    /// We are on two networks, or were: a cable that is out changes nothing that we say.
    pub two_networks: bool,
    /// We know the time of the leader, or did, so whoever asks for audio gets it at once. Until then channels are not shown: a receiver that waits 3 s in vain for audio over two
    /// networks (the SD16 firmware) asks for one only from then on.
    pub sounds: bool,
    /// Our multicast flows, which receivers find in discovery.
    pub groups: Vec<Group>,
    /// Added to every port of ours, for tests beside a running unit; 0 otherwise.
    pub ports_moved: u16,
}

impl Device {
    /// `interface`: Ethernet address of network A.
    pub fn new(name: &str, interface: [u8; 6], rate: u32) -> Option<Device> {
        if !good_name(name) || !RATES.contains(&rate) { return None; }
        let mut a = interface;
        a[0] = if a[0] & 2 == 0 { a[0] | 2 } else { a[0] ^ 4 };      // "given locally", and never that of the interface
        let mut b = a;
        b[5] = b[5].wrapping_add(1);
        Some(Device { name: name.into(), mac: [a, b], rate, channels_out: 4, channels_in: 4, transmits: true, receives: true, latency_ns: 5_000_000, two_networks: false, sounds: false, groups: vec![], ports_moved: 0 })
    }
    /// Channels that we send.
    pub fn outs(&self) -> u16 { if self.transmits { self.channels_out } else { 0 } }
    /// Channels that we receive.
    pub fn ins(&self) -> u16 { if self.receives { self.channels_in } else { 0 } }
    /// The address of the interface that new() was given, but for the bit that says who gave it.
    pub fn interface(&self) -> [u8; 6] { std::array::from_fn(|i| if i == 0 { self.mac[0][0] & !2 } else { self.mac[0][i] }) }
    /// The address as EUI-64, with FF FE in its middle.
    pub fn id(&self) -> [u8; 8] {
        let m = self.mac[0];
        [m[0], m[1], m[2], 0xff, 0xfe, m[3], m[4], m[5]]
    }
}

/// So many channels a direction can have.
pub fn good_channels(n: u16) -> bool { (1..=MOST as u16).contains(&n) }

/// A name that discovery can carry: letters, digits, and - but not at the ends.
pub fn good_name(s: &str) -> bool {
    (1..=NAME_MOST).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-') && !s.starts_with('-') && !s.ends_with('-')
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn has_addresses_of_its_own() {
        let d = Device::new("ATSB-MAC", [0, 0x1d, 0xc1, 1, 2, 0xff], 96000).unwrap();
        assert_eq!(d.mac, [[2, 0x1d, 0xc1, 1, 2, 0xff], [2, 0x1d, 0xc1, 1, 2, 0]]);
        assert_eq!(d.id(), [2, 0x1d, 0xc1, 0xff, 0xfe, 1, 2, 0xff]);
        assert_ne!(Device::new("x", [2, 0, 0, 0, 0, 1], 48000).unwrap().mac[0], [2, 0, 0, 0, 0, 1], "also when that of the interface is a local one");
    }

    #[test]
    fn refuses_names_and_rates_that_cannot_be() {
        let m = [0; 6];
        for n in ["", "-a", "a-", "a b", "a.b", "é", "a@b", &"x".repeat(32)] { assert!(Device::new(n, m, 96000).is_none(), "{n}"); }
        assert!(Device::new(&"x".repeat(31), m, 96000).is_some());
        assert!(Device::new("a", m, 44100).is_none());
    }
}
