// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Messages of the clock, PTP version 1: read as a follower, written as a leader. Layout: docs/protocol-notes.md of the SD16 firmware.

use crate::wire::{r16, r32, Out};

pub const GROUP: [u8; 4] = [224, 0, 1, 129];
pub const EVENT: u16 = 319;
pub const GENERAL: u16 = 320;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind { Sync, FollowUp, /** Somebody asks how long our messages are on their way. */ DelayReq }

/// How good we say that our clock is, 1 the best: the worst that may lead. Real units say 0x99 to 0x9b, and one that must never lead 255.
pub const STRATUM: u8 = 254;

/// A Sync, or the Follow_Up that says when it left.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Message {
    pub kind: Kind,
    pub source: [u8; 6],
    /// Port of the sender, which belongs to its address.
    pub port: u16,
    /// The clock that leads in the end; only in a Sync, else the source.
    pub leader: [u8; 6],
    /// How good that clock is; the lowest wins: 0 if it is preferred, its stratum, its address. Only in a Sync.
    pub rank: [u8; 8],
    /// Number of the Sync, in the Follow_Up too.
    pub seq: u16,
    /// Time in the message, ns.
    pub ns: i64,
    pub two_step: bool,
}

/// Reads a message of somebody else; None for our own, other kinds, and what is no message.
pub fn parse(d: &[u8], own: &[u8; 6]) -> Option<Message> {
    let source: [u8; 6] = d.get(22..28)?.try_into().ok()?;
    if r16(d, 0)? != 1 || d.get(4..10)? != b"_DFLT\0" || source == *own { return None; }
    let (kind, seq_at, time_at, least) = match d.get(32)? {
        0 => (Kind::Sync, 30, 40, 124),
        1 => (Kind::DelayReq, 30, 40, 124),
        2 => (Kind::FollowUp, 42, 44, 52),
        _ => return None,
    };
    if d.len() < least { return None; }
    let (sec, ns) = (r32(d, time_at)?, r32(d, time_at + 4)?);
    if ns >= 1_000_000_000 { return None; }
    let leader: [u8; 6] = if kind == Kind::Sync { d.get(54..60)?.try_into().ok()? } else { source };
    let mut rank = [0; 8];
    if kind == Kind::Sync {
        (rank[0], rank[1]) = ((d[77] == 0) as u8, d[67]);
        rank[2..].copy_from_slice(&leader);
    }
    Some(Message { kind, source, port: r16(d, 28)?, leader, rank, seq: r16(d, seq_at)?, ns: sec as i64 * 1_000_000_000 + ns as i64, two_step: d[35] & 8 != 0 })
}

/// The first 40 bytes, and the time: `channel` 1 for events, 2 for the rest; `control` tells the kind.
fn head(own: &[u8; 6], channel: u8, seq: u16, control: u8) -> Out {
    let mut o = Out::default();
    o.u16(1).u16(1).bytes(b"_DFLT").zeros(11).u8(channel).u8(1).bytes(own).u16(1).u16(seq).u8(control).zeros(2);
    // Two steps, and a clock that stands between networks.
    o.u8(0x0c).zeros(4);
    o
}

fn time(o: &mut Out, ns: i64) { o.u32((ns / 1_000_000_000) as u32).u32((ns % 1_000_000_000) as u32); }

/// A Sync of ours: `ns` is about now, the Follow_Up says it exactly. As a real leader has it, but for the stratum.
pub fn sync(own: &[u8; 6], seq: u16, ns: i64, preferred: bool) -> Vec<u8> {
    let mut o = head(own, 1, seq, 0);
    time(&mut o, ns);
    o.zeros(5).u8(1).bytes(own).zeros(2).u16(seq).zeros(3).u8(STRATUM).bytes(b"DFLT").zeros(2).bytes(&[0x70, 0x60, 0, preferred as u8, 0, 1, 0, 0, 0xff, 0xfe, 0, 0, 0x70, 0x60]).zeros(7).u8(STRATUM);
    o.bytes(b"DFLT").u16(1).bytes(own).zeros(16);
    o.d
}

/// When the Sync `seq` has left.
pub fn follow_up(own: &[u8; 6], seq: u16, ns: i64) -> Vec<u8> {
    let mut o = head(own, 2, seq, 2);
    o.zeros(2).u16(seq);
    time(&mut o, ns);
    o.d
}

/// When the question `q` has come.
pub fn delay_resp(own: &[u8; 6], q: &Message, ns: i64) -> Vec<u8> {
    let mut o = head(own, 2, q.seq, 3);
    time(&mut o, ns);
    o.zeros(1).u8(1).bytes(&q.source).u16(q.port).u16(q.seq);
    o.d
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn message(sync: bool, seq: u16, sec: u32, ns: u32) -> Vec<u8> {
        let mut d = vec![0u8; if sync { 124 } else { 52 }];
        d[1] = 1;
        d[3] = 1;
        d[4..8].copy_from_slice(b"_DFL");
        d[8] = b'T';
        d[22..28].copy_from_slice(&[0, 0x1d, 0xc1, 1, 2, 3]);
        d[30..32].copy_from_slice(&seq.to_be_bytes());
        d[32] = if sync { 0 } else { 2 };
        d[35] = 0x0c;
        let at = if sync { 40 } else { 44 };
        if sync { d[54..60].copy_from_slice(&[9, 8, 7, 6, 5, 4]); } else { d[42..44].copy_from_slice(&seq.to_be_bytes()); }
        d[at..at + 4].copy_from_slice(&sec.to_be_bytes());
        d[at + 4..at + 8].copy_from_slice(&ns.to_be_bytes());
        d
    }
    const US: [u8; 6] = [2; 6];

    #[test]
    fn reads_both() {
        let s = parse(&message(true, 77, 5, 6), &US).unwrap();
        assert_eq!((s.kind, s.source, s.leader, s.seq, s.ns, s.two_step), (Kind::Sync, [0, 0x1d, 0xc1, 1, 2, 3], [9, 8, 7, 6, 5, 4], 77, 5_000_000_006, true));
        let f = parse(&message(false, 78, 4_000_000_000, 999_999_999), &US).unwrap();
        assert_eq!((f.kind, f.seq, f.ns), (Kind::FollowUp, 78, 4_000_000_000_999_999_999));
    }

    #[test]
    fn refuses_our_own_and_what_cannot_be() {
        let d = message(true, 1, 5, 6);
        assert_eq!(parse(&d, &[0, 0x1d, 0xc1, 1, 2, 3]), None);
        assert_eq!(parse(&message(true, 1, 5, 1_000_000_000), &US), None);
        for (at, v) in [(1, 2), (4, b'X'), (32, 3), (32, 200)] {
            let mut e = d.clone();
            e[at] = v;
            assert_eq!(parse(&e, &US), None, "{at}");
        }
    }

    /// The same as ptp1_write() of the SD16 firmware, whose messages have been compared with those of a real leader and which other devices follow.
    #[test]
    fn writes_what_the_firmware_writes() {
        let (us, ns) = ([2, 0x11, 0x22, 0x33, 0x44, 0x55], 0x01020304 * 1_000_000_000 + 0x05060708);
        let q = Message { kind: Kind::DelayReq, source: [0, 0x1d, 0xc1, 1, 2, 3], port: 1, leader: [0; 6], rank: [0; 8], seq: 0x1234, ns: 0, two_step: false };
        let hex = crate::wire::hex;
        assert_eq!(hex(&sync(&us, 0x0506, ns, false)), "000100015f44464c5400000000000000000000000101021122334455000105060000000c00000000010203040506070800000000000102112233445500000506000000fe44464c5400007060000000010000fffe0000706000000000000000fe44464c54000102112233445500000000000000000000000000000000");
        assert_eq!(hex(&follow_up(&us, 0x0506, ns)), "000100015f44464c5400000000000000000000000201021122334455000105060200000c00000000000005060102030405060708");
        let (ours, theirs) = (hex(&delay_resp(&us, &q, ns)), "000100015f44464c5400000000000000000000000201021122334455000105060300000c0000000001020304050607080001001dc101020300011234");
        // The number in the head: theirs has that of its last Sync there, ours that of the question.
        assert_eq!((&ours[..60], &ours[64..]), (&theirs[..60], &theirs[64..]));
        let s = parse(&sync(&us, 7, ns, true), &[0; 6]).unwrap();
        assert_eq!((s.ns, s.seq, s.rank, s.leader, s.two_step), (ns, 7, [0, 254, 2, 0x11, 0x22, 0x33, 0x44, 0x55], us, true));
    }

    #[test]
    fn a_message_cut_short_is_none() {
        for sync in [true, false] {
            let d = message(sync, 1, 5, 6);
            for n in 0..d.len() { assert_eq!(parse(&d[..n], &US), None); }
        }
    }
}
