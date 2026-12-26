// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The devices of this Mac: takes the sound of an input, such as a loopback device that other programs play into, and plays our own into an output. The only module that calls Core
//! Audio. It changes no setting of a device.
use crate::feed::{Feed, Reader, CHANNELS};
use crate::net;
use std::ffi::c_void;
use std::sync::Arc;

type Id = u32;
type Status = i32;
type Procedure = extern "C" fn(Id, *const Stamp, *const Buffers, *const Stamp, *mut Buffers, *const Stamp, *mut c_void) -> Status;

// Of <CoreAudio/AudioHardware.h> and <CoreAudioTypes/CoreAudioBaseTypes.h>.
#[repr(C)]
struct Address { selector: u32, scope: u32, element: u32 }
#[repr(C)]
struct Stamp { sample: f64, host: u64, scalar: f64, word: u64, smpte: [u32; 6], flags: u32, reserved: u32 }
#[repr(C)]
struct Buffer { channels: u32, bytes: u32, data: *mut f32 }
#[repr(C)]
struct Buffers { count: u32, first: [Buffer; 1] }
const _: () = assert!(size_of::<Stamp>() == 64 && size_of::<Buffer>() == 16 && size_of::<Buffers>() == 24);
const HOST_TIME_VALID: u32 = 2;
const SYSTEM: Id = 1;

#[link(name = "CoreAudio", kind = "framework")]
extern "C" {
    fn AudioObjectGetPropertyDataSize(o: Id, a: *const Address, qualifier: u32, q: *const c_void, size: *mut u32) -> Status;
    fn AudioObjectGetPropertyData(o: Id, a: *const Address, qualifier: u32, q: *const c_void, size: *mut u32, data: *mut c_void) -> Status;
    fn AudioDeviceCreateIOProcID(o: Id, p: Procedure, client: *mut c_void, id: *mut *mut c_void) -> Status;
    fn AudioDeviceDestroyIOProcID(o: Id, id: *mut c_void) -> Status;
    fn AudioDeviceStart(o: Id, id: *mut c_void) -> Status;
    fn AudioDeviceStop(o: Id, id: *mut c_void) -> Status;
}
#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    fn CFStringGetCString(s: *const c_void, to: *mut u8, room: isize, encoding: u32) -> u8;
    pub fn CFRelease(s: *const c_void);
}

/// Four letters as Core Audio names its properties.
const fn code(s: &[u8; 4]) -> u32 { u32::from_be_bytes(*s) }

/// The bytes of a property, as numbers of 64 bits so that whatever they are lies as it must; and how many bytes there are.
fn property(o: Id, selector: &[u8; 4], scope: &[u8; 4]) -> Option<(Vec<u64>, usize)> {
    let a = Address { selector: code(selector), scope: code(scope), element: 0 };
    let mut size = 0;
    // SAFETY: the room is as large as the system has asked for and is told.
    unsafe {
        if AudioObjectGetPropertyDataSize(o, &a, 0, std::ptr::null(), &mut size) != 0 { return None; }
        let mut d = vec![0u64; size as usize / 8 + 1];
        (AudioObjectGetPropertyData(o, &a, 0, std::ptr::null(), &mut size, d.as_mut_ptr().cast()) == 0).then_some((d, size as usize))
    }
}

fn name(o: Id) -> Option<String> {
    let s = property(o, b"lnam", b"glob")?.0[0] as *const c_void;
    let t = text(s);
    // SAFETY: the name is ours to release.
    if !s.is_null() { unsafe { CFRelease(s) }; }
    t
}

/// What a CFString says; None for none.
pub fn text(s: *const c_void) -> Option<String> {
    if s.is_null() { return None; }
    let mut t = [0u8; 256];
    const UTF8: u32 = 0x0800_0100;
    // SAFETY: a CFString, and room of the size given.
    let ok = unsafe { CFStringGetCString(s, t.as_mut_ptr(), t.len() as isize, UTF8) };
    (ok != 0).then(|| String::from_utf8_lossy(&t[..t.iter().position(|c| *c == 0).unwrap_or(0)]).into_owned())
}

fn rate(o: Id) -> Option<u32> { property(o, b"nsrt", b"glob").map(|(d, _)| f64::from_bits(d[0]) as u32) }

/// Channels of a device, `scope`: "inpt" or "outp".
fn channels(o: Id, scope: &[u8; 4]) -> u32 {
    let Some((d, n)) = property(o, b"slay", scope).filter(|p| p.1 >= 8) else { return 0 };
    // A Buffers of any length: the count, and from byte 8 on 16 bytes for each, of which the first four are its channels.
    let count = (d[0] as u32 as usize).min((n - 8) / 16);
    (0..count).map(|i| d[1 + 2 * i] as u32).sum()
}

/// (number, name) of every device that has channels of that kind.
fn devices(scope: &[u8; 4]) -> Vec<(Id, String)> {
    let (d, n) = property(SYSTEM, b"dev#", b"glob").unwrap_or_default();
    (0..n / 4).map(|i| (d[i / 2] >> (32 * (i % 2))) as Id).filter(|o| channels(*o, scope) > 0).filter_map(|o| Some((o, name(o)?))).collect()
}

/// The device with this name, or which there are.
fn find(wanted: &str, scope: &[u8; 4]) -> Result<Id, String> {
    let all = devices(scope);
    let names = || all.iter().map(|d| d.1.as_str()).collect::<Vec<_>>().join(", ");
    all.iter().find(|d| d.1 == wanted).map(|d| d.0).ok_or_else(|| format!("no device {wanted}; there are: {}", names()))
}

/// A device that is being listened to, until this is dropped.
pub struct Capture { device: Id, procedure: *mut c_void, client: *const Feed, pub feed: Arc<Feed>, pub name: String }

impl Capture {
    /// Listens to the device with this name.
    pub fn start(wanted: &str) -> Result<Capture, String> {
        let (device, name) = (find(wanted, b"inpt")?, wanted.to_string());
        let feed = Feed::new(rate(device).filter(|r| *r > 0).ok_or("the device says no sample rate")?);
        let client = Arc::into_raw(feed.clone());
        let mut c = Capture { device, procedure: std::ptr::null_mut(), client, feed, name };
        // SAFETY: `client` is a Feed that lives until drop() has ended the procedure.
        let r = unsafe {
            match AudioDeviceCreateIOProcID(device, take, client.cast_mut().cast(), &mut c.procedure) { 0 => AudioDeviceStart(device, c.procedure), r => r }
        };
        if r == 0 { Ok(c) } else { Err(format!("{}: Core Audio says {r}", c.name)) }
    }

    /// The device runs at another rate now, or is gone: this must be started again.
    pub fn is_stale(&self) -> bool { rate(self.device) != Some(self.feed.rate) }
}

impl Drop for Capture {
    fn drop(&mut self) {
        // SAFETY: after the procedure is destroyed nobody else has `client`.
        unsafe {
            if !self.procedure.is_null() {
                AudioDeviceStop(self.device, self.procedure);
                AudioDeviceDestroyIOProcID(self.device, self.procedure);
            }
            drop(Arc::from_raw(self.client));
        }
    }
}

/// Called by Core Audio for every buffer, in its real-time thread: copies, and nothing else.
extern "C" fn take(_: Id, _: *const Stamp, input: *const Buffers, time: *const Stamp, _: *mut Buffers, _: *const Stamp, client: *mut c_void) -> Status {
    // SAFETY: Core Audio gives a list and a time that hold during this call; `client` is the Feed of start().
    unsafe {
        let (feed, list) = (&*client.cast::<Feed>(), &*input);
        if list.count == 0 || list.first[0].data.is_null() { return 0; }
        let (b, t) = (&list.first[0], &*time);
        let samples = std::slice::from_raw_parts(b.data, b.bytes as usize / 4);
        let frames = samples.len() as i64 / b.channels.max(1) as i64;
        let began = if t.flags & HOST_TIME_VALID != 0 { net::ns(t.host) } else { net::now() - frames * 1_000_000_000 / feed.rate as i64 };
        feed.write(samples, b.channels as usize, began + frames * 1_000_000_000 / feed.rate as i64);
    }
    0
}

/// Plays into a device, until this is dropped.
pub struct Playback { device: Id, procedure: *mut c_void, client: *mut Player, rate: u32, pub name: String }

/// What the procedure needs, and nobody else touches while it runs.
struct Player { reader: Reader }

impl Playback {
    /// Plays `feed` into the device with this name: our inputs on its first channels.
    pub fn start(wanted: &str, feed: Arc<Feed>) -> Result<Playback, String> {
        let device = find(wanted, b"outp")?;
        let rate = rate(device).filter(|r| *r > 0).ok_or("the device says no sample rate")?;
        let client = Box::into_raw(Box::new(Player { reader: Reader::new(feed, rate) }));
        let mut p = Playback { device, procedure: std::ptr::null_mut(), client, rate, name: wanted.into() };
        // SAFETY: `client` lives until drop() has ended the procedure.
        let r = unsafe { match AudioDeviceCreateIOProcID(device, give, client.cast(), &mut p.procedure) { 0 => AudioDeviceStart(device, p.procedure), r => r } };
        if r == 0 { Ok(p) } else { Err(format!("{}: Core Audio says {r}", p.name)) }
    }

    /// The device runs at another rate now, or is gone: this must be started again.
    pub fn is_stale(&self) -> bool { rate(self.device) != Some(self.rate) }
}

impl Drop for Playback {
    fn drop(&mut self) {
        // SAFETY: after the procedure is destroyed nobody else has `client`.
        unsafe {
            if !self.procedure.is_null() {
                AudioDeviceStop(self.device, self.procedure);
                AudioDeviceDestroyIOProcID(self.device, self.procedure);
            }
            drop(Box::from_raw(self.client));
        }
    }
}

/// Called by Core Audio for every buffer that a device wants, in its real-time thread.
extern "C" fn give(_: Id, _: *const Stamp, _: *const Buffers, _: *const Stamp, output: *mut Buffers, _: *const Stamp, client: *mut c_void) -> Status {
    // SAFETY: Core Audio gives a list that holds during this call; `client` is the Player of start(), which only this procedure uses.
    unsafe {
        let (player, list) = (&mut *client.cast::<Player>(), &*output);
        if list.count == 0 || list.first[0].data.is_null() || list.first[0].channels == 0 { return 0; }
        let b = &list.first[0];
        player.reader.follow(net::now());
        for frame in std::slice::from_raw_parts_mut(b.data, b.bytes as usize / 4).chunks_exact_mut(b.channels as usize) {
            let v = player.reader.next();
            for (c, o) in frame.iter_mut().enumerate() { *o = if c < CHANNELS { v[c] } else { 0.0 }; }
        }
    }
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_device_that_is_not_there_is_said() { assert!(Capture::start("no such device").err().unwrap().contains("no device no such device")); }
}
