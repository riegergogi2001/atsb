// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Big-endian messages: a writer, and reads that cannot leave the datagram.

/// A message that is being written.
#[derive(Default, Clone, Debug)]
pub struct Out {
    pub d: Vec<u8>,
}

impl Out {
    pub fn u8(&mut self, v: u8) -> &mut Self { self.bytes(&[v]) }
    pub fn u16(&mut self, v: u16) -> &mut Self { self.bytes(&v.to_be_bytes()) }
    pub fn u32(&mut self, v: u32) -> &mut Self { self.bytes(&v.to_be_bytes()) }
    pub fn bytes(&mut self, v: &[u8]) -> &mut Self {
        self.d.extend_from_slice(v);
        self
    }
    pub fn zeros(&mut self, n: usize) -> &mut Self {
        self.d.resize(self.d.len() + n, 0);
        self
    }
    /// Appends a text and its final zero; returns its offset, as lists refer to it.
    pub fn text(&mut self, s: &str) -> u16 {
        let at = self.d.len() as u16;
        self.bytes(s.as_bytes()).u8(0);
        at
    }
    /// Fills up to a multiple of 4: controllers miss 32-bit values that lie elsewhere.
    pub fn align4(&mut self) -> &mut Self { self.zeros(self.d.len().wrapping_neg() & 3) }
    /// Writes over two bytes that are there already.
    pub fn at16(&mut self, at: usize, v: u16) { self.d[at..at + 2].copy_from_slice(&v.to_be_bytes()); }
}

/// The 16 bits at `at`, None if the message ends before.
pub fn r16(d: &[u8], at: usize) -> Option<u16> { Some(u16::from_be_bytes(d.get(at..at.checked_add(2)?)?.try_into().ok()?)) }
/// The 32 bits at `at`, None if the message ends before.
pub fn r32(d: &[u8], at: usize) -> Option<u32> { Some(u32::from_be_bytes(d.get(at..at.checked_add(4)?)?.try_into().ok()?)) }

/// Bytes in hexadecimal.
pub fn hex(d: &[u8]) -> String { d.iter().map(|b| format!("{b:02x}")).collect() }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_big_endian_and_aligned() {
        let mut o = Out::default();
        o.u8(1).u16(0x0203).u32(0x04050607).zeros(1).bytes(&[9]);
        assert_eq!(o.text("ab"), 9);
        o.align4().at16(1, 0xaabb);
        assert_eq!(o.d, [1, 0xaa, 0xbb, 4, 5, 6, 7, 0, 9, b'a', b'b', 0]);
    }

    #[test]
    fn reads_stop_at_the_end() {
        let d = [1, 2, 3, 4, 5];
        assert_eq!((r16(&d, 3), r16(&d, 4), r16(&d, usize::MAX)), (Some(0x0405), None, None));
        assert_eq!((r32(&d, 1), r32(&d, 2), r32(&d, usize::MAX - 1)), (Some(0x02030405), None, None));
    }
}
