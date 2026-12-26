// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
//! Which port is in use, and whether both are.
//!
//! **One port leads** (`active`): control, clock and as much audio as fits go through it.
//! It changes when it has lost its link and the other one has one, and does not go back by
//! itself when the cable returns. A returned cable is worth nothing yet: its switch port may
//! be blocked for half a minute (spanning tree), and a loose one would make the audio swing
//! to and fro. Two exceptions: after power-on port B waits for port A (`FIRST_LINK_MS`), and
//! a port on which no SoundGrid is heard is left once for the other (`HEARD_MS`).
//!
//! **Both ports** carry audio when they are members of a static LAG. With both links up, the
//! port that leads broadcasts a short probe (local experimental EtherType `0x88B5`). A switch
//! that is *not* configured as a static LAG floods it back out of the second member, so
//! seeing our own nonce on the other port means "plain switch": one port only. No echo within
//! the window is taken for a LAG and unlocks dual-port scheduling. The probe repeats periodically and after every
//! link change. No echo also comes from a second network, or from a switch port that is still
//! blocked. Only streams that would be refused otherwise go to the second port then.

use crate::fpga::{LinkStatus, Port, PortMode};

pub const PROBE_ETHERTYPE: u16 = 0x88B5;
pub const PROBE_MAGIC: [u8; 6] = *b"S32LAG";
/// Probe frames per probe round and spacing between them.
pub const PROBE_BURST: u8 = 3;
pub const PROBE_SPACING_MS: u32 = 50;
/// Silence after the last probe that confirms a LAG.
pub const PROBE_WINDOW_MS: u32 = 300;
/// Re-probe interval while running dual or after a loop was detected.
pub const REPROBE_MS: u32 = 10_000;
/// After power-on: how long port B alone must have a link before it is used.
pub const FIRST_LINK_MS: u32 = 4_000;
/// How long a port may be without SoundGrid after a change to it, if the other has a link.
pub const HEARD_MS: u32 = 3_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LagState {
    /// Fewer than two links: no probing.
    Single,
    /// `keep_dual`: periodic re-probe of a running LAG keeps dual-port TX meanwhile.
    Probing { sent: u8, last_ms: u32, keep_dual: bool },
    /// Static LAG confirmed.
    Dual { since_ms: u32 },
    /// Our probe came back: plain switch, single port only.
    Loop { since_ms: u32 },
}

/// Build one probe frame into `out` (returns the frame length, 60 bytes).
pub fn encode_probe(src: [u8; 6], nonce: u32, out: &mut [u8]) -> Option<usize> {
    if out.len() < 60 {
        return None;
    }
    out[..60].fill(0);
    out[0..6].fill(0xFF);
    out[6..12].copy_from_slice(&src);
    out[12..14].copy_from_slice(&PROBE_ETHERTYPE.to_be_bytes());
    out[14..20].copy_from_slice(&PROBE_MAGIC);
    out[20..24].copy_from_slice(&nonce.to_le_bytes());
    Some(60)
}

/// Parse a probe frame, returning `(source MAC, nonce)`.
pub fn decode_probe(frame: &[u8]) -> Option<([u8; 6], u32)> {
    if frame.len() < 24 || frame[12..14] != PROBE_ETHERTYPE.to_be_bytes() || frame[14..20] != PROBE_MAGIC {
        return None;
    }
    let mut src = [0u8; 6];
    src.copy_from_slice(&frame[6..12]);
    Some((src, u32::from_le_bytes([frame[20], frame[21], frame[22], frame[23]])))
}

#[derive(Clone, Debug)]
pub struct LagSupervisor {
    state: LagState,
    links: LinkStatus,
    active: Port,
    /// `active` has had a link since power-on.
    had_link: bool,
    /// Since when only the other port has one, before that.
    alone_since: Option<u32>,
    /// When `active` was changed, while no SoundGrid has been heard on it since.
    unheard_since: Option<u32>,
    /// The last look for a LAG has found a plain switch.
    plain: bool,
    nonce: u32,
    loops_seen: u32,
    changes: u32,
}

impl LagSupervisor {
    pub const fn new() -> Self {
        Self {
            state: LagState::Single,
            links: LinkStatus { a_up: false, b_up: false },
            active: Port::A,
            had_link: false,
            alone_since: None,
            unheard_since: None,
            plain: false,
            nonce: 0x5332_0000,
            loops_seen: 0,
            changes: 0,
        }
    }

    pub const fn state(&self) -> LagState {
        self.state
    }

    pub const fn loops_seen(&self) -> u32 {
        self.loops_seen
    }

    /// Both cables are known to be in one switch without a LAG.
    pub const fn plain_switch(&self) -> bool {
        self.plain
    }

    /// How often the port that leads has changed.
    pub const fn changes(&self) -> u32 {
        self.changes
    }

    /// Current port mode for the scheduler and the FPGA port enables.
    pub fn mode(&self) -> PortMode {
        match self.state {
            LagState::Dual { .. } | LagState::Probing { keep_dual: true, .. } => PortMode::Dual(self.active),
            LagState::Probing { .. } => PortMode::Probe(self.active),
            LagState::Single | LagState::Loop { .. } => PortMode::Single(self.active),
        }
    }

    fn start_probe(&mut self, now_ms: u32, keep_dual: bool, send: &mut impl FnMut(Port, u32) -> bool) {
        self.nonce = self.nonce.wrapping_add(1);
        let sent = u8::from(send(self.active, self.nonce));
        self.state = LagState::Probing { sent, last_ms: now_ms, keep_dual };
    }

    /// The other port leads from now on.
    fn change(&mut self, now_ms: u32, unheard: bool) {
        self.active = self.active.other();
        self.had_link = true;
        self.unheard_since = unheard.then_some(now_ms);
        self.changes = self.changes.wrapping_add(1);
        self.state = LagState::Single;
    }

    /// Whether the other port has to lead: `links` are those of now.
    fn choose(&mut self, now_ms: u32, links: LinkStatus) {
        let (up, other) = (links.up(self.active), links.up(self.active.other()));
        if up {
            self.had_link = true;
            self.alone_since = None;
            if other && self.unheard_since.is_some_and(|t| now_ms.wrapping_sub(t) >= HEARD_MS) {
                // Once: with nothing to hear on either, it would swing for ever.
                self.change(now_ms, false);
            }
        } else if !other {
            self.alone_since = None;
        } else {
            let since = *self.alone_since.get_or_insert(now_ms);
            if self.had_link || now_ms.wrapping_sub(since) >= FIRST_LINK_MS {
                self.alone_since = None;
                self.change(now_ms, true);
            }
        }
    }

    /// SoundGrid has come in at `port`.
    pub fn heard(&mut self, port: Port) {
        if port == self.active {
            self.unheard_since = None;
        }
    }

    /// Advance the supervisor; `send(port, nonce)` transmits one probe.
    pub fn poll(&mut self, now_ms: u32, links: LinkStatus, send: &mut impl FnMut(Port, u32) -> bool) -> PortMode {
        let changed = links != self.links;
        self.links = links;
        self.plain &= !changed;
        let was = self.active;
        self.choose(now_ms, links);
        if !(links.a_up && links.b_up) {
            self.state = LagState::Single;
            if self.active != was {
                // Any broadcast of ours tells the switches where we are now.
                self.nonce = self.nonce.wrapping_add(1);
                send(self.active, self.nonce);
            }
            return self.mode();
        }
        match self.state {
            LagState::Single => self.start_probe(now_ms, false, send),
            _ if changed => self.start_probe(now_ms, false, send),
            LagState::Probing { sent, last_ms, keep_dual } => {
                let dt = now_ms.wrapping_sub(last_ms);
                if sent < PROBE_BURST {
                    // One that found the transmitter busy does not count: silence after it proves nothing.
                    if dt >= PROBE_SPACING_MS {
                        let sent = sent + u8::from(send(self.active, self.nonce));
                        self.state = LagState::Probing { sent, last_ms: now_ms, keep_dual };
                    }
                } else if dt >= PROBE_WINDOW_MS {
                    self.state = LagState::Dual { since_ms: now_ms };
                    self.plain = false;
                }
            }
            LagState::Dual { since_ms } | LagState::Loop { since_ms } => {
                if now_ms.wrapping_sub(since_ms) >= REPROBE_MS {
                    // Re-probing a running LAG must not migrate streams: it stays dual
                    // unless the probe actually loops back.
                    let keep_dual = matches!(self.state, LagState::Dual { .. });
                    self.start_probe(now_ms, keep_dual, send);
                }
            }
        }
        self.mode()
    }

    /// Feed a received probe; returns `true` when it proves a loop.
    pub fn on_probe(&mut self, now_ms: u32, own_mac: [u8; 6], rx_port: Port, frame: &[u8]) -> bool {
        let Some((src, nonce)) = decode_probe(frame) else {
            return false;
        };
        if src != own_mac || rx_port != self.active.other() || nonce != self.nonce || self.state == LagState::Single {
            return false;
        }
        self.loops_seen = self.loops_seen.wrapping_add(1);
        self.state = LagState::Loop { since_ms: now_ms };
        self.plain = true;
        true
    }
}

impl Default for LagSupervisor {
    fn default() -> Self {
        Self::new()
    }
}
