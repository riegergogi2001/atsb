// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! What somebody wants changed: a controller on the network, the window, or the owner at a terminal. All of them come to Unit::order(), so there is one place that decides what may be.
use crate::address::Wish;
use crate::device::MOST;
use crate::multicast;
use crate::time::Lead;
use crate::tone::Kind;
use serde_json::Value;

/// What an output plays.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Source { Off, Mac, Tone }

#[derive(Clone, PartialEq, Debug)]
pub enum Order {
    /// Whether we are on the network at all.
    On(bool),
    Name(String),
    /// ns
    Latency(u32),
    /// Hz
    Rate(u32),
    /// In each direction, one of device::CHANNELS.
    /// How many of each direction; None: as many as now.
    Channels { outs: Option<u16>, ins: Option<u16> },
    /// Whether we send, and whether we receive.
    Transmit(bool),
    Receive(bool),
    /// Interfaces of network A and B; empty: none.
    Networks([String; 2]),
    /// Inputs from 0, and channel and unit that each gets; None: nothing.
    Subscribe(Vec<(usize, Option<(String, String)>)>),
    /// Multicast flows to make, and the numbers of those to end.
    Multicast { make: multicast::Wish, end: Vec<u16> },
    /// Outputs from 0.
    Play(Vec<usize>, Source),
    /// What is not given stays.
    Tone { kind: Option<Kind>, hz: Option<f64>, dbfs: Option<f64> },
    /// Whether we may lead the clock.
    Lead(Lead),
    /// A controller has set or cleared "preferred leader".
    Preferred(bool),
    /// Whether a controller may change the addresses of our interfaces; and such a change: network and address.
    RemoteAddress(bool),
    Address(usize, Wish),
    ResetCounts,
}

/// Reads an order of the window (interfaces.md, section 2). The error is a text for people.
pub fn parse(v: &Value) -> Result<Order, String> {
    let (key, value) = v.as_object().and_then(|o| ["input", "output"].iter().find_map(|k| o.get_key_value(*k)).or_else(|| o.iter().next())).ok_or("an order is an object")?;
    // Both in one order, so that the audio is interrupted once.
    if let Some(o) = v.as_object().filter(|o| o.contains_key("channels_out") || o.contains_key("channels_in")) {
        let one = |k: &str| o.get(k).map(|n| n.as_u64().and_then(|n| u16::try_from(n).ok()).ok_or(format!("{k}: {n} is not possible"))).transpose();
        return Ok(Order::Channels { outs: one("channels_out")?, ins: one("channels_in")? });
    }
    let wrong = || format!("{key}: {value} is not possible");
    let number = || value.as_u64().ok_or_else(wrong);
    let text = |v: &Value| v.as_str().map(String::from).ok_or_else(wrong);
    Ok(match key.as_str() {
        "on" => Order::On(value.as_bool().ok_or_else(wrong)?),
        "transmit" => Order::Transmit(value.as_bool().ok_or_else(wrong)?),
        "receive" => Order::Receive(value.as_bool().ok_or_else(wrong)?),
        "name" => Order::Name(text(value)?),
        "rate" => Order::Rate(number()?.try_into().map_err(|_| wrong())?),
        "latency_ms" => Order::Latency(number()?.checked_mul(1_000_000).and_then(|n| n.try_into().ok()).ok_or_else(wrong)?),
        "networks" => match value.as_array().map(Vec::as_slice) { Some([a, b]) => Order::Networks([text(a)?, text(b)?]), _ => return Err(wrong()) },
        "output" => {
            let all = match number()? as usize { 0 => (0..MOST).collect(), n @ 1..=MOST => vec![n - 1], _ => return Err(wrong()) };
            Order::Play(all, match v["source"].as_str() { Some("off") => Source::Off, Some("mac") => Source::Mac, Some("tone") => Source::Tone, _ => return Err("source: mac, tone or off".into()) })
        }
        "input" => {
            let n = number()? as usize;
            if !(1..=MOST).contains(&n) { return Err(wrong()); }
            let from = match &v["from"] {
                Value::Null => None,
                f => Some((text(&f["channel"])?, text(&f["unit"])?)).filter(|(c, u)| !c.is_empty() && !u.is_empty()),
            };
            Order::Subscribe(vec![(n - 1, from)])
        }
        "tone" => Order::Tone {
            kind: match value["kind"].as_str() { None => None, Some("sine") => Some(Kind::Sine), Some("pink") => Some(Kind::Pink), _ => return Err("kind: sine or pink".into()) },
            hz: value["hz"].as_f64(),
            dbfs: value["dbfs"].as_f64(),
        },
        "lead" => Order::Lead(match value.as_str() { Some("never") => Lead::Never, Some("auto") => Lead::Auto, Some("prefer") => Lead::Prefer, _ => return Err("lead: never, auto or prefer".into()) }),
        "remote_address" => Order::RemoteAddress(value.as_bool().ok_or_else(wrong)?),
        "reset_counts" => Order::ResetCounts,
        _ => return Err(format!("{key}: no such order")),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(t: &str) -> Result<Order, String> { parse(&serde_json::from_str(t).unwrap()) }

    #[test]
    fn reads_every_order_of_the_contract() {
        for (t, o) in [
            (r#"{"on":false}"#, Order::On(false)),
            (r#"{"name":"STAGE-1"}"#, Order::Name("STAGE-1".into())),
            (r#"{"transmit":false}"#, Order::Transmit(false)),
            (r#"{"receive":true}"#, Order::Receive(true)),
            (r#"{"rate":48000}"#, Order::Rate(48000)),
            (r#"{"channels_out":16}"#, Order::Channels { outs: Some(16), ins: None }),
            (r#"{"channels_in":3,"channels_out":64}"#, Order::Channels { outs: Some(64), ins: Some(3) }),
            (r#"{"latency_ms":2}"#, Order::Latency(2_000_000)),
            (r#"{"networks":["en7",""]}"#, Order::Networks(["en7".into(), "".into()])),
            (r#"{"output":1,"source":"tone"}"#, Order::Play(vec![0], Source::Tone)),
            (r#"{"source":"off","output":0}"#, Order::Play((0..MOST).collect(), Source::Off)),
            (r#"{"tone":{"kind":"pink","hz":440,"dbfs":-30}}"#, Order::Tone { kind: Some(Kind::Pink), hz: Some(440.0), dbfs: Some(-30.0) }),
            (r#"{"tone":{"dbfs":-30}}"#, Order::Tone { kind: None, hz: None, dbfs: Some(-30.0) }),
            (r#"{"input":3,"from":{"channel":"01","unit":"SD16-1"}}"#, Order::Subscribe(vec![(2, Some(("01".into(), "SD16-1".into())))])),
            (r#"{"input":16,"from":null}"#, Order::Subscribe(vec![(15, None)])),
            (r#"{"lead":"prefer"}"#, Order::Lead(Lead::Prefer)),
            (r#"{"remote_address":true}"#, Order::RemoteAddress(true)),
            (r#"{"reset_counts":true}"#, Order::ResetCounts),
        ] { assert_eq!(read(t), Ok(o), "{t}"); }
    }

    #[test]
    fn says_what_is_wrong() {
        for t in [r#"{}"#, "[]", r#"{"rate":-1}"#, r#"{"channels_out":70000}"#, r#"{"channels_in":"x"}"#, r#"{"channels":4}"#, r#"{"latency_ms":18446744073709551615}"#, r#"{"networks":["a"]}"#, r#"{"output":65,"source":"mac"}"#, r#"{"output":1}"#, r#"{"input":0}"#, r#"{"tone":{"kind":"x"}}"#, r#"{"fly":1}"#, "3"] {
            assert!(read(t).is_err(), "{t}");
        }
    }
}
