// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! One audio packet, the bytes behind the UDP header. Layout: docs/protocol-notes.md of the SD16 firmware.

/// Bytes before the first sample.
pub const HEAD: usize = 9;

/// Writes the packet whose first sample has the number `date` since the beginning of the leader's time, in place of what was in `out`.
/// `sample(slot, k)` is sample `k` for a slot, 24 bits with sign.
pub fn write(out: &mut Vec<u8>, date: i64, rate: u32, slots: usize, samples: usize, sample: impl Fn(usize, usize) -> i32) {
    let rate = rate as i64;
    out.clear();
    out.push(2);
    out.extend_from_slice(&((date / rate) as u32).to_be_bytes());
    out.extend_from_slice(&((date % rate) as u32).to_be_bytes());
    for k in 0..samples {
        for s in 0..slots { out.extend_from_slice(&sample(s, k).to_be_bytes()[1..]); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn has_second_and_sample_then_the_slots_in_turns() {
        let mut d = vec![7; 3];
        write(&mut d, 96000 * 5 + 95999, 96000, 2, 2, |s, k| if s == 0 { 0x010203 + k as i32 } else { -1 });
        assert_eq!(d, [2, 0, 0, 0, 5, 0, 1, 0x76, 0xff, 1, 2, 3, 255, 255, 255, 1, 2, 4, 255, 255, 255]);
    }
}
