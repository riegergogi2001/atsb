// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Our inputs: what each is subscribed to, and the flows that bring it, from the search for the sender to the signs of life. The steps follow rx.c and rx_flow.c of the SD16 firmware,
//! which has done all of this with real senders. No sockets here: whoever calls sends what tick() returns and says what has arrived.
//!
//! All inputs with the same sender share a flow, a place of which there is one per input. It is asked for on both networks if the sender can do that and we are on both.
use crate::device::MOST;
use crate::search::{self, Found, Record};
use crate::wire::{r16, Out};
use std::net::{Ipv4Addr, SocketAddrV4};

/// Places for flows: every input may have another sender.
pub const PLACES: usize = 32;
/// Where senders take requests if their record says nothing else.
pub const FLOW_PORT: u16 = 4455;
/// Channels in a flow that we ask for: more no real receiver does.
const SLOTS: usize = 8;
const S: i64 = 1_000_000_000;
/// Channels patched together are asked for together.
const GATHER: i64 = S / 5;
const ANSWER: i64 = S;
const ALIVE: i64 = S / 4;
/// Without audio for so long a flow has ended.
const SILENT: i64 = 3 * S;
/// Without audio over A for so long the sender is spoken to over B.
const AWAY: i64 = S;
/// While only one of two networks brings audio the request for both is said again so often: the sender may have been asked when one was away, or had begun slowly. What plays stays.
const AGAIN: i64 = 3 * S;
/// Audio came within this time: a network brings it.
const LATELY: i64 = 3 * S / 10;
const TRIES: u32 = 3;

/// Why an input has no audio, as a controller reads it.
pub mod why {
    pub const NOT_FOUND: u16 = 1;
    pub const IN_PROGRESS: u16 = 8;
    pub const NO_CONNECTION: u16 = 0x0f;
    pub const FORMAT: u16 = 0x10;
    pub const NO_ROOM_HERE: u16 = 0x12;
    pub const NO_ROOM_THERE: u16 = 0x14;
    pub const REFUSED: u16 = 0x15;
}

/// What is to be sent.
#[derive(Clone, PartialEq, Debug)]
pub enum Act {
    /// To the group of discovery, on every network.
    Question(Vec<u8>),
    /// To a sender over a network, from the port for our requests.
    Request { side: usize, to: SocketAddrV4, d: Vec<u8> },
    /// A sign of life over a network, from the port of the audio of a place, to where the audio comes from.
    Alive { place: usize, side: usize },
}

/// What tick() has to know about us. `ports`: where the audio of each place is to go.
pub struct Us<'a> { pub name: &'a str, pub rate: u32, pub ip: [Option<Ipv4Addr>; 2], pub ports: [u16; PLACES], pub locked: bool }

/// A flow as the thread that receives has to know it.
#[derive(Clone, PartialEq, Debug)]
pub struct Route { pub life: u32, pub slots: usize, pub groups: Option<([Option<Ipv4Addr>; 2], u16)>, /** Slot of each input. */ pub inputs: [Option<usize>; MOST] }

/// One input as a controller sees it.
#[derive(Clone, PartialEq, Debug)]
pub struct View { pub channel: String, pub unit: String, /** 0: audio comes. */ pub why: u16, /** Over A is 1, over B 2. */ pub ways: u8, pub two: bool, pub multicast: bool }

pub struct Inputs {
    subs: [Option<Sub>; MOST],
    places: [Option<Rx>; PLACES],
    /// Flows that nobody needs any more, until their senders have said so too.
    ends: Vec<End>,
    /// Our address on each network, or the last one: while a cable is out the sender is to keep it.
    own: [Option<Ipv4Addr>; 2],
    number: u16,
    lives: u32,
    changes: u32,
}

impl Default for Inputs {
    fn default() -> Self { Inputs { subs: [const { None }; MOST], places: Default::default(), ends: vec![], own: [None; 2], number: 0, lives: 0, changes: 0 } }
}

/// What one input is subscribed to.
struct Sub {
    channel: String,
    unit: String,
    why: u16,
    /// The search: when the next question is due, and how many there were.
    next: i64,
    tries: u32,
    /// The bundle that has the channel, and our place in it; that it is none that we can take.
    bundle: Option<(String, u16)>,
    unicast: bool,
    /// Place and slot of its audio, and whether that slot has our channel already.
    flow: Option<(usize, usize)>,
    ready: bool,
}

#[derive(PartialEq, Clone, Copy)]
enum Stage { New, Asked, On }

/// A flow to us.
struct Rx {
    life: u32,
    unit: String,
    /// Of the sender on each network, as far as we know it.
    ip: [Option<Ipv4Addr>; 2],
    port: u16,
    groups: Option<([Option<Ipv4Addr>; 2], u16)>,
    /// Channel of the sender in each slot, 0: none.
    ids: Vec<u16>,
    samples: u16,
    /// The sender can send over two networks, and has not refused to.
    two: bool,
    stage: Stage,
    next: i64,
    tries: u32,
    number: u16,
    handle: Option<[u8; 6]>,
    /// `ids` differs from what the sender has; the number of the request that says so.
    changed: bool,
    asked_change: Option<u16>,
    heard: [i64; 2],
    began: i64,
    again: i64,
    ways: u8,
}

struct End { to: SocketAddrV4, side: usize, handle: [u8; 6], number: u16, tries: u32, next: i64 }

fn message(number: u16, op: u16, content: &[u8]) -> Vec<u8> {
    let mut o = Out::default();
    o.u16(0x1102).u16(10 + content.len() as u16).u16(number).u16(op).u16(0).bytes(content);
    o.d
}

impl Rx {
    /// The network over which the sender is spoken to: A, or B once A is silent.
    fn side(&self, now: i64) -> usize {
        match self.ip {
            [None, _] => 1,
            [_, None] => 0,
            _ => (now - self.heard[0] > AWAY && now - self.heard[1] <= AWAY) as usize,
        }
    }
    fn heard(&self) -> i64 { self.heard[0].max(self.heard[1]) }

    /// The request for audio, over both networks if `two`. The name of a flow is "1_0" and on.
    fn start(&self, place: usize, us: &Us, own: [Option<Ipv4Addr>; 2], two: bool, side: usize) -> Vec<u8> {
        let to: Vec<Ipv4Addr> = if two { own.into_iter().flatten().collect() } else { own[side].into_iter().collect() };
        let (n, nets) = (self.ids.len(), to.len());
        let block = 26 + 2 * (nets + n);
        let name = block + 20;
        let flow = name + us.name.len() + 1;
        let first = (flow + 4).next_multiple_of(8);
        let mut o = Out::default();
        o.u16(0x1102).zeros(4).u16(0x0100).u16(0).u16(name as u16).u32(us.rate).u32(24).u16(nets as u16).u16(n as u16);
        for i in 0..nets { o.u16((first + 8 * i) as u16); }
        for c in &self.ids { o.u16(*c); }
        o.u16(block as u16).bytes(&[0x0a, 0, 0, 2]).u16(self.samples).u16(flow as u16).zeros(12);
        o.text(us.name);
        o.text(&format!("{}_0", place + 1));
        o.zeros(first - flow - 4);
        for ip in to { o.u16(0x0802).u16(us.ports[place]).bytes(&ip.octets()); }
        o.at16(2, o.d.len() as u16);
        o.at16(4, self.number);
        o.d
    }
}

impl Inputs {
    /// Input `i` gets `channel` of `unit` from now on; None: nothing.
    pub fn set(&mut self, i: usize, to: Option<(&str, &str)>, now: i64) {
        let same = self.subs[i].as_ref().is_some_and(|s| to.is_some_and(|(c, u)| s.channel == c && s.unit == u && s.why == 0));
        if same || (to.is_none() && self.subs[i].is_none()) { return; }
        self.leave(i, now);
        self.subs[i] = to.map(|(c, u)| Sub { channel: c.into(), unit: u.into(), why: why::NOT_FOUND, next: now, tries: 0, bundle: None, unicast: false, flow: None, ready: false });
        self.changes += 1;
    }

    /// Input `i` needs its flow no longer; if it was the last one the sender is told.
    fn leave(&mut self, i: usize, now: i64) {
        let Some((place, _)) = self.subs[i].as_mut().and_then(|s| s.flow.take()) else { return };
        if self.subs.iter().flatten().any(|s| s.flow.is_some_and(|f| f.0 == place)) { return; }
        let Some(p) = self.places[place].take() else { return };
        let side = p.side(now);
        if let (Some(handle), Some(ip)) = (p.handle, p.ip[side]) { self.ends.push(End { to: SocketAddrV4::new(ip, p.port), side, handle, number: 0, tries: 0, next: now }); }
    }

    /// The flow in `place` ends: its inputs search again, at once if `reason` is none.
    fn end(&mut self, place: usize, reason: Option<u16>, now: i64) {
        for i in 0..self.subs.len() {
            if self.subs[i].as_ref().and_then(|s| s.flow).is_none_or(|f| f.0 != place) { continue; }
            self.leave(i, now);
            let Some(s) = &mut self.subs[i] else { continue };
            (s.why, s.ready, s.bundle, s.tries) = (reason.unwrap_or(why::NOT_FOUND), false, None, if s.why == 0 { 0 } else { s.tries });
            s.next = if reason.is_some() { now + (S << s.tries.min(4)) } else { now };
        }
        self.changes += 1;
    }
    /// A response in discovery that came from `from` over network `side`.
    pub fn hear(&mut self, d: &[u8], from: Ipv4Addr, side: usize, now: i64, us: &Us) {
        for i in 0..self.subs.len() {
            let Some(s) = &self.subs[i] else { continue };
            if let Some((place, _)) = s.flow {
                // Where the sender is on a network that we did not know it on.
                let Some(p) = self.places[place].as_mut().filter(|p| p.ip[side].is_none()) else { continue };
                if let Found::Here(_) = search::read(d, &s.channel, &s.unit, false) { p.ip[side] = Some(from); }
                continue;
            }
            // B is searched only while there is no A.
            if side == 1 && us.ip[0].is_some() { continue; }
            let (name, bundle) = s.bundle.as_ref().map_or((&s.channel, false), |b| (&b.0, true));
            if let Found::Here(r) = search::read(d, name, &s.unit, bundle) { self.found(i, r, from, side, now, us); }
        }
    }

    /// The record that input `i` has waited for.
    fn found(&mut self, i: usize, r: Record, from: Ipv4Addr, side: usize, now: i64, us: &Us) {
        let Some(s) = &mut self.subs[i] else { return };
        let bad = r.rate != us.rate || !r.bits24 || r.slots == 0;
        let (id, groups) = match &s.bundle {
            Some((_, place)) => {
                if bad || r.groups[0].is_none() || *place > r.slots || r.slots > 8 {
                    (s.bundle, s.unicast, s.next) = (None, true, now + S);         // nobody repeats a record within a second
                    return;
                }
                (*place, Some(([r.groups[0], r.groups[1].or(r.groups[0])], r.port)))
            }
            None => {
                if bad || r.id == 0 {
                    if s.why != why::FORMAT { self.changes += 1; }
                    (s.why, s.next) = (why::FORMAT, now + (S << s.tries.min(4)));
                    return;
                }
                if let Some(b) = r.bundle.filter(|_| !s.unicast) {
                    (s.bundle, s.next) = (Some(b), now);
                    return;
                }
                (r.id, None)
            }
        };
        let unit = s.unit.to_lowercase();
        let users: Vec<(usize, usize)> = self.subs.iter().flatten().filter_map(|s| s.flow).collect();
        // The slot that has the channel, else one that nobody listens to.
        let slot = |place: usize, p: &Rx| {
            if p.unit != unit || p.port != r.port || p.groups != groups { return None; }
            if groups.is_some() { return Some(id as usize - 1); }
            p.ids.iter().position(|x| *x == id).or_else(|| (0..p.ids.len()).find(|k| !users.contains(&(place, *k))))
        };
        let there = self.places.iter().enumerate().find_map(|(k, p)| Some((k, slot(k, p.as_ref()?)?)));
        let Some((place, slot)) = there.or_else(|| self.places.iter().position(Option::is_none).map(|k| (k, if groups.is_some() { id as usize - 1 } else { 0 }))) else {
            if let Some(s) = &mut self.subs[i] { (s.why, s.next) = (why::NO_ROOM_HERE, now + 16 * S); }
            return;
        };
        let p = self.places[place].get_or_insert_with(|| {
            self.lives += 1;
            let slots = if groups.is_some() { r.slots as usize } else { (r.slots as usize).min(SLOTS) };
            // As the SD16 firmware does: 16 samples, 32 above 48 kHz, or more if the sender likes no less.
            let samples = r.samples.clamp(if us.rate > 48000 { 32 } else { 16 }, 64);
            let mut ip = [None; 2];
            ip[side] = Some(from);
            Rx {
                life: self.lives, unit, ip, port: r.port, groups, ids: vec![0; slots], samples, two: r.two, stage: if groups.is_some() { Stage::On } else { Stage::New }, next: now + GATHER, tries: 0,
                number: 0, handle: None, changed: false, asked_change: None, heard: [i64::MIN / 2; 2], began: now, again: now + AGAIN, ways: 0,
            }
        });
        if groups.is_none() && p.ids[slot] != id {
            p.ids[slot] = id;
            if p.stage != Stage::New { (p.changed, p.asked_change, p.tries, p.next) = (true, None, 0, now + GATHER); }
        }
        let ready = !p.changed;
        if let Some(s) = &mut self.subs[i] { (s.flow, s.ready, s.why) = (Some((place, slot)), ready, why::IN_PROGRESS); }
        self.changes += 1;
    }
    /// The name of the unit with this address, if one that sends to us has it.
    pub fn unit_at(&self, ip: Ipv4Addr) -> Option<String> {
        let place = self.places.iter().position(|p| p.as_ref().is_some_and(|p| p.ip.contains(&Some(ip))))?;
        // As the controller has written it: the place has it in small letters, to compare.
        self.subs.iter().flatten().find(|s| s.flow.is_some_and(|f| f.0 == place)).map(|s| s.unit.clone())
    }
    /// The answer to a request of ours.
    pub fn reply(&mut self, d: &[u8], now: i64) {
        let (Some(number), Some(op), Some(result)) = (r16(d, 4), r16(d, 6), r16(d, 8)) else { return };
        if result == 0 { return; }
        if op == 0x0101 { self.ends.retain(|e| e.number != number); }
        // With the highest bit: done, but for some of the channels.
        let good = result == 1 || result & 0x8000 != 0;
        let Some(place) = self.places.iter().position(|p| p.as_ref().is_some_and(|p| (p.number == number && op == 0x0100) || (p.asked_change == Some(number) && op == 0x0102))) else { return };
        let Some(p) = &mut self.places[place] else { return };
        if op == 0x0102 {
            if !good { return self.end(place, None, now); }        // it cannot change a flow: a new one for all
            (p.changed, p.asked_change, p.tries) = (false, None, 0);
            for s in self.subs.iter_mut().flatten().filter(|s| s.flow.is_some_and(|f| f.0 == place)) { s.ready = true; }
        } else if good {
            if let Some(h) = d.get(10..16).and_then(|h| h.try_into().ok()) { p.handle = Some(h); }
            if p.stage == Stage::Asked { (p.stage, p.next, p.began, p.tries) = (Stage::On, now, now, 0); }
        } else if p.two {
            // Two networks are not to its taste: one, at once. What plays goes on.
            p.two = false;
            if p.stage == Stage::Asked { (p.stage, p.next) = (Stage::New, now); }
        } else if p.stage == Stage::Asked {
            self.end(place, Some(if result == 0x0315 { why::NO_ROOM_THERE } else { why::REFUSED }), now);
        }
    }
    /// `packets` have come for a place since the last call, the last of them from `from`.
    pub fn arrived(&mut self, place: usize, side: usize, packets: u32, from: Ipv4Addr, now: i64) {
        let Some(p) = self.places[place].as_mut().filter(|_| packets > 0) else { return };
        p.heard[side] = now;
        if p.groups.is_none() { p.ip[side] = Some(from); }
        // Then only the answer was lost.
        if p.stage == Stage::Asked { (p.stage, p.next, p.began, p.tries) = (Stage::On, now, now, 0); }
    }
    pub fn tick(&mut self, now: i64, us: &Us) -> Vec<Act> {
        let mut acts = vec![];
        for (own, ip) in self.own.iter_mut().zip(us.ip) { *own = ip.or(*own); }
        for s in self.subs.iter_mut().flatten().filter(|s| s.flow.is_none() && now >= s.next) {
            if let Some((b, _)) = s.bundle.as_ref().filter(|_| now < s.next + S / 100) {
                acts.push(Act::Question(search::question(b, &s.unit, true)));
                s.next = now + S;
                continue;
            }
            s.bundle = None;
            if s.tries >= 2 && s.why != why::NOT_FOUND && s.why != why::FORMAT { (s.why, self.changes) = (why::NOT_FOUND, self.changes + 1); }
            s.next = now + (S << s.tries.min(4));
            s.tries += 1;
            acts.push(Act::Question(search::question(&s.channel, &s.unit, false)));
        }
        for e in self.ends.iter_mut().filter(|e| now >= e.next) {
            self.number = self.number.wrapping_add(1);
            (e.number, e.next, e.tries) = (self.number, now + ANSWER, e.tries + 1);
            if e.tries <= TRIES { acts.push(Act::Request { side: e.side, to: e.to, d: message(e.number, 0x0101, &e.handle) }); }
        }
        self.ends.retain(|e| e.tries <= TRIES);
        for place in 0..PLACES { self.step(place, now, us, &mut acts); }
        acts
    }

    /// The next step of a flow. Without the time of the network nothing is asked for and nothing judged.
    fn step(&mut self, place: usize, now: i64, us: &Us, acts: &mut Vec<Act>) {
        let own = self.own;
        let Some(p) = &mut self.places[place] else { return };
        let ways = (now - p.heard[0] <= LATELY) as u8 | ((now - p.heard[1] <= LATELY) as u8) << 1;
        if ways != p.ways { (p.ways, self.changes) = (ways, self.changes + 1); }
        if ways != 0 && p.stage == Stage::On {
            for s in self.subs.iter_mut().flatten().filter(|s| s.ready && s.why != 0 && s.flow.is_some_and(|f| f.0 == place)) { (s.why, s.tries, self.changes) = (0, 0, self.changes + 1); }
        }
        if !us.locked { p.began = now; }
        if p.stage == Stage::On && now - p.heard().max(p.began) > SILENT { return self.end(place, Some(why::NO_CONNECTION), now); }
        if p.groups.is_some() || !us.locked { return; }
        let side = p.side(now);
        let two = p.two && own[0].is_some() && own[1].is_some();
        let Some(ip) = p.ip[side] else { return };
        let to = SocketAddrV4::new(ip, p.port);
        if p.stage != Stage::On {
            if now < p.next { return; }
            if p.tries == TRIES { return self.end(place, Some(why::NO_CONNECTION), now); }
            self.number = self.number.wrapping_add(1);
            (p.stage, p.tries, p.number, p.next) = (Stage::Asked, p.tries + 1, self.number, now + ANSWER);
            // The last time as if there was one network: perhaps the sender does not understand two, and says nothing.
            let two = two && p.tries < TRIES;
            return acts.push(Act::Request { side, to, d: p.start(place, us, own, two, side) });
        }
        if two && ways != 3 && now >= p.again {
            p.again = now + AGAIN;
            if p.ip[0].is_none() { if let Some(s) = self.subs.iter().flatten().find(|s| s.flow.is_some_and(|f| f.0 == place)) { acts.push(Act::Question(search::question(&s.channel, &s.unit, false))); } }
            self.number = self.number.wrapping_add(1);
            p.number = self.number;
            acts.push(Act::Request { side, to, d: p.start(place, us, own, true, side) });
        }
        if now < p.next { return; }
        p.next = now + ALIVE;
        acts.push(Act::Alive { place, side });
        if p.changed {
            let Some(handle) = p.handle.filter(|_| p.tries < TRIES) else { return self.end(place, None, now) };
            self.number = self.number.wrapping_add(1);
            (p.asked_change, p.tries) = (Some(self.number), p.tries + 1);
            let mut o = Out::default();
            o.bytes(&handle).u16(p.ids.len() as u16);
            for c in &p.ids { o.u16(*c); }
            acts.push(Act::Request { side, to, d: message(self.number, 0x0102, &o.d) });
        }
    }
    /// All flows end and are searched for again: another rate, or another time.
    pub fn restart(&mut self, now: i64) {
        for place in 0..PLACES { self.end(place, None, now); }
        for s in self.subs.iter_mut().flatten() { (s.next, s.tries, s.unicast) = (now, 0, false); }
    }
    pub fn routes(&self) -> [Option<Route>; PLACES] {
        std::array::from_fn(|place| {
            let p = self.places[place].as_ref()?;
            let slot = |s: &Option<Sub>| s.as_ref().filter(|s| s.ready).and_then(|s| s.flow).filter(|f| f.0 == place).map(|f| f.1);
            // On the second network a stranger may use the same group: only for a sender that is there.
            let groups = p.groups.map(|([a, b], port)| ([a, b.filter(|_| p.two)], port));
            Some(Route { life: p.life, slots: p.ids.len(), groups, inputs: std::array::from_fn(|i| slot(&self.subs[i])) })
        })
    }
    pub fn view(&self, i: usize) -> Option<View> {
        let s = self.subs.get(i)?.as_ref()?;
        let p = s.flow.and_then(|f| self.places[f.0].as_ref());
        Some(View { channel: s.channel.clone(), unit: s.unit.clone(), why: s.why, ways: p.map_or(0, |p| p.ways), two: p.is_some_and(|p| p.two), multicast: p.is_some_and(|p| p.groups.is_some()) })
    }
    /// Counts what a controller wants to know about.
    pub fn changes(&self) -> u32 { self.changes }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{device::Device, discovery, flows::Flows, wire::r32};

    const OURS: [Ipv4Addr; 2] = [Ipv4Addr::new(10, 0, 0, 5), Ipv4Addr::new(10, 1, 0, 5)];
    const THEIRS: [Ipv4Addr; 2] = [Ipv4Addr::new(10, 0, 0, 9), Ipv4Addr::new(10, 1, 0, 9)];
    const PORTS: [u16; PLACES] = {
        let mut p = [40000; PLACES];
        let mut k = 0;
        while k < PLACES { p[k] += k as u16; k += 1; }
        p
    };

    /// Us, and the real sending side of this program at the other end of two cables.
    struct World { i: Inputs, them: Flows, device: Device, now: i64, cable: [bool; 2], mute: bool, requests: Vec<Vec<u8>> }
    impl World {
        fn new(two: bool) -> World {
            let device = Device { sounds: true, two_networks: two, ..Device::new("Desk", [0; 6], 96000).unwrap() };
            World { i: Inputs::default(), them: Flows::default(), device, now: 0, cable: [true; 2], mute: false, requests: vec![] }
        }
        /// `ms` go by, 10 at a time. Returns the ways of input 1 over that time, all of them that there were.
        fn run(&mut self, ms: i64) -> Vec<u8> {
            let mut ways = vec![];
            for _ in 0..ms / 10 {
                self.now += 10_000_000;
                let us = Us { name: "Mac", rate: 96000, ip: [0, 1].map(|s| self.cable[s].then_some(OURS[s])), ports: PORTS, locked: true };
                for a in self.i.tick(self.now, &us) {
                    match a {
                        Act::Question(q) => for d in discovery::answers(&q, &self.device, THEIRS[0].octets()) {
                            let side = if self.cable[0] { 0 } else { 1 };
                            if self.cable[side] { self.i.hear(&d, THEIRS[side], side, self.now, &us); }
                        },
                        Act::Request { side, to, d } => {
                            assert_eq!((*to.ip(), to.port()), (THEIRS[side], 24456));
                            if !self.cable[side] || self.mute { continue; }
                            self.requests.push(d.clone());
                            if let Some(a) = self.them.request(&d, side, OURS[side], self.now, (96000, 4)) { self.i.reply(&a, self.now); }
                        }
                        Act::Alive { place, side } => if self.cable[side] { self.them.alive(side, SocketAddrV4::new(OURS[side], PORTS[place]), self.now); },
                    }
                }
                self.them.tick(self.now);
                for f in self.them.places().iter().flatten() {
                    for side in 0..2 {
                        let Some(to) = f.to[side].filter(|_| self.cable[side]) else { continue };
                        self.i.arrived(PORTS.iter().position(|p| *p == to.port()).unwrap(), side, 60, THEIRS[side], self.now);
                    }
                }
                ways.push(self.i.view(0).map_or(99, |v| if v.why == 0 { v.ways } else { 0 }));
            }
            ways.dedup();
            ways
        }
        fn flows(&self) -> Vec<Vec<u16>> { self.them.places().into_iter().flatten().map(|f| f.channels).collect() }
    }

    #[test]
    fn channels_of_one_sender_come_in_one_flow_over_both_networks() {
        let mut w = World::new(true);
        w.i.set(0, Some(("02", "Desk")), 0);
        w.i.set(3, Some(("04", "desk")), 0);
        w.run(1000);
        assert_eq!(w.flows().len(), 1);
        assert_eq!(w.them.places()[0].as_ref().unwrap().to.map(|t| t.is_some()), [true; 2]);
        let r = w.i.routes()[0].clone().unwrap();
        for (i, ch) in [(0, 2), (3, 4)] { assert_eq!(w.flows()[0][r.inputs[i].unwrap()], ch); }
        assert_eq!((r.inputs[1], r.slots), (None, w.flows()[0].len()));
        let v = w.i.view(0).unwrap();
        assert_eq!((v.why, v.ways, v.two, v.unit.as_str()), (0, 3, true, "Desk"));
        assert_eq!(w.i.view(1), None);
        assert_eq!((w.i.unit_at(THEIRS[1]), w.i.unit_at(OURS[0])), (Some("Desk".into()), None), "as it was written");
    }

    #[test]
    fn either_cable_may_go() {
        let mut w = World::new(true);
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(1000);
        let life = w.i.routes()[0].clone().unwrap().life;
        for (side, left) in [(0, 2), (1, 1), (0, 2)] {
            w.cable[side] = false;
            let ways = w.run(60_000);
            assert!(ways.ends_with(&[left]) && !ways.contains(&0), "{side}: {ways:?}");
            w.cable[side] = true;
            assert!(w.run(3000).ends_with(&[3]));
        }
        assert_eq!((w.i.routes()[0].clone().unwrap().life, w.flows().len()), (life, 1), "the same flow all the time");
    }

    #[test]
    fn a_change_keeps_the_flow_and_an_end_ends_it() {
        let mut w = World::new(true);
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(1000);
        w.i.set(1, Some(("03", "Desk")), w.now);
        assert_eq!(w.run(2000), [3], "input 1 does not notice");
        let r = w.i.routes()[0].clone().unwrap();
        assert_eq!((w.flows().len(), w.flows()[0][r.inputs[1].unwrap()], w.i.view(1).unwrap().why), (1, 3, 0));
        w.i.set(0, None, w.now);
        w.run(1000);
        assert_eq!((w.flows().len(), w.i.view(1).unwrap().why), (1, 0));
        w.i.set(1, None, w.now);
        w.run(1000);
        assert!(w.flows().is_empty() && w.i.routes().iter().all(|r| r.is_none()));
    }

    #[test]
    fn a_sender_that_restarts_is_found_again_on_both_networks() {
        let mut w = World::new(true);
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(1000);
        (w.device.sounds, w.mute, w.them) = (false, true, Flows::default());
        for d in discovery::goodbye(&Device { sounds: true, ..w.device.clone() }, [0; 4]) {
            w.i.hear(&d, THEIRS[0], 0, w.now, &Us { name: "Mac", rate: 96000, ip: OURS.map(Some), ports: PORTS, locked: true });
        }
        w.run(20_000);
        assert_eq!(w.i.view(0).unwrap().why, why::NOT_FOUND);
        (w.device.sounds, w.mute) = (true, false);
        assert!(w.run(20_000).ends_with(&[3]));
    }

    #[test]
    fn a_sender_that_is_slow_does_not_lose_its_second_network_for_good() {
        let mut w = World::new(true);
        w.mute = true;
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(10_000);
        assert_ne!(w.i.view(0).unwrap().why, 0);
        w.mute = false;
        assert!(w.run(40_000).ends_with(&[3]));
    }

    #[test]
    fn a_sender_with_one_network_is_asked_for_one() {
        let mut w = World::new(false);
        w.i.set(0, Some(("01", "Desk")), 0);
        assert!(w.run(1000).ends_with(&[1]));
        assert_eq!((r16(&w.requests[0], 20), w.i.view(0).unwrap().two), (Some(1), false));
    }

    #[test]
    fn a_sender_at_another_rate_is_said() {
        let mut w = World::new(true);
        w.device.rate = 48000;
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(3000);
        assert_eq!(w.i.view(0).unwrap().why, why::FORMAT);
    }

    /// Byte for byte what an SD16 has sent to this program on 2026-12-26, but for number, names and addresses.
    #[test]
    fn asks_as_the_sd16_does() {
        let mut w = World::new(true);
        w.i.set(0, Some(("01", "Desk")), 0);
        w.run(1000);
        let d = &w.requests[0];
        assert_eq!((r16(d, 0), r16(d, 2), r16(d, 6), r32(d, 12), r32(d, 16)), (Some(0x1102), Some(d.len() as u16), Some(0x0100), Some(96000), Some(24)));
        assert_eq!(d[20..24], [0, 2, 0, 4]);
        assert_eq!(d[28..36], [0, 1, 0, 0, 0, 0, 0, 0]);
        assert_eq!(d[36..44], [0, 38, 0x0a, 0, 0, 2, 0, 32]);
        let name = r16(d, 10).unwrap() as usize;
        assert_eq!((name, &d[name..name + 8]), (58, &b"Mac\x001_0\0"[..]));
        assert_eq!(r16(d, 44), Some(62));
        for (i, ip) in OURS.iter().enumerate() {
            let at = r16(d, 24 + 2 * i).unwrap() as usize;
            assert_eq!((at % 8, &d[at..at + 4], &d[at + 4..at + 8]), (0, &[8, 2, 0x9c, 0x40][..], &ip.octets()[..]));
        }
    }

    #[test]
    fn damaged_replies_and_records_do_no_harm() {
        let (mut w, mut seed) = (World::new(true), 3u64);
        for i in 0..4 { w.i.set(i, Some((["01", "02", "03", "04"][i], "Desk")), 0); }
        let us = Us { name: "Mac", rate: 96000, ip: OURS.map(Some), ports: PORTS, locked: true };
        for _ in 0..20_000 {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let mut d = discovery::everything(&w.device, [0; 4])[seed as usize % 9].clone();
            let at = (seed >> 33) as usize % d.len();
            d[at] = (seed >> 50) as u8;
            w.i.hear(&d, THEIRS[0], 0, w.now, &us);
            d.truncate((seed >> 40) as usize % 30);
            w.i.reply(&d, w.now);
            w.now += S / 50;
            w.i.tick(w.now, &us);
        }
    }
}
