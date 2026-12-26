// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
//! Writes the length and the check sum of both bitstreams for `layout.rs`.
//!
//! The loader refuses every other bitstream, and other versions of the tools make
//! other ones of the same sources. So the numbers come from the files that go into
//! the box: `S32_SG_BIT` and `S32_AOIP_BIT`, which `make images` of ../.. sets.
//! Without them (host tests) they are those of the images named below.

use std::{env, fs, path::PathBuf};

/// CRC32 of the STM32 kind over the stored record: length word, bitstream, 0xFF
/// up to a whole word (`crc.rs`, which a build script cannot use).
fn record_crc(bit: &[u8]) -> u32 {
    let mut record = (bit.len() as u32).to_be_bytes().to_vec();
    record.extend_from_slice(bit);
    record.resize(record.len().next_multiple_of(4), 0xFF);
    record.chunks(4).fold(0xFFFF_FFFF, |crc, w| {
        (0..32).fold(crc ^ u32::from_le_bytes([w[0], w[1], w[2], w[3]]), |c, _| {
            (c << 1) ^ if c >> 31 == 1 { 0x04C1_1DB7 } else { 0 }
        })
    })
}

fn numbers(var: &str, default: (u32, u32)) -> (u32, u32) {
    println!("cargo:rerun-if-env-changed={var}");
    let Ok(path) = env::var(var) else { return default };
    println!("cargo:rerun-if-changed={path}");
    let bit = fs::read(&path).unwrap_or_else(|e| panic!("{var}={path}: {e}"));
    (bit.len() as u32, record_crc(&bit))
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    // SoundGrid 030b14ae..., which ran on an S32; AoIP 0.3.1 with both ports, 60febee8...
    let (sg_len, sg_crc) = numbers("S32_SG_BIT", (358_317, 0xF9BB_5EDB));
    let (aoip_len, aoip_crc) = numbers("S32_AOIP_BIT", (309_755, 0x24A9_50EA));
    let text = format!(
        "/// Stored bitstream lengths (raw `.bit` bytes).\n\
         pub const SG_BITSTREAM_LEN: u32 = {sg_len};\n\
         pub const AOIP_BITSTREAM_LEN: u32 = {aoip_len};\n\
         /// CRC of the stored bitstream records (4 + length bytes, padded with 0xFF).\n\
         pub const SG_BITSTREAM_CRC: u32 = {sg_crc:#010x};\n\
         pub const AOIP_BITSTREAM_CRC: u32 = {aoip_crc:#010x};\n"
    );
    fs::write(PathBuf::from(env::var("OUT_DIR").unwrap()).join("bitstreams.rs"), text).unwrap();
}
