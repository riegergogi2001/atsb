// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! What the service keeps for its next start, as a file in JSON. The tone is not part of it as something that sounds: an output that played it plays the Mac again.
use crate::device::{good_channels, Device, MODEL, MOST, RATES};
use crate::multicast::Wish;
use crate::order::Source;
use crate::time::Lead;
use crate::tone::{Kind, START_DBFS};
use serde_json::{json, Value};
use std::io::Write;
use std::path::Path;

#[derive(Clone, PartialEq, Debug)]
pub struct Settings {
    pub name: String,
    /// Our address as a unit, made once: it stays when another adapter is chosen, so controllers know us again.
    pub mac: [u8; 6],
    pub on: bool,
    pub rate: u32,
    pub channels_out: u16,
    pub channels_in: u16,
    pub transmits: bool,
    pub receives: bool,
    pub latency_ns: u32,
    pub lead: Lead,
    /// A controller may change the addresses of our interfaces.
    pub remote_address: bool,
    /// Interfaces of network A and B; empty: none.
    pub networks: [String; 2],
    pub sources: [Source; MOST],
    pub tone: (Kind, f64, f64),
    /// Multicast flows that a controller has made.
    pub multicast: Wish,
}

impl Default for Settings {
    fn default() -> Self {
        // Any number that no other Mac has: the time in ns will do, once.
        let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64).wrapping_mul(0x9e37_79b9_7f4a_7c15).to_be_bytes();
        Settings {
            name: MODEL.into(), mac: [t[0] & 0xfc, t[1], t[2], t[3], t[4], t[5]], on: true, rate: 96000, channels_out: 4, channels_in: 4, transmits: true, receives: true, latency_ns: 5_000_000, lead: Lead::Never, remote_address: false, networks: Default::default(), sources: [Source::Mac; MOST],
            tone: (Kind::Sine, 1000.0, START_DBFS), multicast: vec![],
        }
    }
}

impl Settings {
    /// What is in the file; whatever is missing or cannot be is as at the first start. A file that is no JSON at all is put aside, for whoever wants to repair it.
    pub fn load(file: &Path) -> Settings {
        let Ok(d) = std::fs::read(file) else { return Settings::default() };
        serde_json::from_slice(&d).map_or_else(|e| {
            eprintln!("{} cannot be read and is put aside: {e}", file.display());
            let _ = std::fs::rename(file, file.with_extension("damaged"));
            Settings::default()
        }, |v| Settings::read(&v))
    }

    fn read(v: &Value) -> Settings {
        let mut s = Settings::default();
        let rate = v["rate"].as_u64().unwrap_or(0) as u32;
        if RATES.contains(&rate) { s.rate = rate; }
        // Up to version 0.1 there was one number for both.
        for (key, to) in [("channels_out", &mut s.channels_out), ("channels_in", &mut s.channels_in)] {
            if let Some(n) = v[key].as_u64().or(v["channels"].as_u64()).and_then(|n| u16::try_from(n).ok()).filter(|n| good_channels(*n)) { *to = n; }
        }
        if let Some(m) = v["mac"].as_array().filter(|m| m.len() == 6) { s.mac = std::array::from_fn(|i| m[i].as_u64().unwrap_or(0) as u8); }
        if let Some(n) = v["name"].as_str().filter(|n| Device::new(n, s.mac, s.rate).is_some()) { s.name = n.into(); }
        if let Some(on) = v["on"].as_bool() { s.on = on; }
        // Both off is what `on` is for.
        (s.transmits, s.receives) = (v["transmit"] != false, v["receive"] != false || v["transmit"] == false);
        if let Some(ns) = v["latency_ns"].as_u64().filter(|ns| (1_000_000..=10_000_000).contains(ns)) { s.latency_ns = ns as u32; }
        s.lead = match v["lead"].as_str() { Some("auto") => Lead::Auto, Some("prefer") => Lead::Prefer, _ => Lead::Never };
        s.remote_address = v["remote_address"] == true;
        for (i, n) in s.networks.iter_mut().enumerate() { *n = v["networks"][i].as_str().unwrap_or("").into(); }
        for (i, o) in s.sources.iter_mut().enumerate() { if v["sources"][i] == "off" { *o = Source::Off; } }
        let kind = if v["tone"]["kind"] == "pink" { Kind::Pink } else { Kind::Sine };
        let number = |v: &Value| v.as_u64().and_then(|n| u16::try_from(n).ok()).unwrap_or(0);
        let group = |g: &Value| (number(&g["id"]), g["channels"].as_array().map_or(vec![], |c| c.iter().map(number).collect()));
        s.multicast = v["multicast"].as_array().map_or(vec![], |all| all.iter().map(group).collect());
        s.tone = (kind, v["tone"]["hz"].as_f64().unwrap_or(s.tone.1), v["tone"]["dbfs"].as_f64().unwrap_or(s.tone.2));
        s
    }

    /// Writes the file, whole or not at all.
    pub fn save(&self, file: &Path) -> std::io::Result<()> {
        let sources: Vec<&str> = self.sources.iter().map(|s| if *s == Source::Off { "off" } else { "mac" }).collect();
        let multicast: Vec<Value> = self.multicast.iter().map(|(id, c)| json!({ "id": id, "channels": c })).collect();
        let v = json!({
            "multicast": multicast, "lead": self.lead.word(), "remote_address": self.remote_address,
            "name": self.name, "mac": self.mac, "on": self.on, "rate": self.rate, "channels_out": self.channels_out, "channels_in": self.channels_in, "transmit": self.transmits, "receive": self.receives, "latency_ns": self.latency_ns, "networks": self.networks, "sources": sources,
            "tone": { "kind": if self.tone.0 == Kind::Pink { "pink" } else { "sine" }, "hz": self.tone.1, "dbfs": self.tone.2 },
        });
        if let Some(d) = file.parent() { std::fs::create_dir_all(d)?; }
        whole(file, &format!("{v:#}\n"))
    }
}

/// Writes a file whole or not at all, also if the power goes.
pub fn whole(file: &Path, text: &str) -> std::io::Result<()> {
    let new = file.with_extension("new");
    let mut f = std::fs::File::create(&new)?;
    f.write_all(text.as_bytes())?;
    f.sync_all()?;
    std::fs::rename(new, file)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_was_saved_is_there_again_but_for_the_tone() {
        let f = std::env::temp_dir().join(format!("atsb-settings-{}", std::process::id())).join("settings.json");
        let mut s = Settings { name: "STAGE-1".into(), on: false, rate: 48000, channels_out: 1, channels_in: 64, transmits: false, latency_ns: 2_000_000, lead: Lead::Prefer, remote_address: true, networks: ["en7".into(), "en21".into()], tone: (Kind::Pink, 440.0, -20.0), multicast: vec![(16, vec![1, 2])], ..Settings::load(&f) };
        s.sources[1] = Source::Off;
        s.save(&f).unwrap();
        assert_eq!(Settings::load(&f), s);
        s.sources[2] = Source::Tone;
        s.save(&f).unwrap();
        assert_eq!(Settings::load(&f).sources[..3], [Source::Mac, Source::Off, Source::Mac]);
        std::fs::remove_dir_all(f.parent().unwrap()).unwrap();
    }

    #[test]
    fn nonsense_is_as_at_the_first_start() {
        for t in ["null", "[1]", r#"{"rate":1,"channels":"x","name":"a b","mac":[1],"latency_ns":1e30,"networks":5,"sources":{},"tone":[],"multicast":7}"#] {
            let s = Settings::read(&serde_json::from_str(t).unwrap());
            assert_eq!(s, Settings { mac: s.mac, ..Settings::default() }, "{t}");
        }
    }
}
