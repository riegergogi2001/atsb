// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! What the unit is and does, for the window: the state line of interfaces.md, section 2.
use crate::device::MOST;
use crate::inputs::{why, View};
use crate::interfaces;
use crate::net;
use crate::order::Source;
use crate::tone::{Kind, FULL};
use crate::unit::{Unit, PANEL};
use serde_json::{json, Value};

/// A level in dB, with one place behind the point.
fn db(peak: f32) -> f64 { (200.0 * (peak.max(1e-6) as f64).log10()).round() / 10.0 }

/// How an input is, in the words of the contract.
fn input(v: &View) -> &'static str {
    match (v.why, v.ways) {
        (0, 3) => "A and B",
        (0, 2) => "B only",
        (0, _) => "A only",
        (why::NOT_FOUND, _) => "not found",
        (why::IN_PROGRESS, _) => "asked for",
        (why::FORMAT, _) => "other rate",
        (why::NO_CONNECTION, _) => "no connection",
        _ => "refused",
    }
}

impl Unit {
    /// The state as it is now; the levels are the greatest since the last call. `driver`: running, ready or away.
    pub fn state(&mut self, driver: &str) -> Value {
        let (now, outs, ins) = (net::now(), self.device.channels_out as usize, self.device.channels_in as usize);
        self.count();
        let (levels, places, views) = (std::mem::replace(&mut self.levels[PANEL], [0.0; 2 * MOST]), self.flows.places(), self.listening.views());
        if now - self.labels.0 > 5_000_000_000 { self.labels = (now, interfaces::all()); }
        let label = |name: &str| self.labels.1.iter().find(|k| k.name == name).map_or(name.to_string(), |k| k.label.clone());
        let networks: Vec<Value> = self.sides.iter().map(|s| {
            let mbps = |v: u32| (v as f64 * 8.0 / 1e5).round() / 10.0;
            let state = if s.name.is_empty() { "not used" } else if s.now.is_some() { "in use" } else { "no address" };
            let speed = if s.now.is_some() { s.counted.speed } else { 0 };
            json!({ "interface": s.name, "label": label(&s.name), "usb": s.usb, "ip": s.ip().map_or(String::new(), |i| i.to_string()), "speed": speed, "state": state, "out_mbps": mbps(s.traffic[0]), "in_mbps": mbps(s.traffic[1]) })
        }).collect();
        let interfaces: Vec<Value> = self.labels.1.iter().map(|k| json!({ "interface": k.name, "label": k.label, "ip": net::interface(&k.name).and_then(|i| i.ip).map_or(String::new(), |i| i.to_string()) })).collect();
        let outputs: Vec<Value> = (0..outs).map(|c| {
            let to: Vec<Value> = places.iter().flatten().filter(|f| f.channels.contains(&(c as u16 + 1))).map(|f| {
                let ways = match f.to { [Some(_), Some(_)] => "A and B", [Some(_), None] => "A only", _ => "B only" };
                json!({ "unit": if f.is_group() { "Multicast".into() } else { f.to.iter().flatten().find_map(|t| self.listening.unit_at(*t.ip())).or(f.to[0].or(f.to[1]).map(|t| t.ip().to_string())).unwrap_or_default() }, "ways": ways })
            }).collect();
            let source = match self.play[c].source() { Source::Off => "off", Source::Mac => "mac", Source::Tone => "tone" };
            json!({ "source": source, "peak_db": db(levels[c]), "to": to })
        }).collect();
        let inputs: Vec<Value> = views.iter().take(ins).enumerate().map(|(i, v)| json!({
            "peak_db": db(levels[MOST + i]), "from": v.as_ref().map(|v| json!({ "channel": v.channel, "unit": v.unit })), "state": v.as_ref().map_or("", input)
        })).collect();
        let (leader, tone) = (self.time.leader(now), &self.play[0]);
        let clock = if self.time.leads() { "leading" } else if self.time.map(now).is_some() { "locked" } else if leader.is_some() { "heard" } else { "none" };
        let t = &self.totals;
        json!({
            "version": env!("CARGO_PKG_VERSION"), "on": self.on, "name": self.device.name, "rate": self.device.rate, "channels_out": outs, "channels_in": ins, "transmit": self.device.transmits, "receive": self.device.receives, "latency_ms": self.device.latency_ns / 1_000_000,
            "clock": clock, "lead": self.lead.word(), "remote_address": self.remote_address, "leader": leader.map_or(String::new(), |l| l.map(|b| format!("{b:02x}")).join(":")), "driver": driver,
            "networks": networks, "interfaces": interfaces, "outputs": outputs, "inputs": inputs,
            "tone": { "kind": if tone.kind == Kind::Pink { "pink" } else { "sine" }, "hz": tone.hz, "dbfs": tone.dbfs },
            "gaps": t.gaps, "late": t.late, "lost": t.lost, "since": t.since,
        })
    }
}

/// Counted since somebody has set it back.
#[derive(Clone, Debug)]
pub struct Totals { pub gaps: u64, pub late: u64, pub lost: u64, /** Time of day when that began. */ pub since: String }

impl Default for Totals {
    fn default() -> Self {
        // SAFETY: fills `t` from the time that is given.
        let t = unsafe {
            let (s, mut t) = (libc::time(std::ptr::null_mut()), std::mem::zeroed::<libc::tm>());
            libc::localtime_r(&s, &mut t);
            t
        };
        Totals { gaps: 0, late: 0, lost: 0, since: format!("{:02}:{:02}:{:02}", t.tm_hour, t.tm_min, t.tm_sec) }
    }
}

/// A sample of 24 bits as a part of full scale.
pub fn part(v: i32) -> f32 { (v as f64 / FULL) as f32 }
