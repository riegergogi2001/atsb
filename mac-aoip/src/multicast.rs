// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Multicast flows of ours: made and ended by a controller, sent once for any number of receivers, which find them in discovery and ask us for nothing. They stay until somebody ends
//! them, over a change of the rate and the next start too. As the SD16 firmware does it (txflow_group() there).
use crate::device::MOST as CHANNELS;
use crate::flows::{Flow, Flows, Place, BAD_FORMAT, MOST, NO_ROOM, OK, SLOTS_MOST};
use crate::wire::{r16, r32};
use std::net::{Ipv4Addr, SocketAddrV4};

/// The port of audio to a group, everywhere.
pub const PORT: u16 = 4321;

/// One of them as discovery tells it.
#[derive(Clone, PartialEq, Debug)]
pub struct Group { /** The number that the controller has chosen, from 1. */ pub id: u16, pub ip: Ipv4Addr, pub samples: usize, pub channels: Vec<u16> }

/// What a controller wants made: number and channels of each.
pub type Wish = Vec<(u16, Vec<u16>)>;

/// The channels are ours, and not all of them silence.
fn possible(id: u16, c: &[u16], ours: u16) -> bool { (1..=MOST as u16).contains(&id) && (1..=SLOTS_MOST).contains(&c.len()) && c.iter().all(|c| *c <= ours) && c.iter().any(|c| *c > 0) }

/// Reads the order to make flows (0x2201): those that can be made, and the result. `flows`: the places as they are.
pub fn read(d: &[u8], flows: &[Option<Flow>], rate: u32, ours: u16) -> (u16, Wish) {
    let (mut result, mut all) = (crate::control::UNKNOWN, Wish::new());
    for i in 0..d.get(11).copied().unwrap_or(0) as usize {
        let read = || {
            let at = r16(d, 12 + 2 * i)? as usize;
            let own = |v: u32, us: u32| v == 0 || v == us;
            // Kind 2, our rate and 24 bits or no word about them, and no target: we choose the group.
            if r16(d, at + 2)? != 2 || !own(r32(d, at + 4)?, rate) || !own(r32(d, at + 8)?, 24) || r16(d, at + 12)? != 0 { return None; }
            let n = r16(d, at + 14)? as usize;
            Some((r16(d, at)?, (0..n.min(CHANNELS + 1)).map(|k| r16(d, at + 16 + 2 * k)).collect::<Option<Vec<u16>>>()?))
        };
        let Some((id, channels)) = read() else { continue };
        result = if !possible(id, &channels, ours) { BAD_FORMAT } else if flows.get(id as usize - 1).is_some_and(Option::is_some) || all.iter().any(|w: &(u16, Vec<u16>)| w.0 == id) { NO_ROOM } else { OK };
        if result == OK { all.push((id, channels)); }
    }
    (if all.is_empty() { result } else { OK }, all)
}

fn samples(rate: u32) -> usize { if rate > 48000 { 32 } else { 16 } }

impl Flow {
    /// It goes to a group, not to one receiver.
    pub fn is_group(&self) -> bool { self.to[0].is_some_and(|t| t.ip().is_multicast()) }
}

impl Flows {
    /// Makes the flows that can be made. `mac`: our address as a unit, from which the groups are chosen, so that no other unit has the same.
    pub fn make_groups(&mut self, wish: &Wish, mac: [u8; 6], rate: u32, ours: u16) {
        for (id, channels) in wish.iter().filter(|(id, c)| possible(*id, c, ours)) {
            let k = *id as usize - 1;
            if self.places[k].is_some() { continue; }
            self.began += 1;
            // 239.255.x.y as real units have it; x never 0 or 255, where others have fixed groups. One that is made again gets another group: the cure if two units have chosen the same.
            let ip = Ipv4Addr::new(239, 255, 64 | (mac[4] & 127), mac[5].wrapping_add(self.began as u8) << 4 | k as u8);
            let to = Some(SocketAddrV4::new(ip, PORT));
            self.places[k] = Some(Place { flow: Flow { to: [to, to], samples: samples(rate), channels: channels.clone() }, cookie: self.began << 8, seen: 0, alive: false });
        }
    }

    /// Ends the flows with these numbers.
    pub fn end_groups(&mut self, ids: &[u16]) {
        for (k, p) in self.places.iter_mut().enumerate() { if ids.contains(&(k as u16 + 1)) && p.as_ref().is_some_and(|p| p.flow.is_group()) { *p = None; } }
    }

    /// Another rate, or fewer channels: the packets get another size, and flows with a channel that is no more end.
    pub fn refit_groups(&mut self, rate: u32, ours: u16) {
        for p in &mut self.places {
            let Some(f) = p.as_mut().map(|p| &mut p.flow).filter(|f| f.is_group()) else { continue };
            f.samples = samples(rate);
            if f.channels.iter().any(|c| *c > ours) { *p = None; }
        }
    }

    /// All of them.
    pub fn groups(&self) -> Vec<Group> {
        self.places.iter().enumerate().filter_map(|(k, p)| {
            let f = &p.as_ref()?.flow;
            Some(Group { id: k as u16 + 1, ip: *f.to[0].filter(|t| t.ip().is_multicast())?.ip(), samples: f.samples, channels: f.channels.clone() })
        }).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::Out;

    fn order(flows: &[(u16, u32, &[u16])]) -> Vec<u8> {
        let mut o = Out::default();
        o.zeros(10).u8(flows.len() as u8).u8(flows.len() as u8);
        let mut at = 12 + 2 * flows.len();
        for f in flows { o.u16(at as u16); at += 18 + 2 * f.2.len(); }
        for (id, rate, c) in flows {
            o.u16(*id).u16(2).u32(*rate).u32(0).u16(0).u16(c.len() as u16);
            for c in *c { o.u16(*c); }
            o.u16(0);
        }
        o.d
    }

    #[test]
    fn makes_what_can_be_made() {
        let d = order(&[(16, 0, &[1, 2]), (3, 96000, &[4])]);
        let mut f = Flows::default();
        let (r, wish) = read(&d, &f.places(), 96000, 4);
        assert_eq!((r, &wish), (OK, &vec![(16, vec![1, 2]), (3, vec![4])]));
        f.make_groups(&wish, [2, 0, 0, 0, 5, 6], 96000, 4);
        let g = f.groups();
        assert_eq!(g.iter().map(|g| (g.id, g.channels.clone(), g.samples)).collect::<Vec<_>>(), [(3, vec![4], 32), (16, vec![1, 2], 32)]);
        assert!(g.iter().all(|g| g.ip.octets()[..3] == [239, 255, 69]) && g[0].ip != g[1].ip);
        assert_eq!(read(&d, &f.places(), 96000, 4), (NO_ROOM, vec![]), "the numbers are in use");
        for (wrong, r) in [(order(&[(1, 0, &[5])]), BAD_FORMAT), (order(&[(1, 0, &[0])]), BAD_FORMAT), (order(&[(33, 0, &[1])]), BAD_FORMAT), (order(&[(1, 0, &[1; 9])]), BAD_FORMAT), (order(&[(1, 48000, &[1])]), 0x22), (order(&[]), 0x22)] {
            assert_eq!(read(&wrong, &[], 96000, 4), (r, vec![]));
        }
        for n in 0..d.len() - 2 { read(&d[..n], &[], 96000, 4); }
    }

    #[test]
    fn they_stay_until_somebody_ends_them() {
        let mut f = Flows::default();
        f.make_groups(&vec![(1, vec![1]), (2, vec![2, 16])], [2; 6], 96000, 16);
        f.tick(i64::MAX / 2);
        f.clear();
        assert_eq!(f.groups().len(), 2);
        f.refit_groups(48000, 4);
        assert_eq!(f.groups().iter().map(|g| (g.id, g.samples)).collect::<Vec<_>>(), [(1, 16)]);
        f.end_groups(&[0, 2]);
        assert_eq!(f.groups().len(), 1);
        f.end_groups(&[1]);
        assert!(f.places().iter().all(Option::is_none));
    }
}
