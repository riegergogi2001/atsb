// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The unit on its networks: hands every datagram to the module that knows it, says what is to be said again and again, and tells the sending thread what to do. One thread, which
//! sleeps until something comes.
use crate::address::{self, Addresses};
use crate::card::Card;
use crate::{control, control_inputs};
use crate::core_audio::Capture;
use crate::device::{ports, Device, MOST};
use crate::feed::Reader;
use crate::flows::Flows;
use crate::lines::Lines;
use crate::listening::{Listening, Now};
use crate::multicast::Group;
use crate::net::{self, Got, Interface};
use crate::order::{Order, Source};
use crate::sender::{Orders, Play, Sender, Stats};
use crate::settings::Settings;
use crate::state::{part, Totals};
use crate::time::{Lead, Time};
use crate::pulse::{self, Pulse};
use crate::{discovery, interfaces, ptp, records, tone::MOST_DBFS, wire::hex};
use std::io;
use std::net::{Ipv4Addr, SocketAddrV4, UdpSocket};
use std::os::fd::{AsRawFd, RawFd};
use std::path::PathBuf;
use std::sync::Arc;

const S: i64 = 1_000_000_000;
/// Interfaces are looked at so often: a cable, an address.
const LOOK: i64 = S / 2;
/// Every record comes once in eight times this.
const RECORD: i64 = S / 4;
/// Who takes levels, each the greatest since it did so last: the heartbeat, the status line, the window.
const HEARTBEAT: usize = 0;
const STATUS: usize = 1;
pub const PANEL: usize = 2;

/// Why neither direction is not possible.
const BOTH_OFF: &str = "Transmit and receive cannot both be off. Turn the unit off instead.";

/// Why we do not lead the clock over a USB adapter: those send in steps of 0.125 ms, and an SD16 never locked onto that.
const UNEVEN: &str = "Leading the clock needs a Thunderbolt or built-in Ethernet port on network A. A USB adapter is too uneven for it.";

/// One of the two networks.
#[derive(Default)]
pub struct Side {
    pub name: String,
    /// None: no cable, or no address.
    pub now: Option<Interface>,
    /// It is a USB adapter.
    pub usb: bool,
    /// The last one with an address: a cable that is out does not change what we say about ourselves.
    last: Option<Interface>,
    /// Announcements left, and when the last one was made.
    announce: u8,
    announced: i64,
    /// Sockets for the clock while we lead: for events, and for the rest.
    clock: Option<Arc<[UdpSocket; 2]>>,
    /// Numbers of record and heartbeat.
    seq: [u16; 2],
    /// What had gone through at the last heartbeat, and since the one before.
    pub counted: net::Counters,
    pub traffic: [u32; 4],
}

impl Side {
    /// Our address there.
    pub fn ip(&self) -> Option<Ipv4Addr> { self.now.and_then(|i| i.ip) }
}

/// Sockets that hear groups: made anew when an interface or an address changes, since the system forgets them then.
struct Groups { discovery: UdpSocket, events: UdpSocket, general: UdpSocket }

/// Everything together. What the window is told is in state.rs, which reads the fields that are open to it.
pub struct Unit {
    pub(crate) device: Device,
    /// Off: we are not on the network at all, and everything stays as it is set.
    pub(crate) on: bool,
    pub(crate) sides: [Side; 2],
    arc: UdpSocket,
    cmc: UdpSocket,
    flow: UdpSocket,
    info: UdpSocket,
    groups: Option<Groups>,
    pub(crate) time: Time,
    /// Whether we may lead, as it is set.
    pub(crate) lead: Lead,
    pub(crate) flows: Flows,
    lines: Lines,
    sender: Sender,
    pulse: Pulse,
    pub(crate) play: [Play; MOST],
    looked: i64,
    /// Date of the next record and of the next heartbeat, and which record it is.
    next: [i64; 2],
    turn: usize,
    stats: Stats,
    /// Greatest sample of the outputs, then of the inputs, full scale is 1, for each who takes them.
    pub(crate) levels: [[f32; 2 * MOST]; 3],
    pub(crate) totals: Totals,
    /// All interfaces, and when they were read.
    pub(crate) labels: (i64, Vec<interfaces::Known>),
    addresses: Addresses,
    pub(crate) remote_address: bool,
    /// Number of the interface over which this Mac speaks to itself.
    loopback: u32,
    capture: Option<Capture>,
    /// The sound card of this Mac, and when its time was looked at last.
    pub(crate) card: Option<Card>,
    paced: i64,
    pub(crate) listening: Listening,
}

impl Unit {
    /// `file`: for what our inputs are patched to; None: that is not kept. Fails if another program has our ports.
    pub fn new(set: &Settings, ports_moved: u16, file: Option<PathBuf>) -> io::Result<Unit> {
        let wrong = || io::Error::new(io::ErrorKind::InvalidInput, format!("{} at {} Hz: a name has up to 31 letters, digits and -, a rate is 48000 or 96000", set.name, set.rate));
        let mut device = Device::new(&set.name, set.mac, set.rate).ok_or_else(wrong)?;
        (device.channels_out, device.channels_in, device.transmits, device.receives, device.latency_ns) = (set.channels_out, set.channels_in, set.transmits, set.receives, set.latency_ns);
        let play = set.sources.map(|s| Play { mac: s == Source::Mac, kind: set.tone.0, hz: set.tone.1, dbfs: set.tone.2, ..Play::default() });
        device.ports_moved = ports_moved;
        let mut flows = Flows::default();
        flows.make_groups(&set.multicast, device.mac[0], set.rate, device.outs());
        device.groups = flows.groups();
        let own = |port: u16| net::listener(port + ports_moved).map_err(|e| io::Error::new(e.kind(), format!("port {}: {e}", port + ports_moved)));
        Ok(Unit {
            on: set.on,
            sides: set.networks.clone().map(|name| Side { name, ..Side::default() }),
            arc: own(ports::ARC)?,
            cmc: own(ports::CMC)?,
            flow: own(ports::FLOW)?,
            info: own(ports::INFO)?,
            groups: None,
            time: Time::new(device.mac[0], set.lead),
            lead: set.lead,
            flows,
            lines: Lines::default(),
            sender: Sender::start(),
            pulse: Pulse::start(),
            play,
            looked: i64::MIN / 2,
            next: [0; 2],
            turn: 0,
            stats: Stats::default(),
            levels: [[0.0; 2 * MOST]; 3],
            totals: Totals::default(),
            labels: (i64::MIN / 2, vec![]),
            addresses: Addresses::default(),
            remote_address: set.remote_address,
            loopback: net::interface("lo0").map_or(0, |i| i.index),
            capture: None,
            card: None,
            paced: i64::MIN / 2,
            listening: Listening::new(file, device.ins() as usize)?,
            device,
        })
    }

    /// One turn: sleeps until a datagram comes, or something on `others`, `sleep` ms at most, and does what there is to do.
    pub fn turn(&mut self, others: &[RawFd], sleep: i32) {
        self.wait(others, sleep);
        let now = net::now();
        if now - self.looked >= LOOK { self.look(now); }
        self.time.slept(net::asleep());
        self.hear(now);
        if !self.device.sounds && self.time.map(now).is_some() {
            self.device.sounds = true;
            for s in &mut self.sides { s.announce = 3; }
        }
        self.lead(now);
        self.flows.tick(now);
        self.pace(now);
        self.receive(now);
        self.say(now);
        self.sender.order(Orders {
            map: self.time.map(now),
            rate: self.device.rate,
            flows: self.lines.update(self.flows.places(), [0, 1].map(|i| self.sides[i].now)),
            play: self.play,
            card: self.card.as_ref().and_then(Card::dates),
            outputs: self.device.channels_out as usize,
        });
    }

    /// Whether we lead the clock, and what the thread that does it has to know.
    fn lead(&mut self, now: i64) {
        // What is set stays, for the day that a better adapter is on network A.
        self.time.lead = if self.sides[0].usb { Lead::Never } else { self.lead };
        self.time.turn(now);
        self.pulse.order(pulse::Orders {
            map: self.time.given().filter(|_| self.on),
            mac: self.device.mac[0],
            preferred: self.time.lead == Lead::Prefer,
            sockets: [0, 1].map(|i| self.sides[i].clock.clone()),
        });
    }

    /// A message of the clock. The ports are shared with other programs on this Mac.
    fn clock(&self, side: usize, port: u16, d: &[u8]) {
        if let Some(n) = self.sides[side].now { let _ = net::send_shared(d, ptp::GROUP.into(), port + self.device.ports_moved, n.index); }
    }

    /// The sound card goes on with the time, and may want another rate.
    fn pace(&mut self, now: i64) {
        if now - self.paced < S / 10 { return; }
        self.paced = now;
        if let Some(r) = self.card.as_ref().and_then(Card::take_wanted_rate) { let _ = self.order(Order::Rate(r)); }        // one that we do not have changes nothing, and the driver sees that
        let map = self.time.map(now);
        if let Some(c) = &mut self.card { c.turn(now, map, (self.device.channels_out, self.device.channels_in), self.device.rate); }
    }

    /// Our sound card from now on.
    pub fn use_card(&mut self, c: Card) { self.card = Some(c); }

    /// What there is to do for our inputs.
    fn receive(&mut self, now: i64) {
        let about = about(&self.device, &self.sides, &self.time, &self.card, now);
        let questions = self.listening.turn(&about);
        // Over A, or over B while there is no A.
        let side = self.sides[0].now.is_none() as usize;
        for q in questions { self.discover(side, &q); }
        let p = self.listening.take_peaks();
        for all in &mut self.levels { for (a, b) in all[MOST..].iter_mut().zip(p) { *a = a.max(b); } }
        let f = self.listening.take_faults();
        (self.totals.gaps, self.totals.late) = (self.totals.gaps + f.gaps, self.totals.late + f.late);
        if self.listening.changed() { self.tell_all(records::INPUTS_CHANGED); }
    }

    /// Plays our inputs into the output device `name` of this Mac; None: no more.
    pub fn play_into(&mut self, name: Option<&str>) -> Result<(), String> {
        if name.is_some() && name == self.capture.as_ref().map(|c| c.name.as_str()) { return Err("our own outputs take their sound from there: that would be a loop".into()); }
        self.listening.play(name, self.device.rate)
    }

    /// Changes what an output plays; `channel` from 0.
    pub fn play(&mut self, channel: usize, change: impl Fn(&mut Play)) { if let Some(p) = self.play.get_mut(channel) { change(p); } }

    /// Takes the sound that programs play into the loopback device `name`; None: no more.
    pub fn listen(&mut self, name: Option<&str>) -> Result<(), String> {
        self.capture = None;
        self.sender.listen(None);
        if let Some(n) = name { self.capture = Some(Capture::start(n)?); }
        self.read();
        Ok(())
    }

    /// A new reader for the sending thread: the device or our rate is another one.
    fn read(&self) { self.sender.listen(self.capture.as_ref().map(|c| Reader::new(c.feed.clone(), self.device.rate))); }

    /// What is to be there again after the next start.
    pub fn settings(&self) -> Settings {
        let p = &self.play[0];
        Settings {
            name: self.device.name.clone(), mac: self.device.interface(), on: self.on, rate: self.device.rate, channels_out: self.device.channels_out, channels_in: self.device.channels_in, transmits: self.device.transmits, receives: self.device.receives, latency_ns: self.device.latency_ns, lead: self.lead, remote_address: self.remote_address,
            networks: [0, 1].map(|i| self.sides[i].name.clone()), sources: self.play.map(|p| p.source()), tone: (p.kind, p.hz, p.dbfs),
            multicast: self.device.groups.iter().map(|g| (g.id, g.channels.clone())).collect(),
        }
    }

    /// What the owner, the window or a controller wants. The error is a text for people. What is so already is no error.
    pub fn order(&mut self, o: Order) -> Result<(), String> {
        match o.clone() {
            Order::Name(n) if !crate::device::good_name(&n) => return Err("A name has up to 31 letters, digits and hyphens, and no hyphen at its ends.".into()),
            Order::Rate(r) if !crate::device::RATES.contains(&r) => return Err("The rate can be 48000 or 96000 Hz.".into()),
            Order::Channels { outs, ins } if [outs, ins].into_iter().flatten().any(|n| !crate::device::good_channels(n)) => return Err(format!("There can be 1 to {MOST} channels in each direction.")),
            Order::Latency(ns) if !control::LATENCIES.contains(&ns) => return Err("The latency can be 1, 2, 5 or 10 ms.".into()),
            Order::Networks([a, b]) if !a.is_empty() && a == b => return Err("Network A and network B need an interface each.".into()),
            Order::Tone { hz: Some(v), .. } | Order::Tone { dbfs: Some(v), .. } if !v.is_finite() => return Err("The tone needs numbers.".into()),
            Order::On(on) if on != self.on => {
                if !on { self.leave(); }
                (self.on, self.looked) = (on, i64::MIN / 2);
                return Ok(());
            }
            // Whoever sits at this Mac may choose, but only among what can be an audio network. A test runs on loopback.
            Order::Networks(names) if self.device.ports_moved == 0 && names.iter().any(|n| !n.is_empty() && !self.sides.iter().any(|s| s.name == *n) && !interfaces::all().iter().any(|k| k.name == *n)) => {
                return Err("There is no such network interface.".into());
            }
            Order::Networks(names) if [0, 1].map(|i| &self.sides[i].name) != [0, 1].map(|i| &names[i]) => {
                self.leave();
                // Another network has another time and other receivers: all begins anew.
                (self.time, self.device.two_networks, self.device.sounds, self.looked) = (Time::new(self.device.mac[0], self.time.lead), false, false, i64::MIN / 2);
                self.sides = names.map(|name| Side { name, ..Side::default() });
                self.listening.restart();
                return Ok(());
            }
            Order::Play(outputs, source) => {
                for c in outputs { if let Some(p) = self.play.get_mut(c) { (p.on, p.mac) = (source == Source::Tone, source == Source::Mac); } }
                return Ok(());
            }
            Order::Tone { kind, hz, dbfs } => {
                for p in &mut self.play { (p.kind, p.hz, p.dbfs) = (kind.unwrap_or(p.kind), hz.unwrap_or(p.hz).clamp(20.0, 20000.0), dbfs.unwrap_or(p.dbfs).clamp(-120.0, MOST_DBFS)); }
                return Ok(());
            }
            Order::Lead(Lead::Auto | Lead::Prefer) | Order::Preferred(true) if self.sides[0].usb => return Err(UNEVEN.into()),
            Order::Lead(l) => {
                self.lead = l;
                self.tell_all(0x20);
                return Ok(());
            }
            // Taken back it is as before: we lead while nobody else does.
            Order::Preferred(yes) => {
                self.lead = if yes { Lead::Prefer } else if self.lead == Lead::Prefer { Lead::Auto } else { self.lead };
                self.tell_all(0x20);
                return Ok(());
            }
            Order::RemoteAddress(on) => {
                self.remote_address = on;
                self.tell_all(0x60);
                return Ok(());
            }
            // Only from a controller, which gets no answer: it reads the record.
            Order::Address(side, w) => {
                if !self.remote_address { return Err("Address changes by a controller are off.".into()); }
                let name = self.sides[side].name.clone();
                let others: Vec<Interface> = interfaces::all().iter().filter(|k| k.name != name).filter_map(|k| net::interface(&k.name)).collect();
                if let Err(e) = address::check(&w, &others) {
                    eprintln!("an address for {name} was refused: {e}");
                    return Err(e);
                }
                if !name.is_empty() { self.addresses.set(&name, w); }
                return Ok(());
            }
            Order::ResetCounts => {
                self.totals = Totals::default();
                return Ok(());
            }
            Order::Name(n) if n != self.device.name => {
                for i in 0..2 { self.announce(i, discovery::goodbye); }
                self.device.name = n;
                self.tell_all(records::NAME_CHANGED);
            }
            Order::Rate(r) if r != self.device.rate => {
                // The receivers ask again at the new rate; going on would play at the wrong speed.
                self.flows.clear();
                self.device.rate = r;
                self.refit();
                self.read();
                self.listening.refresh(r);
                self.listening.restart();
                self.tell_all(0x80);
            }
            Order::Subscribe(all) if all.iter().filter_map(|(_, to)| to.as_ref()).any(|(c, u)| !control_inputs::good_text(c) || !control_inputs::good_text(u)) => return Err("A channel or a unit has a name of up to 31 letters.".into()),
            Order::Subscribe(all) if all.iter().any(|(i, _)| *i >= self.device.ins() as usize) => return Err("There is no such input now: receive is off, or there are fewer channels.".into()),
            Order::Transmit(false) if !self.device.receives => return Err(BOTH_OFF.into()),
            Order::Receive(false) if !self.device.transmits => return Err(BOTH_OFF.into()),
            Order::Channels { .. } | Order::Transmit(_) | Order::Receive(_) if self.with(&o) != self.device => {
                // Channels that are no more are taken back while they are still ours; their patches stay for the day that they are there again.
                for i in 0..2 { self.announce(i, discovery::goodbye); }
                self.flows.clear();
                self.device = self.with(&o);
                self.refit();
                self.listening.use_channels(self.device.ins() as usize);
                self.tell_all(records::PROPERTIES_CHANGED);
                self.tell_all(records::INPUTS_CHANGED);
            }
            Order::Multicast { make, end } => {
                let gone: Vec<Group> = self.device.groups.iter().filter(|g| end.contains(&g.id)).cloned().collect();
                self.flows.end_groups(&end);
                self.flows.make_groups(&make, self.device.mac[0], self.device.rate, self.device.outs());
                self.refit();
                for i in 0..2 { if let Some(ip) = self.sides[i].ip() { for g in &gone { self.discover(i, &discovery::goodbye_group(&self.device, ip.octets(), g)); } } }
                self.tell_all(records::FLOWS_CHANGED);
            }
            Order::Subscribe(all) => {
                self.listening.subscribe(&all);
                return Ok(());
            }
            Order::Latency(ns) => {
                self.device.latency_ns = ns;
                self.tell_all(records::PROPERTIES_CHANGED);
                return Ok(());
            }
            _ => return Ok(()),
        }
        for s in &mut self.sides { s.announce = 3; }
        Ok(())
    }

    /// The multicast flows as our rate and channels allow them, in discovery too.
    fn refit(&mut self) {
        self.flows.refit_groups(self.device.rate, self.device.outs());
        self.device.groups = self.flows.groups();
    }

    /// The device after an order about its channels.
    fn with(&self, o: &Order) -> Device {
        let mut d = self.device.clone();
        match o { Order::Channels { outs, ins } => (d.channels_out, d.channels_in) = (outs.unwrap_or(d.channels_out), ins.unwrap_or(d.channels_in)), Order::Transmit(on) => d.transmits = *on, Order::Receive(on) => d.receives = *on, _ => {} }
        d
    }

    /// One line about everything, and the counts begin again.
    pub fn status(&mut self) -> String {
        let now = net::now();
        let st = { self.count(); std::mem::take(&mut self.stats) };
        let network = |i: usize| match (&self.sides[i], i) {
            (s, _) if s.name.is_empty() => "not used".into(),
            (s, _) => s.ip().map_or("no cable or no address".to_string(), |ip| format!("{} {ip}", s.name)),
        };
        let clock = match (self.time.map(now), self.time.leader(now)) { (Some(_), _) if self.time.leads() => "led by us", (Some(_), _) => "locked", (None, Some(_)) => "heard, not known well enough yet", _ => "none" };
        let flows: Vec<String> = self.flows.places().iter().flatten().map(|f| {
            let over = match f.to { [Some(_), Some(_)] => "A and B", [Some(_), None] => "A only", _ => "B only" };
            format!("{:?} to {} over {over}", f.channels, f.to[0].or(f.to[1]).map_or(String::new(), |t| t.to_string()))
        }).collect();
        let time = if st.worst > 0 { format!(", left after {}..{} us", st.least / 1000, st.worst / 1000) } else { String::new() };
        let mac = self.capture.as_ref().map_or(String::new(), |c| format!("; sound of {} at {} Hz, {} breaks", c.name, c.feed.rate, st.breaks));
        let inputs = self.listening.status(&std::mem::replace(&mut self.levels[STATUS], [0.0; 2 * MOST])[MOST..]);
        format!(
            "A {}, B {}, {} Hz, clock {clock}; {}; sent {}/{}, failed {}/{}, early {}, late {}, skipped {}{time}{mac}{inputs}",
            network(0), network(1), self.device.rate, if flows.is_empty() { "nobody listens".into() } else { flows.join("; ") },
            st.sent[0], st.sent[1], st.failed[0], st.failed[1], st.early, st.late, st.skipped
        )
    }

    /// Tells the networks that we go, and ends the flows.
    pub fn leave(&mut self) {
        self.flows.clear();
        self.sender.order(Orders::default());
        for i in 0..2 { self.announce(i, discovery::goodbye); }
    }

    fn wait(&self, others: &[RawFd], sleep: i32) {
        let sockets = [&self.arc, &self.cmc, &self.flow, &self.info, &self.listening.asks].into_iter().chain(self.groups.iter().flat_map(|g| [&g.discovery, &g.events, &g.general]));
        let mut all: Vec<libc::pollfd> = sockets.map(|s| s.as_raw_fd()).chain(others.iter().copied()).map(|fd| libc::pollfd { fd, events: libc::POLLIN, revents: 0 }).collect();
        // SAFETY: as many entries as said; the descriptors are open as long as self.
        unsafe { libc::poll(all.as_mut_ptr(), all.len() as libc::nfds_t, sleep) };
    }

    /// What our interfaces are now. What has changed gets new sockets, and is announced.
    fn look(&mut self, now: i64) {
        self.looked = now;
        self.listening.refresh(self.device.rate);
        // Somebody has chosen another rate for the loopback device. If it is gone it is looked for again every time.
        if let Some(name) = self.capture.as_ref().filter(|c| c.is_stale()).map(|c| c.name.clone()) { if let Ok(c) = Capture::start(&name) { self.capture = Some(c); self.read(); } }
        let mut changed = false;
        for (i, s) in self.sides.iter_mut().enumerate() {
            let is = if s.name.is_empty() || !self.on { None } else { net::interface(&s.name).filter(|n| n.ip.is_some()) };
            if is == s.now { continue; }
            changed = true;
            s.now = is;
            if is.is_some() {
                s.usb = interfaces::is_usb(&s.name);
                self.addresses.look(&s.name);
            }
            let clock = |i: Interface, port: u16| net::audio(i.index, Some(SocketAddrV4::new(ptp::GROUP.into(), port + self.device.ports_moved))).ok();
            s.clock = is.and_then(|i| Some(Arc::new([clock(i, ptp::EVENT)?, clock(i, ptp::GENERAL)?])));
            if is.is_some() {
                (s.last, s.announce) = (is, 3);
                if i == 1 { self.device.two_networks = true; }
            }
        }
        if !changed && self.groups.is_some() { return; }
        // That there are two networks is in the records of both.
        for s in &mut self.sides { if s.now.is_some() { s.announce = 3; } }
        let indexes: Vec<u32> = self.sides.iter().filter_map(|s| s.now).map(|n| n.index).collect();
        let moved = self.device.ports_moved;
        let groups = || -> io::Result<Groups> {
            Ok(Groups {
                discovery: net::group(discovery::GROUP.into(), discovery::PORT + moved, &indexes)?,
                events: net::group(ptp::GROUP.into(), ptp::EVENT + moved, &indexes)?,
                general: net::group(ptp::GROUP.into(), ptp::GENERAL + moved, &indexes)?,
            })
        };
        self.groups = groups().ok();
    }

    /// The network that a datagram came over. What a program on this Mac sends to us comes over loopback, from our own address; over any other interface that address is a false one.
    fn side(&self, g: &Got) -> Option<usize> {
        let by = |f: &dyn Fn(&Interface) -> bool| self.sides.iter().position(|s| s.now.is_some_and(|n| f(&n)));
        by(&|n| n.index == g.index).or_else(|| if g.index == self.loopback { by(&|n| n.ip == Some(*g.from.ip())) } else { None })
    }

    fn hear(&mut self, now: i64) {
        let mut d = [0; 2048];
        while let Some(g) = net::receive(&self.arc, &mut d) { self.controller(&d[..g.len], &g, false); }
        while let Some(g) = net::receive(&self.cmc, &mut d) { self.controller(&d[..g.len], &g, true); }
        while let Some(g) = net::receive(&self.flow, &mut d) {
            let Some(side) = self.side(&g) else { continue };
            // No answer is asked again; a refusal, or silence after a yes, would not be.
            if self.time.map(now).is_none() { continue; }
            let before = self.flows.places();
            let Some(a) = self.flows.request(&d[..g.len], side, *g.from.ip(), now, (self.device.rate, self.device.outs())) else { continue };
            let _ = net::send(&self.flow, &a, g.from, g.index);
            // What receivers really ask for is known from few captures only: whatever changes a flow, or is refused, is worth reading.
            if a[8..10] != [0, 1] || self.flows.places() != before { eprintln!("request over {} from {}: {}\n  answer: {}", ["A", "B"][side], g.from, hex(&d[..g.len]), hex(&a)); }
        }
        while let Some(g) = net::receive(&self.info, &mut d) {
            let Some(side) = self.side(&g) else { continue };
            // An address is changed only by somebody on that network, not by a program of this Mac.
            let here = self.sides[side].now.is_some_and(|n| n.index == g.index);
            if let Some(o) = records::order(&d[..g.len]).filter(|o| here || !matches!(o, Order::Address(..))) { let _ = self.order(o); }         // these have been looked at already, and a record has no answer
            if let Some(k) = records::asked(&d[..g.len]) { self.tell(side, k); }
        }
        for (side, from) in self.lines.alive() { self.flows.alive(side, from, now); }
        // Lent out for as long as it is read: the answers need the rest of us.
        let Some(groups) = self.groups.take() else { return };
        while let Some(g) = net::receive(&groups.discovery, &mut d) {
            let Some((side, ip)) = self.side(&g).and_then(|i| Some((i, self.sides[i].ip()?))) else { continue };
            for a in discovery::answers(&d[..g.len], &self.device, ip.octets()) { self.discover(side, &a); }
            let about = about(&self.device, &self.sides, &self.time, &self.card, now);
            self.listening.hear(&d[..g.len], *g.from.ip(), side, &about);
        }
        let own = self.device.mac[0];
        for s in [&groups.events, &groups.general] {
            while let Some(g) = net::receive(s, &mut d) {
                if let (Some(side), Some(m)) = (self.side(&g), ptp::parse(&d[..g.len], &own)) {
                    if let Some(a) = self.time.message(side, &m, g.at) { self.clock(side, ptp::GENERAL, &a); }
                }
            }
        }
        self.groups = Some(groups);
    }

    fn controller(&mut self, d: &[u8], g: &Got, cmc: bool) {
        let Some(ip) = self.side(g).and_then(|i| self.sides[i].ip()) else { return };
        let (answer, order) = control::request(d, cmc, &self.device, ip.octets(), &self.flows.places(), &self.listening.views());
        if let Some(a) = answer { let _ = net::send(if cmc { &self.cmc } else { &self.arc }, &a, g.from, g.index); }
        if let Some(o) = order { let _ = self.order(o); }
    }

    // What fails to leave is said again soon, or the network is away and hears it when it is back: errors of these do not matter.
    fn discover(&self, side: usize, d: &[u8]) {
        if let Some(n) = self.sides[side].now { let _ = net::send_shared(d, discovery::GROUP.into(), discovery::PORT + self.device.ports_moved, n.index); }
    }

    fn announce(&self, side: usize, what: fn(&Device, [u8; 4]) -> Vec<Vec<u8>>) {
        if let Some(ip) = self.sides[side].ip() { for d in what(&self.device, ip.octets()) { self.discover(side, &d); } }
    }

    /// What is repeated: announcements three times a second apart, records, heartbeats.
    fn say(&mut self, now: i64) {
        for i in 0..2 {
            let s = &mut self.sides[i];
            if s.announce == 0 || s.now.is_none() || (s.announce < 3 && now - s.announced < S) { continue; }
            (s.announce, s.announced) = (s.announce - 1, now);
            self.announce(i, discovery::everything);
        }
        if now >= self.next[0] {
            self.next[0] = now + RECORD;
            self.turn = (self.turn + 1) % records::REPEATED.len();
            self.tell_all(records::REPEATED[self.turn]);
        }
        if now >= self.next[1] {
            self.next[1] = now + S;
            self.count();
            for s in &mut self.sides {
                // Once a second, so the difference is what goes through in one.
                let c = if s.now.is_some() { net::counters(&s.name) } else { net::Counters::default() };
                s.traffic = if s.now.is_some() && s.counted.speed != 0 { std::array::from_fn(|i| c.counts[i].wrapping_sub(s.counted.counts[i])) } else { [0; 4] };
                s.counted = c;
            }
            let state = self.record_state(now);
            self.levels[HEARTBEAT] = [0.0; 2 * MOST];
            for i in 0..2 {
                self.sides[i].seq[1] = self.sides[i].seq[1].wrapping_add(1);
                let d = records::heartbeat(&self.device, &state, self.sides[i].seq[1]);
                self.to_group(i, &d, records::HEARTBEAT_GROUP, records::HEARTBEAT_PORT);
            }
        }
    }

    fn tell_all(&mut self, kind: u16) { for i in 0..2 { self.tell(i, kind); } }

    fn tell(&mut self, side: usize, kind: u16) {
        self.sides[side].seq[0] = self.sides[side].seq[0].wrapping_add(1);
        if let Some(d) = records::record(kind, &self.device, &self.record_state(net::now()), self.sides[side].seq[0]) { self.to_group(side, &d, records::GROUP, records::PORT); }
    }

    fn to_group(&self, side: usize, d: &[u8], group: [u8; 4], port: u16) {
        if let Some(n) = self.sides[side].now { let _ = net::send(&self.info, d, SocketAddrV4::new(group.into(), port + self.device.ports_moved), n.index); }
    }

    /// Takes what the sending thread has counted.
    pub(crate) fn count(&mut self) {
        let mut n = self.sender.take_stats();
        for all in &mut self.levels { for (a, b) in all.iter_mut().zip(n.peaks) { *a = a.max(part(b)); } }
        (self.totals.late, self.totals.lost) = (self.totals.late + n.late + n.early, self.totals.lost + n.failed[0] + n.failed[1] + n.skipped);
        self.stats.add(&mut n);
    }

    fn record_state(&self, now: i64) -> records::State {
        let map = self.time.map(now);
        let network = |i: usize| {
            let (s, zero) = (&self.sides[i], [0; 4]);
            s.last.map_or(records::Interface::default(), |n| records::Interface { ip: n.ip.map_or(zero, |a| a.octets()), mask: n.mask.octets(), router: zero, up: s.now.is_some(), fixed: self.addresses.is_fixed(&s.name), speed: if s.now.is_some() { s.counted.speed } else { 0 }, traffic: s.traffic })
        };
        records::State {
            networks: [network(0), network(1)],
            leader: self.time.leader(now),
            locked: map.is_some(),
            leads: self.time.leads(),
            lead: self.time.lead,
            addresses: self.remote_address,
            ppb: map.map_or(0, |m| ((m.speed - 1.0) * 1e9) as i32),
            peaks: [0, MOST].map(|first| std::array::from_fn(|i| half_db(self.levels[HEARTBEAT][first + i]))),
        }
    }
}

/// What our inputs have to know about the unit.
fn about<'a>(device: &'a Device, sides: &[Side; 2], time: &Time, card: &Option<Card>, at: i64) -> Now<'a> {
    let now = |i: usize| sides[i].now;
    Now { at, name: &device.name, rate: device.rate, ip: [0, 1].map(|i| sides[i].ip()), indexes: [0, 1].map(|i| now(i).map(|n| n.index)), map: time.map(at), latency: device.latency_ns as i64, card: card.as_ref().and_then(Card::dates) }
}

/// A peak as the heartbeat has it: half dB below full scale.
fn half_db(peak: f32) -> u8 { if peak == 0.0 { records::NO_PEAK } else { (-40.0 * (peak as f64).log10()).clamp(0.0, 252.0) as u8 } }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_peak_is_told_in_half_db() { assert_eq!([0.0, 1.0, 0.5, 0.01, 1e-7].map(half_db), [records::NO_PEAK, 0, 12, 80, 252]); }
}
