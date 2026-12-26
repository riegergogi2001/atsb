// Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
//! Memory map of the dual-protocol boot loader.
//!
//! External SPI flash (1 MB): two bitstream records (length word + raw .bit),
//! adjacent and swapped in place so the selected one is at offset 0:
//! SoundGrid, then AoIP, each in whole sectors.
//! Internal MCU flash (256 KB): loader (from block 4), SoundGrid MCU slot
//! (from block 18), AoIP MCU slot (from block 58).
//! No config page is used.

pub const EXT_SECTOR: usize = 4096;
pub const EXT_SECTORS: u32 = 256;
pub const BITSTREAM_SECTOR: usize = 4096;

pub const MCU_BLOCK: u32 = 2048;
pub const INT_BASE: u32 = 0x0800_0000;
pub const INT_BLOCKS: u32 = 128;

/// Blocks 4..11: loader (`0x08002000..0x08005FFF`).
pub const LOADER_BASE: u32 = 0x0800_2000;
pub const LOADER_BLOCKS: u32 = 8;
/// Blocks 18..57: SoundGrid MCU slot, relinked to this base.
pub const SG_MCU_BASE: u32 = 0x0800_9000;
pub const SG_MCU_SIZE: u32 = 0x14000;
/// Blocks 58..126: AoIP MCU slot.
pub const AOIP_MCU_BASE: u32 = 0x0801_D000;
pub const AOIP_MCU_SIZE: u32 = 0x22800;
/// Blocks 12..17 are free. Kept for the unused stock/4 MB archive plan tests.
pub const STOCK_MCU_BASE: u32 = 0x0800_6000;
pub const STOCK_MCU_SIZE: u32 = 0x3000;
/// Archive-plan aliases for the AoIP MCU slot.
pub const AOIP_ARCHIVE_MCU_BASE: u32 = AOIP_MCU_BASE;
pub const AOIP_ARCHIVE_MCU_SIZE: u32 = AOIP_MCU_SIZE;

// SG_ and AOIP_BITSTREAM_LEN and _CRC, from the bitstreams themselves (build.rs).
include!(concat!(env!("OUT_DIR"), "/bitstreams.rs"));

/// Total sectors used by both bitstream areas.
pub const BITSTREAM_TOTAL_SECTORS: u32 =
    Mode::SoundGrid.bitstream_sectors() + Mode::Aoip.bitstream_sectors();

const _: () = assert!(BITSTREAM_TOTAL_SECTORS <= EXT_SECTORS, "both bitstreams must fit in 1 MB");
// `loader::detect_at_zero` tells them apart by it.
const _: () = assert!(SG_BITSTREAM_LEN != AOIP_BITSTREAM_LEN, "the bitstreams must differ in length");

/// What `tools/multiboot_install.py` looks for in the loader image, to refuse a
/// bitstream that this loader would refuse: a mark, then length and CRC of the
/// SoundGrid and of the AoIP bitstream.
pub const BITSTREAM_TABLE: [u32; 6] = [
    u32::from_le_bytes(*b"S32b"),
    u32::from_le_bytes(*b"its:"),
    SG_BITSTREAM_LEN,
    SG_BITSTREAM_CRC,
    AOIP_BITSTREAM_LEN,
    AOIP_BITSTREAM_CRC,
];

#[repr(u32)]
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Mode {
    SoundGrid = 0,
    Aoip = 1,
}

impl Mode {
    pub const ALL: [Mode; 2] = [Mode::SoundGrid, Mode::Aoip];

    pub const fn index(self) -> usize {
        self as usize
    }

    pub const fn bitstream_len(self) -> u32 {
        match self {
            Mode::SoundGrid => SG_BITSTREAM_LEN,
            Mode::Aoip => AOIP_BITSTREAM_LEN,
        }
    }

    /// Length word + raw bitstream.
    pub const fn bitstream_record_len(self) -> u32 {
        self.bitstream_len() + 4
    }

    /// Sector count of the padded bitstream area (4 KB sectors).
    pub const fn bitstream_sectors(self) -> u32 {
        (self.bitstream_record_len() + 4095) / 4096
    }

    /// Expected CRC of the stored bitstream record.
    pub const fn bitstream_crc(self) -> u32 {
        match self {
            Mode::SoundGrid => SG_BITSTREAM_CRC,
            Mode::Aoip => AOIP_BITSTREAM_CRC,
        }
    }

    pub const fn mcu_base(self) -> u32 {
        match self {
            Mode::SoundGrid => SG_MCU_BASE,
            Mode::Aoip => AOIP_MCU_BASE,
        }
    }

    pub const fn mcu_size(self) -> u32 {
        match self {
            Mode::SoundGrid => SG_MCU_SIZE,
            Mode::Aoip => AOIP_MCU_SIZE,
        }
    }

    pub const fn name(self) -> &'static str {
        match self {
            Mode::SoundGrid => "soundgrid",
            Mode::Aoip => "aoip",
        }
    }
}
