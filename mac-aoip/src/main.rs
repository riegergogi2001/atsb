// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! ATSB VSC, the program: as a service with settings and a socket for the window, or at a terminal with orders on standard input and a status line every 5 s.
use atsb_aoip::device::MOST;
use atsb_aoip::net;
use atsb_aoip::order::{Order, Source};
use atsb_aoip::patches;
use atsb_aoip::service::Service;
use atsb_aoip::settings::Settings;
use atsb_aoip::time::Lead;
use atsb_aoip::tone::Kind;
use atsb_aoip::unit::Unit;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::time::{Duration, Instant};

const USAGE: &str = "atsb-aoip --service [--folder FOLDER] [--control SOCKET]
atsb-aoip --interfaces A [B] [--name NAME] [--rate 48000|96000]
Orders on standard input: tone 1|all on|off, input NAME|off, mac on|off, output NAME|off, patch 1 CHANNEL@UNIT|off, hz 1000, level -40, sine, pink, rate 48000, channels OUT IN, transmit on|off, receive on|off, lead never|auto|prefer, name NAME, quit";

static ENDED: AtomicBool = AtomicBool::new(false);
extern "C" fn end(_: libc::c_int) { ENDED.store(true, Ordering::Relaxed); }

struct Arguments { interfaces: [String; 2], name: String, rate: u32, moved: u16, service: bool, folder: String, socket: String }

fn arguments() -> Option<Arguments> {
    let mut a = Arguments { interfaces: Default::default(), name: atsb_aoip::device::MODEL.into(), rate: 96000, moved: 0, service: false, folder: "/Library/Application Support/ATSB AoIP".into(), socket: "/var/run/atsb-aoip/control.sock".into() };
    let mut given = std::env::args().skip(1).peekable();
    while let Some(w) = given.next() {
        match w.as_str() {
            "--interfaces" => {
                a.interfaces[0] = given.next()?;
                if let Some(b) = given.next_if(|b| !b.starts_with('-')) { a.interfaces[1] = b; }
            }
            "--name" => a.name = given.next()?,
            "--rate" => a.rate = given.next()?.parse().ok()?,
            "--service" => a.service = true,
            "--folder" => a.folder = given.next()?,
            "--control" => a.socket = given.next()?,
            "--test-ports" => a.moved = given.next()?.parse().ok().filter(|m| *m < 40000)?,          // tests/whole_program.py only
            _ => return None,
        }
    }
    (a.service || !a.interfaces[0].is_empty()).then_some(a)
}

/// Says why an order was not carried out.
fn say(r: Result<(), String>) { if let Err(e) = r { println!("{e}"); } }

/// Carries an order out. False: it is none.
fn obey(unit: &mut Unit, line: &str) -> bool {
    let all = |unit: &mut Unit, f: &dyn Fn(&mut atsb_aoip::sender::Play)| (0..MOST).for_each(|c| unit.play(c, f));
    let words: Vec<&str> = line.split_whitespace().collect();
    match words[..] {
        ["tone", which, state @ ("on" | "off")] => match (which, which.parse::<usize>()) {
            ("all", _) => all(unit, &|p| p.on = state == "on"),
            (_, Ok(c @ 1..=MOST)) => unit.play(c - 1, |p| p.on = state == "on"),
            _ => return false,
        },
        // The name may have spaces.
        ["input", ref n @ ..] if !n.is_empty() => {
            let n = n.join(" ");
            if let Err(e) = unit.listen((n != "off").then_some(&n)) { println!("{e}"); }
        }
        ["output", ref n @ ..] if !n.is_empty() => {
            let n = n.join(" ");
            if let Err(e) = unit.play_into((n != "off").then_some(&n)) { println!("{e}"); }
        }
        // The last @: a channel may have one in its name, a unit may not.
        ["patch", i, ref n @ ..] if !n.is_empty() => match (i.parse::<usize>(), n.join(" ")) {
            (Ok(i @ 1..=MOST), n) => match (n.as_str(), n.rsplit_once('@')) {
                ("off", _) => say(unit.order(Order::Subscribe(vec![(i - 1, None)]))),
                (_, Some((c, u))) => say(unit.order(Order::Subscribe(vec![(i - 1, Some((c.into(), u.into())))]))),
                _ => return false,
            },
            _ => return false,
        },
        ["mac", state @ ("on" | "off")] => all(unit, &|p| p.mac = state == "on"),
        ["hz", v] => match v.parse() { Ok(v) => all(unit, &|p| p.hz = v), _ => return false },
        ["level", v] => match v.parse() { Ok(v) => all(unit, &|p| p.dbfs = v), _ => return false },
        ["sine"] => all(unit, &|p| p.kind = Kind::Sine),
        ["pink"] => all(unit, &|p| p.kind = Kind::Pink),
        ["rate", v] => match v.parse() { Ok(v) => say(unit.order(Order::Rate(v))), _ => return false },
        ["channels", outs, ins] => match (outs.parse(), ins.parse()) { (Ok(o), Ok(i)) => say(unit.order(Order::Channels { outs: Some(o), ins: Some(i) })), _ => return false },
        ["transmit", v @ ("on" | "off")] => say(unit.order(Order::Transmit(v == "on"))),
        ["receive", v @ ("on" | "off")] => say(unit.order(Order::Receive(v == "on"))),
        ["lead", v @ ("never" | "auto" | "prefer")] => say(unit.order(Order::Lead(match v { "never" => Lead::Never, "auto" => Lead::Auto, _ => Lead::Prefer }))),
        ["name", v] => say(unit.order(Order::Name(v.into()))),
        ["quit"] => ENDED.store(true, Ordering::Relaxed),
        [] => {}
        _ => return false,
    }
    true
}

fn main() {
    let Some(a) = arguments() else {
        eprintln!("{USAGE}");
        std::process::exit(2);
    };
    let fail = |e: String| -> ! {
        eprintln!("{e}");
        std::process::exit(1);
    };
    // SAFETY: the handler only sets a flag.
    unsafe { for s in [libc::SIGINT, libc::SIGTERM] { libc::signal(s, end as extern "C" fn(libc::c_int) as libc::sighandler_t); } }
    if a.service {
        let mut s = Service::new(a.folder.into(), a.socket.into(), a.moved, a.moved == 0).unwrap_or_else(|e| fail(e.to_string()));
        while !ENDED.load(Ordering::Relaxed) { s.turn(); }
        return s.leave();
    }
    let Some(i) = net::interface(&a.interfaces[0]) else { fail(format!("{}: no such interface, or no cable in it", a.interfaces[0])) };
    let mut set = Settings { name: a.name.clone(), mac: i.mac, rate: a.rate, networks: a.interfaces, ..Settings::default() };
    // At a terminal nothing sounds that was not asked for.
    set.sources = set.sources.map(|_| Source::Off);
    // A test beside a running unit leaves its patches alone.
    let mut unit = Unit::new(&set, a.moved, patches::file(&a.name).filter(|_| a.moved == 0)).unwrap_or_else(|e| fail(e.to_string()));
    let (tx, orders) = mpsc::channel();
    // Ends with standard input; the unit goes on without it.
    std::thread::spawn(move || std::io::stdin().lines().map_while(Result::ok).try_for_each(|l| tx.send(l)));
    let mut said = Instant::now();
    while !ENDED.load(Ordering::Relaxed) {
        unit.turn(&[], 50);
        while let Ok(l) = orders.try_recv() { if !obey(&mut unit, &l) { println!("{USAGE}"); } }
        if said.elapsed() >= Duration::from_secs(5) {
            said = Instant::now();
            println!("{}", unit.status());
        }
    }
    unit.leave();
    println!("{}", unit.status());
}
