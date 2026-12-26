// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! While we lead the clock: the thread that sends the Syncs, four a second on every network. What counts is that a Follow_Up says when its Sync left. The system does not tell us, so the
//! time is taken in the last moment before the call, by a thread that nothing else holds up, on a socket that is ready. A Sync can only have left later than that, never sooner: to a
//! follower that is a message which waited on its way, and of those it takes the best of many. An estimate that errs to both sides would spoil that; with one an SD16 never locked.
use crate::clock::Map;
use crate::net::now;
use crate::ptp;
use crate::sender::{real_time, until};
use std::net::UdpSocket;
use std::sync::{Arc, Mutex};

/// Between two Syncs, ns.
const EVERY: i64 = 250_000_000;
/// Longest sleep: orders wait for it.
const NAP: i64 = 20_000_000;

/// What the thread is told.
#[derive(Clone, Default)]
pub struct Orders {
    /// The time that we give; None: we do not lead, and nothing is sent.
    pub map: Option<Map>,
    /// Our address as a unit, and whether we are preferred.
    pub mac: [u8; 6],
    pub preferred: bool,
    /// For each network the sockets for events and for the rest, connected to the group; None: not there now.
    pub sockets: [Option<Arc<[UdpSocket; 2]>>; 2],
}

/// The thread, seen from the others. It ends with the program.
pub struct Pulse(Arc<Mutex<Orders>>);

impl Pulse {
    /// Starts the thread, which is silent at first.
    pub fn start() -> Pulse {
        let orders = Arc::new(Mutex::new(Orders::default()));
        let theirs = orders.clone();
        std::thread::spawn(move || run(theirs));
        Pulse(orders)
    }
    /// What it does from now on.
    pub fn order(&self, o: Orders) { *self.0.lock().unwrap() = o; }
}

fn run(orders: Arc<Mutex<Orders>>) {
    real_time();
    let (mut o, mut next, mut seq) = (Orders::default(), 0, 0u16);
    loop {
        if let Ok(n) = orders.try_lock() { o = n.clone(); }
        let t = now();
        let Some(map) = o.map else {
            next = t;
            until(t + NAP);
            continue;
        };
        if next > t {
            until(next.min(t + NAP));
            continue;
        }
        next = if t - next < EVERY { next + EVERY } else { t + EVERY };
        seq = seq.wrapping_add(1);
        for s in o.sockets.iter().flatten() {
            let sync = ptp::sync(&o.mac, seq, map.there(now()), o.preferred);
            let left = now();
            // What the system does not take has not left, and a Follow_Up without its Sync says nothing.
            if s[0].send(&sync).is_ok() { let _ = s[1].send(&ptp::follow_up(&o.mac, seq, map.there(left))); }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::net::{audio, interface, listener, receive};
    use crate::ptp::{parse, Kind};
    use std::net::SocketAddrV4;
    use std::time::Duration;

    #[test]
    fn a_follow_up_never_says_later_than_the_sync_came_and_the_best_are_even() {
        let l = interface("lo0").unwrap().index;
        let (events, general, p) = (listener(0).unwrap(), listener(0).unwrap(), Pulse::start());
        let to = |s: &UdpSocket| audio(l, Some(SocketAddrV4::new([127, 0, 0, 1].into(), s.local_addr().unwrap().port()))).unwrap();
        let o = Orders { map: Some(Map { at: now(), there: 5_000_000_000, speed: 1.0 }), mac: [2; 6], preferred: true, sockets: [Some(Arc::new([to(&events), to(&general)])), None] };
        p.order(o.clone());
        std::thread::sleep(Duration::from_millis(2600));
        p.order(Orders { map: None, ..o.clone() });
        std::thread::sleep(Duration::from_millis(60));
        let read = |s: &UdpSocket| {
            let (mut d, mut all) = ([0; 300], vec![]);
            while let Some(g) = receive(s, &mut d) { all.push((g.at, parse(&d[..g.len], &[0; 6]).unwrap())); }
            all
        };
        let (syncs, ups) = (read(&events), read(&general));
        assert!((10..=12).contains(&syncs.len()) && syncs.len() == ups.len());
        let map = o.map.unwrap();
        let mut way: Vec<i64> = syncs.iter().zip(&ups).map(|((at, s), (_, u))| {
            assert_eq!((s.kind, u.kind, s.seq, s.rank[0]), (Kind::Sync, Kind::FollowUp, u.seq, 0));
            map.there(*at) - u.ns
        }).collect();
        way.sort();
        println!("from the time in the Follow_Up to the arrival, us: {:?}", way.iter().map(|w| w / 1000).collect::<Vec<_>>());
        assert!(way[0] >= 0, "a Sync cannot come before it left");
        assert!(way[2] - way[0] < 10_000, "the best three within 10 us");
        std::thread::sleep(Duration::from_millis(600));
        assert!(read(&events).is_empty(), "who does not lead is silent");
    }
}
