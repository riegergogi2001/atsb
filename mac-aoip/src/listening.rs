// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Our inputs on the network: the sockets of their flows, what inputs.rs wants sent, the thread that receives, and the device of this Mac that the audio is played into.
use crate::card::Dates;
use crate::clock::Map;
use crate::core_audio::Playback;
use crate::device::MOST;
use crate::feed::Feed;
use crate::inputs::{Act, Inputs, Us, View, PLACES};
use crate::merge::Counts;
use crate::net;
use crate::patches::{self, Patches};
use crate::receiver::{Incoming, Orders, Receiver};
use std::io;
use std::net::{Ipv4Addr, SocketAddrV4, UdpSocket};
use std::path::PathBuf;
use std::sync::Arc;

/// What the unit is at the moment.
pub struct Now<'a> { pub at: i64, pub name: &'a str, pub rate: u32, pub ip: [Option<Ipv4Addr>; 2], pub indexes: [Option<u32>; 2], pub map: Option<Map>, pub latency: i64, pub card: Option<Dates> }

/// The sockets of a place, and of which flow. The first one hears unicast audio, and signs of life leave from it.
struct Place { life: u32, own: Arc<UdpSocket>, groups: Vec<Arc<UdpSocket>>, indexes: [Option<u32>; 2], from: [Option<SocketAddrV4>; 2] }

pub struct Listening {
    inputs: Inputs,
    /// Requests to senders leave from here, and their answers come back.
    pub asks: UdpSocket,
    places: [Option<Place>; PLACES],
    receiver: Receiver,
    feed: Option<Arc<Feed>>,
    playback: Option<Playback>,
    /// Where the patches are kept.
    file: Option<PathBuf>,
    /// Since the last status line, and since somebody asked for them.
    counts: Counts,
    faults: Counts,
    peaks: [f32; MOST],
    /// How many inputs there are.
    channels: usize,
    told: u32,
}

impl Listening {
    /// `file`: with the patches from before; None: they are not kept.
    pub fn new(file: Option<PathBuf>, channels: usize) -> io::Result<Listening> {
        let mut l = Listening {
            inputs: Inputs::default(), asks: net::listener(0)?, places: Default::default(), receiver: Receiver::start(), feed: None, playback: None, file, counts: Counts::default(), faults: Counts::default(),
            peaks: [0.0; MOST], channels, told: 0,
        };
        l.use_channels(channels);
        Ok(l)
    }

    /// So many inputs are there from now on. The others are silent, but what they were patched to is kept.
    pub fn use_channels(&mut self, n: usize) {
        self.channels = n;
        let kept = self.file.as_deref().map(patches::load).unwrap_or(patches::NONE);
        for (i, p) in kept.iter().enumerate() { self.inputs.set(i, p.as_ref().filter(|_| i < n).map(|(c, u)| (c.as_str(), u.as_str())), net::now()); }
    }

    /// Subscribes inputs, or ends that, and keeps it for the next start.
    pub fn subscribe(&mut self, all: &[(usize, Option<(String, String)>)]) {
        for (i, to) in all { self.inputs.set(*i, to.as_ref().map(|(c, u)| (c.as_str(), u.as_str())), net::now()); }
        let mut p: Patches = self.file.as_deref().map(patches::load).unwrap_or(patches::NONE);
        for (i, to) in all { p[*i] = to.clone(); }
        if let Some(Err(e)) = self.file.as_deref().map(|f| patches::save(f, &p)) { eprintln!("the patches could not be saved: {e}"); }
    }

    /// Plays our inputs into the output device `name` of this Mac; None: no more.
    pub fn play(&mut self, name: Option<&str>, rate: u32) -> Result<(), String> {
        (self.playback, self.feed) = (None, None);
        let Some(name) = name else { return Ok(()) };
        let feed = Feed::new(rate);
        self.playback = Some(Playback::start(name, feed.clone())?);
        self.feed = Some(feed);
        Ok(())
    }

    /// Our rate is another one, or the output device has another.
    pub fn refresh(&mut self, rate: u32) {
        let Some(name) = self.playback.as_ref().filter(|p| p.is_stale() || self.feed.as_ref().is_none_or(|f| f.rate != rate)).map(|p| p.name.clone()) else { return };
        let feed = Feed::new(rate);
        // If it is gone it is looked for again the next time.
        if let Ok(p) = Playback::start(&name, feed.clone()) { (self.playback, self.feed) = (Some(p), Some(feed)); }
    }

    /// The flows begin anew: another rate.
    pub fn restart(&mut self) { self.inputs.restart(net::now()); }

    /// A response in discovery.
    pub fn hear(&mut self, d: &[u8], from: Ipv4Addr, side: usize, now: &Now) { self.inputs.hear(d, from, side, now.at, &us(now, &self.places)); }

    /// One turn. Returns the questions for discovery.
    pub fn turn(&mut self, now: &Now) -> Vec<Vec<u8>> {
        let mut d = [0; 2048];
        while let Some(g) = net::receive(&self.asks, &mut d) { self.inputs.reply(&d[..g.len], now.at); }
        let st = self.receiver.take_stats();
        self.counts = self.counts.with(&st.counts);
        self.faults = self.faults.with(&st.counts);
        for (a, b) in self.peaks.iter_mut().zip(st.peaks) { *a = a.max(b); }
        for (k, sides) in st.arrived.iter().enumerate() {
            for (side, (n, from)) in sides.iter().enumerate() {
                if let (Some(p), Some(from)) = (&mut self.places[k], from) {
                    p.from[side] = Some(*from);
                    self.inputs.arrived(k, side, *n, *from.ip(), now.at);
                }
            }
        }
        // First the sockets: a flow is asked for with the port of its own.
        self.open(now);
        let mut questions = vec![];
        for a in self.inputs.tick(now.at, &us(now, &self.places)) {
            match a {
                Act::Question(q) => questions.push(q),
                // What does not leave is said again.
                Act::Request { side, to, d } => if let Some(i) = now.indexes[side] { let _ = net::send(&self.asks, &d, to, i); },
                Act::Alive { place, side } => if let (Some(p), Some(i)) = (&self.places[place], now.indexes[side]) {
                    if let Some(to) = p.from[side] { let _ = net::send(&p.own, b"KEEPALIVE\0", to, i); }
                },
            }
        }
        self.open(now);
        let routes = self.inputs.routes();
        let flows = std::array::from_fn(|k| {
            let (p, r) = (self.places[k].as_ref()?, routes[k].as_ref()?);
            Some(Incoming { sockets: std::iter::once(&p.own).chain(&p.groups).cloned().collect(), slots: r.slots, inputs: r.inputs })
        });
        self.receiver.order(Orders { map: now.map, rate: now.rate, latency: now.latency, flows, inputs: self.channels, indexes: now.indexes, feed: self.feed.clone(), card: now.card });
        questions
    }

    /// Every flow has sockets of its own: what an old sender still sends does not reach a new listener.
    fn open(&mut self, now: &Now) {
        for (r, p) in self.inputs.routes().iter().zip(&mut self.places) {
            let Some(r) = r else { *p = None; continue };
            if p.as_ref().is_some_and(|p| p.life == r.life && (r.groups.is_none() || p.indexes == now.indexes)) { continue; }
            let groups = r.groups.map_or(vec![], |(groups, port)| {
                (0..2).filter_map(|side| net::group(groups[side]?, port, &[now.indexes[side]?]).ok()).map(Arc::new).collect()
            });
            *p = net::listener(0).ok().map(|s| Place { life: r.life, own: Arc::new(s), groups, indexes: now.indexes, from: [None; 2] });
        }
    }

    /// The name of the unit with this address, if it sends to us.
    pub fn unit_at(&self, ip: Ipv4Addr) -> Option<String> { self.inputs.unit_at(ip) }
    /// What each input is subscribed to.
    pub fn views(&self) -> [Option<View>; MOST] { std::array::from_fn(|i| self.inputs.view(i)) }
    /// Something about them has changed since the last call.
    pub fn changed(&mut self) -> bool { std::mem::replace(&mut self.told, self.inputs.changes()) != self.inputs.changes() }
    /// Gaps, late and damaged packets since the last call.
    pub fn take_faults(&mut self) -> Counts { std::mem::take(&mut self.faults) }
    /// Greatest sample of each input since the last call.
    pub fn take_peaks(&mut self) -> [f32; MOST] { std::mem::replace(&mut self.peaks, [0.0; MOST]) }

    /// What the owner wants to know, empty if no input is subscribed; the counts begin again.
    pub fn status(&mut self, levels: &[f32]) -> String {
        let (c, views) = (std::mem::take(&mut self.counts), self.views());
        let one = |(i, v): (usize, &Option<View>)| {
            let v = v.as_ref()?;
            let how = match (v.why, v.ways) { (0, 3) => "A and B".into(), (0, 2) => "B only".into(), (0, _) => "A only".into(), (1, _) => "not found".into(), (8, _) => "asked for".into(), (w, _) => format!("fault {w:#x}") };
            Some(format!("in {} from {}@{} {how}, {:.0} dB", i + 1, v.channel, v.unit, 20.0 * levels[i].max(1e-6).log10()))
        };
        let all: Vec<String> = views.iter().enumerate().filter_map(one).collect();
        if all.is_empty() { return String::new(); }
        let to = self.playback.as_ref().map_or(String::new(), |p| format!(", played into {}", p.name));
        format!("; {}; received {}/{}, gaps {}, late {}, damaged {}{to}", all.join("; "), c.packets[0], c.packets[1], c.gaps, c.late, c.damaged)
    }
}

fn us<'a>(now: &Now<'a>, places: &[Option<Place>; PLACES]) -> Us<'a> {
    let port = |p: &Option<Place>| p.as_ref().and_then(|p| p.own.local_addr().ok()).map_or(0, |a| a.port());
    Us { name: now.name, rate: now.rate, ip: now.ip, ports: std::array::from_fn(|k| port(&places[k])), locked: now.map.is_some() }
}
