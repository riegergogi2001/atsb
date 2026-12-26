// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
//! The board and the gateware of the S32 as the control loop sees them, and the frames
//! of a controller, for the tests beside this folder.
#![allow(dead_code)] // each test file uses its part

use s32_core::app::{Board, MuteState};
use s32_core::fpga::{
    BeaconCfg, FpgaPort, HwRxStream, HwTxStream, LinkStatus, Port, PortMode, RxMeta, TxDesc,
    HW_RX_STREAMS, HW_TX_STREAMS, METER_SLOTS,
};
use s32_core::preamp;
use s32_core::regs::NCO_STEP_NOMINAL;
use soundflex_protocol::eth::{encode_eth_frame, parse_eth_frame, Mac};
use soundflex_protocol::header::{CommonHeader, DEV_PORT_BASE, HEADER_LEN, PROTO_VERSION};

pub const OUR_MAC: Mac = Mac([0x02, 0x67, 0xAA, 0xBB, 0xCC, 0xDD]);
pub const CTRL_MAC: Mac = Mac([0x00, 0x11, 0x22, 0x33, 0x44, 0x55]);
pub const SGS_MAC: Mac = Mac([0x00, 0x22, 0x33, 0x44, 0x55, 0x66]);
pub const HOST_MAC: Mac = Mac([0x00, 0x33, 0x44, 0x55, 0x66, 0x77]);

pub struct MockBoard {
    pub ms: u32,
    pub mute: MuteState,
    pub preamp_writes: u32,
    pub identify: bool,
    pub wd_feeds: u32,
}

impl MockBoard {
    pub fn new() -> Self {
        Self { ms: 0, mute: MuteState::MutedNoClock, preamp_writes: 0, identify: false, wd_feeds: 0 }
    }
}

impl Board for MockBoard {
    fn millis(&mut self) -> u32 { self.ms }
    fn preamp_write(&mut self, _bank: u8, _image: &[u8; preamp::IMAGE_BYTES]) { self.preamp_writes += 1; }
    fn set_mute(&mut self, state: MuteState) { self.mute = state; }
    fn set_identify(&mut self, on: bool) { self.identify = on; }
    fn feed_watchdog(&mut self) { self.wd_feeds += 1; }
}

pub struct MockFpga {
    pub tick: u64,
    pub st: u32,
    pub nco: u32,
    pub rate_hz: u32,
    pub mac: [u8; 6],
    pub mode: PortMode,
    pub links: LinkStatus,
    pub beacon: BeaconCfg,
    pub shadow_token: u32,
    pub active_token: u32,
    pub swaps: u32,
    pub port_swaps: u32,
    pub tx_busy: bool,
    pub last_act_st: Option<u32>,
    pub tx_streams: [HwTxStream; HW_TX_STREAMS],
    pub rx_streams: [HwRxStream; HW_RX_STREAMS],
    pub gains: [(u32, u32); 32],
    pub meters: [u32; METER_SLOTS],
    pub rx_queue: Vec<(RxMeta, Vec<u8>)>,
    pub tx_sent: Vec<(TxDesc, Vec<u8>)>,
    pub st_loads: Vec<(u64, u32)>,
}

impl MockFpga {
    pub fn new() -> Self {
        Self {
            tick: 1_000_000,
            st: 100,
            nco: NCO_STEP_NOMINAL,
            rate_hz: 48_000,
            mac: [0; 6],
            mode: PortMode::Single(Port::A),
            links: LinkStatus { a_up: true, b_up: false },
            beacon: BeaconCfg::OFF,
            shadow_token: 0,
            active_token: 0,
            swaps: 0,
            port_swaps: 0,
            tx_busy: false,
            last_act_st: None,
            tx_streams: [HwTxStream::DISABLED; HW_TX_STREAMS],
            rx_streams: [HwRxStream::DISABLED; HW_RX_STREAMS],
            gains: [(1 << 20, 0); 32],
            meters: [0; METER_SLOTS],
            rx_queue: Vec::new(),
            tx_sent: Vec::new(),
            st_loads: Vec::new(),
        }
    }

    pub fn push_rx(&mut self, port: Port, frame: Vec<u8>) {
        self.rx_queue.push((RxMeta { len: frame.len(), port, ts_tick: self.tick }, frame));
    }
}

impl FpgaPort for MockFpga {
    fn ticks(&mut self) -> u64 { self.tick }
    fn sample_time(&mut self) -> u32 { self.st }
    fn load_sample_time(&mut self, at_tick: u64, st: u32) {
        self.st = st;
        self.st_loads.push((at_tick, st));
    }
    fn rx_pop(&mut self, buf: &mut [u8]) -> Option<RxMeta> {
        if self.rx_queue.is_empty() { return None; }
        let (meta, data) = self.rx_queue.remove(0);
        let n = data.len().min(buf.len());
        buf[..n].copy_from_slice(&data[..n]);
        Some(RxMeta { len: n, ..meta })
    }
    fn tx_send(&mut self, frame: &[u8], desc: TxDesc) -> bool {
        if self.tx_busy { return false; }
        self.tx_sent.push((desc, frame.to_vec()));
        true
    }
    fn set_beacon(&mut self, cfg: BeaconCfg) { self.beacon = cfg; }
    fn set_nco_step(&mut self, step: u32) { self.nco = step; }
    fn set_sample_rate(&mut self, hz: u32) { self.rate_hz = hz; }
    fn read_meters(&mut self, out: &mut [u32; METER_SLOTS]) { out.copy_from_slice(&self.meters); }
    fn rx_fill_error(&mut self) -> Option<i32> { None }
    fn link_status(&mut self) -> LinkStatus { self.links }
    fn set_port_mode(&mut self, mode: PortMode) { self.mode = mode; }
    fn set_mac(&mut self, mac: [u8; 6]) { self.mac = mac; }
    fn set_shadow_token(&mut self, token: u32) { self.shadow_token = token; }
    fn write_tx_stream(&mut self, idx: usize, s: &HwTxStream) { self.tx_streams[idx] = *s; }
    fn write_rx_stream(&mut self, idx: usize, s: &HwRxStream) { self.rx_streams[idx] = *s; }
    fn arm_stream_swap(&mut self, at_st: Option<u32>) {
        self.last_act_st = at_st;
        self.active_token = self.shadow_token;
        self.swaps += 1;
    }
    fn active_token(&mut self) -> u32 { self.active_token }
    fn swap_ports(&mut self) {
        self.active_token = self.shadow_token;
        self.port_swaps += 1;
    }
    fn commit_gain(&mut self, ch: usize, target_q420: u32, delta_q420: u32) {
        self.gains[ch] = (target_q420, delta_q420);
    }
}

pub fn make_frame(src: Mac, dst: Mac, hdr: CommonHeader, body: &[u8]) -> Vec<u8> {
    let mut payload = vec![0u8; HEADER_LEN + body.len()];
    hdr.encode(&mut payload[..HEADER_LEN]).unwrap();
    payload[HEADER_LEN..].copy_from_slice(body);
    let mut eth = vec![0u8; 1536];
    let n = encode_eth_frame(src, dst, None, &payload, &mut eth).unwrap();
    eth.truncate(n);
    eth
}

pub fn ctrl_hdr(svc: u16, svc_ver: u16, opcode: u8, cookie: u32) -> CommonHeader {
    CommonHeader {
        proto_version: PROTO_VERSION,
        context_id: 1,
        service_version: svc_ver,
        src_port: svc,
        dst_port: DEV_PORT_BASE + svc,
        opcode,
        msg_class: 0x01,
        reserved: 0,
        cookie_a: cookie,
        cookie_b: 2,
    }
}

pub fn find_reply<'a>(fpga: &'a MockFpga, cookie: u32) -> &'a [u8] {
    for (_, frame) in &fpga.tx_sent {
        let Some(eth) = parse_eth_frame(frame) else { continue };
        let Some(h) = CommonHeader::decode(eth.payload) else { continue };
        if h.is_reply() && h.cookie_a == cookie {
            return &eth.payload[HEADER_LEN..];
        }
    }
    panic!("no reply for cookie {cookie}");
}
