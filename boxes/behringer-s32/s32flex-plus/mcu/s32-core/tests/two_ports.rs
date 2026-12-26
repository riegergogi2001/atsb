// Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
//! Cables pulled and put back while streams run: the whole control loop with a clock of
//! milliseconds, a switch that is a LAG or not, and three streams of which two fit on a port.

mod mock;
use mock::*;

use s32_core::app::S32App;
use s32_core::fpga::{LinkStatus, Port, PortMode};
use s32_core::identity::DsproS32;
use s32_core::lag::{FIRST_LINK_MS, HEARD_MS, REPROBE_MS};
use soundflex_protocol::header::*;

const A: PortMode = PortMode::Single(Port::A);
const B: PortMode = PortMode::Single(Port::B);
const DUAL_A: PortMode = PortMode::Dual(Port::A);
const DUAL_B: PortMode = PortMode::Dual(Port::B);

/// What both cables go into.
#[derive(Clone, Copy, PartialEq)]
enum Switch {
    Lag,
    /// Floods our probe back at the other port.
    Plain,
}

struct Box32 {
    app: S32App,
    fpga: MockFpga,
    board: MockBoard,
    switch: Switch,
    /// SoundGrid is spoken in the network behind port A and B.
    speaks: [bool; 2],
}

impl Box32 {
    fn new(switch: Switch) -> Self {
        let mut b = Self { app: S32App::new_const(), fpga: MockFpga::new(), board: MockBoard::new(), switch, speaks: [true; 2] };
        b.board.ms = 1;
        b.fpga.links = LinkStatus { a_up: false, b_up: false };
        b.app.init(DsproS32::new(OUR_MAC), OUR_MAC, &mut b.fpga, &mut b.board);
        b
    }

    fn links(&mut self, a_up: bool, b_up: bool) {
        self.fpga.links = LinkStatus { a_up, b_up };
    }

    /// Runs for `ms`, a turn of the loop each.
    fn run(&mut self, ms: u32) {
        for _ in 0..ms {
            self.board.ms += 1;
            self.fpga.tick += 49_152;
            self.fpga.tx_sent.clear();
            self.app.poll(&mut self.fpga, &mut self.board);
            let both = self.fpga.links.a_up && self.fpga.links.b_up;
            for (desc, frame) in self.fpga.tx_sent.clone() {
                assert!(self.fpga.mode.can_tx(desc.port), "a frame for a port that does not send");
                if both && self.switch == Switch::Plain && frame[12..14] == [0x88, 0xB5] && self.fpga.mode.can_rx(desc.port.other()) {
                    self.fpga.push_rx(desc.port.other(), frame);
                }
            }
            if self.board.ms % 100 == 0 {
                self.hello();
            }
        }
    }

    /// The controller asks something ten times a second, at the port that we send from.
    fn hello(&mut self) {
        let port = self.app.port_mode().primary();
        if self.fpga.links.up(port) && self.speaks[port as usize] {
            let f = make_frame(CTRL_MAC, OUR_MAC, ctrl_hdr(SVC_CLOCK, SVC_VER_CLOCK, OP_CLOCK_GET_STATUS, 900), &[]);
            self.fpga.push_rx(port, f);
        }
    }

    fn ask(&mut self, svc: u16, ver: u16, op: u8, cookie: u32, body: &[u8]) {
        let port = self.app.port_mode().primary();
        self.fpga.push_rx(port, make_frame(CTRL_MAC, OUR_MAC, ctrl_hdr(svc, ver, op, cookie), body));
        self.fpga.tx_sent.clear();
        self.board.ms += 1;
        self.fpga.tick += 49_152;
        self.app.poll(&mut self.fpga, &mut self.board);
        assert_eq!(&find_reply(&self.fpga, cookie)[..4], &STATUS_OK.to_le_bytes());
    }

    /// Three streams to three units, 8 samples a packet: 32, 16 and 8 channels, 97 Mbit/s.
    fn start_streams(&mut self) {
        self.ask(SVC_DEV, SVC_VER_DEV, OP_DEV_CLAIM, 10, &[]);
        let token = 0x1234_5678u32;
        let mut b = Vec::new();
        for v in [1u32, token, 48_000] {
            b.extend_from_slice(&v.to_le_bytes());
        }
        b.extend_from_slice(&OUR_MAC.0);
        b.extend_from_slice(&[0; 2]);
        b.extend_from_slice(&[0x22; 16]);
        b.extend_from_slice(&1u32.to_le_bytes());
        for v in [3u16, 0] {
            b.extend_from_slice(&v.to_le_bytes());
        }
        for (i, channels) in [32u16, 16, 8].into_iter().enumerate() {
            b.extend_from_slice(&[0, 0x22, 0x33, 0x44, 0x55, i as u8]);
            for v in [i as u16, 7 + i as u16, 4, 8, 32, 0, channels] {
                b.extend_from_slice(&v.to_le_bytes());
            }
            for ch in 0..channels {
                b.extend_from_slice(&ch.to_le_bytes());
            }
        }
        self.ask(SVC_STREAM, SVC_VER_STREAM, OP_STREAM_SET_CONFIG, 11, &b);
        let mut act = token.to_le_bytes().to_vec();
        act.extend_from_slice(&0u32.to_le_bytes());
        self.ask(SVC_STREAM, SVC_VER_STREAM, OP_STREAM_ACTIVATE_CONFIG, 12, &act);
        self.run(1);
    }

    /// The port of each of the three streams, by its place in the table; None: refused.
    fn ports(&self) -> [Option<Port>; 3] {
        assert!(self.fpga.tx_streams[3..].iter().all(|s| !s.enable));
        core::array::from_fn(|i| {
            let s = &self.fpga.tx_streams[i];
            assert!(!s.enable || s.dst_stream_id == 7 + i as u16, "a stream has changed its slot");
            s.enable.then_some(s.port)
        })
    }
}

/// Both cables in, time for the probe to come back or not.
fn running(switch: Switch) -> Box32 {
    let mut b = Box32::new(switch);
    b.links(true, true);
    b.run(600);
    b.start_streams();
    b
}

#[test]
fn a_pulled_goes_to_b_in_one_turn_and_stays_there() {
    let mut b = running(Switch::Plain);
    assert_eq!(b.fpga.mode, A);
    assert_eq!(b.ports(), [Some(Port::A), Some(Port::A), None], "80.6 of 84.5 Mbit/s are in use");
    let swaps = b.fpga.swaps;
    b.links(false, true);
    b.run(1);
    assert_eq!(b.fpga.mode, B);
    assert_eq!(b.ports(), [Some(Port::B), Some(Port::B), None]);
    assert!(b.fpga.tx_sent.iter().any(|(d, f)| d.port == Port::B && f[..6] == [0xFF; 6]), "the switches hear where we are");
    assert_eq!((b.fpga.swaps, b.fpga.port_swaps), (swaps, 1), "the queues are left alone");

    // The cable comes back, its switch port may be blocked for long: nothing moves.
    b.links(true, true);
    for _ in 0..40_000 {
        b.run(1);
        assert_eq!(b.fpga.mode.primary(), Port::B);
        assert_eq!(b.ports(), [Some(Port::B), Some(Port::B), None]);
    }
    assert_eq!(b.fpga.port_swaps, 1, "looking for a LAG every 10 s swaps nothing");
    b.links(true, false);
    b.run(1);
    assert_eq!(b.fpga.mode, A);
    assert_eq!(b.app.lag.changes(), 2);
}

#[test]
fn a_loose_cable_makes_one_change() {
    let mut b = running(Switch::Plain);
    for i in 0..200 {
        b.links(i % 2 == 1, true);
        b.run(7);
    }
    assert_eq!(b.app.lag.changes(), 1);
    assert_eq!(b.fpga.mode.primary(), Port::B);
}

#[test]
fn with_a_lag_the_streams_share_the_ports_and_are_put_together_again() {
    let mut b = running(Switch::Lag);
    assert_eq!(b.fpga.mode, DUAL_A);
    let shared = [Some(Port::A), Some(Port::A), Some(Port::B)];
    assert_eq!(b.ports(), shared);
    // B away: what A carries is not touched, the third does not fit.
    b.links(true, false);
    b.run(1);
    assert_eq!((b.fpga.mode, b.ports()), (A, [Some(Port::A), Some(Port::A), None]));
    assert_eq!(b.app.stats.rejected_streams, 1);
    // Back: it comes again by itself.
    b.links(true, true);
    b.run(600);
    assert_eq!((b.fpga.mode, b.ports()), (DUAL_A, shared));
    // A away: the first two go to B, the third waits.
    b.links(false, true);
    b.run(1);
    assert_eq!((b.fpga.mode, b.ports()), (B, [Some(Port::B), Some(Port::B), None]));
    // Back: the two stay on B, the third takes the room on A.
    b.links(true, true);
    b.run(600);
    assert_eq!((b.fpga.mode, b.ports()), (DUAL_B, [Some(Port::B), Some(Port::B), Some(Port::A)]));
    let swaps = b.fpga.port_swaps;
    b.run(3 * REPROBE_MS);
    assert_eq!(b.fpga.port_swaps, swaps);
}

#[test]
fn power_on() {
    // Only B: after 4 s, not before.
    let mut b = Box32::new(Switch::Plain);
    b.links(false, true);
    b.run(FIRST_LINK_MS - 1);
    assert_eq!(b.fpga.mode, A);
    b.run(2);
    assert_eq!(b.fpga.mode, B);
    // The switch of A starts later than that of B: A it is.
    let mut b = Box32::new(Switch::Plain);
    b.links(false, true);
    b.run(3_000);
    b.links(true, true);
    b.run(10_000);
    assert_eq!((b.fpga.mode, b.app.lag.changes()), (A, 0));
}

#[test]
fn b_in_a_foreign_network_is_left_once() {
    let mut b = running(Switch::Plain);
    b.speaks = [true, false];
    b.links(false, true);
    b.run(20_000);
    assert_eq!(b.fpga.mode, B, "A has no link: nothing better there");
    b.links(true, true);
    b.run(HEARD_MS);
    assert_eq!(b.fpga.mode.primary(), Port::A);
    // Nobody speaks anywhere: no swinging.
    b.speaks = [false; 2];
    b.run(60_000);
    assert_eq!((b.fpga.mode.primary(), b.app.lag.changes()), (Port::A, 2));
}

#[test]
fn both_away_and_back() {
    let mut b = running(Switch::Plain);
    b.links(false, false);
    b.run(5_000);
    assert_eq!((b.fpga.mode, b.ports()), (A, [Some(Port::A), Some(Port::A), None]));
    b.links(false, true);
    b.run(1);
    assert_eq!((b.fpga.mode, b.ports()), (B, [Some(Port::B), Some(Port::B), None]));
}

#[test]
fn a_probe_that_was_not_sent_proves_nothing() {
    let mut b = Box32::new(Switch::Plain);
    b.fpga.tx_busy = true;
    b.links(true, true);
    b.run(2_000);
    assert_eq!(b.fpga.mode, PortMode::Probe(Port::A));
    b.fpga.tx_busy = false;
    b.run(1_000);
    assert_eq!(b.fpga.mode, A);
}

#[test]
fn a_table_that_waits_for_its_time_is_swapped_in_whole() {
    let mut b = running(Switch::Plain);
    b.fpga.active_token = 0; // as if the time of the activation were still to come
    let swaps = b.fpga.swaps;
    b.links(false, true);
    b.run(1);
    assert_eq!((b.fpga.mode, b.fpga.swaps, b.fpga.port_swaps), (B, swaps + 1, 0));
}

#[test]
fn broadcasts_count_once_in_a_plain_switch_and_at_either_port_in_a_lag() {
    let hello = || make_frame(CTRL_MAC, OUR_MAC, ctrl_hdr(SVC_CLOCK, SVC_VER_CLOCK, OP_CLOCK_GET_STATUS, 901), &[]);
    for (switch, answers) in [(Switch::Plain, 0), (Switch::Lag, 1)] {
        let mut b = running(switch);
        b.fpga.push_rx(Port::B, hello());
        b.fpga.tx_sent.clear();
        b.board.ms += 1;
        b.app.poll(&mut b.fpga, &mut b.board);
        let n = b.fpga.tx_sent.iter().filter(|(_, f)| f[12..14] == [0x89, 0x08]).count();
        assert_eq!(n, answers);
    }
}
