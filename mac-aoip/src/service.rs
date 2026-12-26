// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The unit as a service: with the settings of the last time, and orders of the window. It runs without an interface, without a driver and without anybody looking.
use crate::card::Card;
use crate::net;
use crate::panel::Panel;
use crate::order::{self, Order};
use crate::settings::Settings;
use crate::shared::Shared;
use crate::unit::Unit;
use serde_json::json;
use std::io;
use std::path::PathBuf;

/// The window gets a state so often, ns.
const TOLD: i64 = 100_000_000;
/// Changes are written at most so often: somebody may be turning a knob.
const KEPT: i64 = 1_000_000_000;

pub struct Service { unit: Unit, panel: Panel, file: PathBuf, kept: Settings, next: [i64; 2] }

impl Service {
    /// `folder`: for settings and patches; `socket`: for the window; `card`: we are the service that launchd has started, and the driver will ask for our memory.
    pub fn new(folder: PathBuf, socket: PathBuf, ports_moved: u16, card: bool) -> io::Result<Service> {
        let file = folder.join("settings.json");
        let kept = Settings::load(&file);
        let mut unit = Unit::new(&kept, ports_moved, Some(folder.join("inputs.patches")))?;
        if card {
            let memory = Shared::create().ok_or_else(|| io::Error::other("no memory for the driver"))?;
            unit.use_card(Card::new(memory));
            memory.serve()?;
        }
        // Written at once: the address of the unit was made just now, if this is the first start.
        kept.save(&file)?;
        Ok(Service { unit, panel: Panel::open(&socket)?, file, kept, next: [0; 2] })
    }

    /// One turn of everything.
    pub fn turn(&mut self) {
        self.unit.turn(&self.panel.descriptors(), if self.panel.is_watched() { 25 } else { 50 });
        let (orders, came) = self.panel.read();
        for s in &orders {
            let allowed = |o: Order| if s.admin || o != Order::RemoteAddress(true) { Ok(o) } else { Err("Only an administrator of this Mac can allow that.".to_string()) };
            if let Err(e) = order::parse(&s.order).and_then(allowed).and_then(|o| self.unit.order(o)) { self.panel.tell(Some(s.whom), &json!({ "error": e })); }
        }
        let now = net::now();
        if self.panel.is_watched() && (came || !orders.is_empty() || now >= self.next[0]) {
            self.next[0] = now + TOLD;
            let state = self.unit.state(self.driver());
            self.panel.tell(None, &state);
        }
        if now >= self.next[1] {
            self.next[1] = now + KEPT;
            self.keep();
        }
    }

    /// Saves the settings if they are others now.
    fn keep(&mut self) {
        let s = self.unit.settings();
        if s == self.kept { return; }
        if let Err(e) = s.save(&self.file) { eprintln!("the settings could not be saved: {e}"); }
        self.kept = s;
    }

    /// What the driver is doing, as it says itself.
    fn driver(&self) -> &'static str {
        match &self.unit.card { Some(c) if !c.has_driver() => "away", Some(c) if c.is_running() => "running", Some(_) => "ready", None => "away" }
    }

    /// Leaves the network, and keeps what was changed last.
    pub fn leave(&mut self) {
        self.unit.leave();
        self.keep();
    }
}
