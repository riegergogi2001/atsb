// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! What a controller asks and orders about our inputs: their list, and subscriptions. The layouts are those of the SD16 firmware (rx_arc.c there).
use crate::control::{format, OK, UNKNOWN};
use crate::device::Device;
use crate::inputs::View;
use crate::order::Order;
use crate::wire::{r16, Out};

/// Done, but for an input that we do not have.
const NO_SUCH_INPUT: u16 = 0x8101;
/// There are more: a controller asks again from the next one on.
const MORE: u16 = 0x8112;
const HEAD: usize = 12;
/// What an answer may have, with room to spare for the headers.
const PACKET: usize = 1400;

/// State of an input: how it gets its audio, over which networks that is expected and comes, or why there is none.
fn status(v: &Option<View>) -> u32 {
    match v {
        None => 0,
        Some(v) if v.why == 0 => (if v.two { 3 } else { v.ways.max(1) as u32 }) << 24 | (v.ways as u32) << 16 | if v.multicast { 10 } else { 9 },
        Some(v) => v.why as u32,
    }
}

/// The inputs from `first` on, as many as fit one packet: number, format, channel and unit that they are subscribed to, own name, state. Returns the result: whether there are more.
pub fn list(o: &mut Out, first: u16, dev: &Device, inputs: &[Option<View>]) -> u16 {
    let mut room = PACKET - HEAD - 16;
    let need = |i: u16| 23 + inputs[i as usize - 1].as_ref().map_or(0, |v| v.channel.len() + v.unit.len() + 2);
    let n = (first..=dev.ins()).take_while(|i| { let fits = need(*i) <= room; room = room.saturating_sub(need(*i)); fits }).count() as u16;
    o.u8(n as u8).u8(n as u8);
    let at = o.d.len();
    o.zeros(20 * n as usize);
    let form = o.d.len() as u16;
    if n > 0 { format(o, dev); }
    for k in 0..n {
        let (i, v) = (first + k, &inputs[(first + k) as usize - 1]);
        let (channel, unit) = v.as_ref().map_or((0, 0), |v| (o.text(&v.channel), o.text(&v.unit)));
        let own = o.text(&format!("{i:02}"));
        let s = status(v);
        for (j, w) in [i, 0, form, channel, unit, own, (s >> 16) as u16, s as u16].into_iter().enumerate() { o.at16(at + 20 * k as usize + 2 * j, w); }
    }
    if first + n <= dev.ins() { MORE } else { OK }
}

/// A text of an order; None: it is not whole. No offset is no text.
fn text(d: &[u8], at: usize) -> Option<String> {
    if at == 0 { return Some(String::new()); }
    let t = d.get(at..)?;
    let n = t.iter().take(32).position(|c| *c == 0)?;
    String::from_utf8(t[..n].to_vec()).ok().filter(|t| t.is_empty() || good_text(t))
}

/// The name of a channel or a unit as it can be asked for and kept.
pub fn good_text(t: &str) -> bool { (1..=31).contains(&t.len()) && !t.contains(char::is_control) }

/// A subscription (0x3010) or its end (0x3014). Nothing is done unless all of it can be read.
pub fn subscribe(op: u16, d: &[u8], channels: u16) -> (u16, Option<Order>) {
    let (mut all, mut result) = (vec![], OK);
    for i in 0..d.get(11).copied().unwrap_or(0) as usize {
        let read = || -> Option<(u16, Option<(String, String)>)> {
            if op == 0x3014 { return Some((r16(d, HEAD + 4 * i + 2)?, None)); }
            let at = HEAD + 6 * i;
            let (n, c, u) = (r16(d, at)?, text(d, r16(d, at + 2)? as usize)?, text(d, r16(d, at + 4)? as usize)?);
            if c.is_empty() != u.is_empty() { return None; }
            Some((n, (!c.is_empty()).then_some((c, u))))
        };
        match read() {
            None => return (UNKNOWN, None),
            Some((0, _)) => {}
            Some((n, _)) if n > channels => result = NO_SUCH_INPUT,
            Some((n, to)) => all.push((n as usize - 1, to)),
        }
    }
    (result, (!all.is_empty()).then_some(Order::Subscribe(all)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn order(op: u16, items: &[[u16; 3]], texts: &[u8]) -> Vec<u8> {
        let mut o = Out::default();
        o.u16(0x2809).u16(0).u16(1).u16(op).u16(0).u8(items.len() as u8).u8(items.len() as u8);
        for i in items { o.u16(i[0]).u16(i[1]); if op == 0x3010 { o.u16(i[2]); } }
        o.bytes(texts);
        o.d
    }

    #[test]
    fn subscribes_and_ends() {
        let two = order(0x3010, &[[2, 24, 27], [4, 0, 0]], b"07\0Desk\0");
        assert_eq!(subscribe(0x3010, &two, 4), (1, Some(Order::Subscribe(vec![(1, Some(("07".into(), "Desk".into()))), (3, None)]))));
        assert_eq!(subscribe(0x3014, &order(0x3014, &[[0, 3, 0]], b""), 4), (1, Some(Order::Subscribe(vec![(2, None)]))));
        assert_eq!(subscribe(0x3010, &order(0x3010, &[[9, 18, 21]], b"07\0Desk\0"), 4), (NO_SUCH_INPUT, None));
    }

    #[test]
    fn what_is_not_whole_changes_nothing() {
        let d = order(0x3010, &[[1, 24, 27], [2, 24, 27]], b"07\0Desk\0");
        assert!(subscribe(0x3010, &d, 4).1.is_some());
        for n in 12..d.len() { assert_eq!(subscribe(0x3010, &d[..n], 4).1, None, "{n}"); }
        assert_eq!(subscribe(0x3010, &order(0x3010, &[[1, 18, 0]], b"07\0"), 4).0, UNKNOWN, "a channel without a unit");
    }

    #[test]
    fn lists_what_a_controller_reads() {
        let dev = Device::new("Mac", [0; 6], 96000).unwrap();
        let v = View { channel: "07".into(), unit: "Desk".into(), why: 0, ways: 2, two: true, multicast: false };
        let inputs = [None, Some(v.clone()), Some(View { why: 1, ..v }), None];
        let mut o = Out::default();
        o.zeros(10);
        assert_eq!(list(&mut o, 1, &dev, &inputs), OK);
        let word = |i: usize, j: usize| r16(&o.d, 12 + 20 * i + 2 * j).unwrap();
        let name = |at: u16| { let t = &o.d[at as usize..]; std::str::from_utf8(&t[..t.iter().position(|c| *c == 0).unwrap()]).unwrap().to_string() };
        assert_eq!(o.d[10..12], [4, 4]);
        assert_eq!((word(1, 0), name(word(1, 3)), name(word(1, 4)), name(word(1, 5))), (2, "07".into(), "Desk".into(), "02".into()));
        assert_eq!([(word(0, 6), word(0, 7)), (word(1, 6), word(1, 7)), (word(2, 6), word(2, 7))], [(0, 0), (0x0302, 9), (0, 1)]);
        assert_eq!((word(0, 2), word(0, 3)), (92, 0));
    }

    #[test]
    fn sixteen_with_long_names_come_in_two_packets() {
        let dev = Device { channels_in: 16, ..Device::new("Mac", [0; 6], 96000).unwrap() };
        let v = View { channel: "c".repeat(31), unit: "u".repeat(31), why: 0, ways: 3, two: true, multicast: false };
        let inputs = [const { None }; 16].map(|_: Option<View>| Some(v.clone()));
        let (mut a, mut b) = (Out::default(), Out::default());
        a.zeros(10);
        b.zeros(10);
        assert_eq!(list(&mut a, 1, &dev, &inputs), MORE);
        let n = a.d[11] as u16;
        assert_eq!(list(&mut b, n + 1, &dev, &inputs), OK);
        assert!(a.d.len() <= PACKET && n + b.d[11] as u16 == 16);
        assert_eq!(list(&mut Out::default(), 17, &dev, &inputs), OK);
    }

    #[test]
    fn names_that_cannot_be_kept_are_none() {
        assert!(["01", "Kick in", "é"].into_iter().all(good_text));
        assert!(!["", "a\tb", "a\n5\tx", &"c".repeat(32)].into_iter().any(good_text));
    }
}
