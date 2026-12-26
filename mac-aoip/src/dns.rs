// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Names in DNS messages.
use crate::wire::Out;

/// Appends a name such as `a.local`, not shortened.
pub fn put_name(o: &mut Out, name: &str) {
    for part in name.split('.') { o.u8(part.len() as u8).bytes(part.as_bytes()); }
    o.u8(0);
}

/// The name at `at` in small letters, and where it ends. None if it is damaged, or has a dot inside of a part.
pub fn name_at(d: &[u8], at: usize) -> Option<(String, usize)> {
    let (mut name, mut at, mut end, mut jumps) = (String::new(), at, None, 0);
    loop {
        let n = *d.get(at)? as usize;
        if n >= 0xc0 {                                       // goes on elsewhere; a loop ends after a few jumps
            jumps += 1;
            if jumps > 8 { return None; }
            end = end.or(Some(at + 2));
            at = (n & 63) << 8 | *d.get(at + 1)? as usize;
            continue;
        }
        if n == 0 { return Some((name, end.unwrap_or(at + 1))); }
        let part = d.get(at + 1..at + 1 + n)?;
        if n > 63 || part.contains(&b'.') { return None; }
        if !name.is_empty() { name.push('.'); }
        name.extend(part.iter().map(|c| c.to_ascii_lowercase() as char));
        at += 1 + n;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_and_reads() {
        let mut o = Out::default();
        o.u8(9);
        put_name(&mut o, &format!("01@{}", "Ab._x.local"));
        assert_eq!(o.d, b"\x09\x0501@Ab\x02_x\x05local\0");
        assert_eq!(name_at(&o.d, 1), Some((format!("01@{}", "ab._x.local"), o.d.len())));
        o.bytes(b"\x01Q\xc0\x07");
        assert_eq!(name_at(&o.d, o.d.len() - 4), Some(("q._x.local".into(), o.d.len())));
    }

    #[test]
    fn damaged_names_end() {
        for d in [&b"\xc0\0"[..], b"\x01a\xc0\0", b"\x05ab", b"\x01a", b"\xc0", b"", b"\x40a", b"\x03a.b\0"] { assert_eq!(name_at(d, 0), None, "{d:?}"); }
    }
}
