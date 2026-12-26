// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! For tests/against_firmware.py: what the library answers, line by line, without a network.
//! In: `arc HEX`, `cmc HEX`, `record KIND`, `heartbeat`; `rate HZ`, `two 0|1`, `up A B`, `clock 0|1|2|3` (none, heard, locked, leading), `flow PLACE SAMPLES PORT CHANNEL...`. Out: a line in hexadecimal, or -.
use atsb_aoip::{control, device::Device, flows::Flow, records};

fn main() {
    let mac = [2, 0x53, 0x3d, 0xa0, 0x0b, 0xff];
    let mut dev = Device { name: "SD16-a00bff".into(), mac: [mac, [2, 0x53, 0x3d, 0xa0, 0x0b, 0]], rate: 48000, channels_out: 4, channels_in: 4, transmits: true, receives: true, latency_ns: 1_000_000, two_networks: false, sounds: true, groups: vec![], ports_moved: 0 };
    let net = |ip| records::Interface { ip, mask: [255, 255, 255, 0], router: [198, 51, 100, 1], up: true, fixed: false, speed: 100, traffic: [0; 4] };
    let mut s = records::State { networks: [net([169, 254, 7, 9]), net([172, 31, 7, 9])], leader: None, locked: false, leads: false, lead: atsb_aoip::time::Lead::Auto, addresses: false, ppb: -999, peaks: [[253; atsb_aoip::device::MOST]; 2] };
    let mut flows: Vec<Option<Flow>> = vec![None; 8];
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        let w: Vec<&str> = line.split(' ').collect();
        let n = |i: usize| w[i].parse::<u32>().unwrap();
        let hex = |t: &str| (0..t.len() / 2).map(|i| u8::from_str_radix(&t[2 * i..2 * i + 2], 16).unwrap()).collect::<Vec<_>>();
        let out = match w[0] {
            "arc" | "cmc" => control::request(&hex(w[1]), w[0] == "cmc", &dev, [169, 254, 7, 9], &flows, &[const { None }; atsb_aoip::device::MOST]).0,
            "record" => records::record(n(1) as u16, &dev, &s, 0),
            "heartbeat" => Some(records::heartbeat(&dev, &s, 0)),
            "rate" => { (dev.rate, s.ppb) = (n(1), if n(1) == 48000 { -999 } else { -499 }); None }
            "two" => { dev.two_networks = n(1) == 1; None }
            "up" => { (s.networks[0].up, s.networks[1].up) = (n(1) == 1, n(2) == 1); None }
            "clock" => { s.leads = n(1) == 3;
                (s.leader, s.locked) = ((n(1) > 0).then_some(if s.leads { mac } else { [0, 0x1d, 0xc1, 0xa1, 0x72, 0x3c] }), n(1) >= 2); None }
            "flow" => {
                let to = Some(std::net::SocketAddrV4::new([169, 254, 1, 2].into(), n(3) as u16));
                flows[n(1) as usize] = Some(Flow { to: [to, None], samples: n(2) as usize, channels: w[4..].iter().map(|c| c.parse().unwrap()).collect() });
                None
            }
            _ => panic!("{line}"),
        };
        println!("{}", out.map_or("-".into(), |d| d.iter().map(|b| format!("{b:02x}")).collect::<String>()));
    }
}
