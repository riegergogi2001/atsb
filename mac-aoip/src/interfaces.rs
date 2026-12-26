// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The network interfaces of this Mac under the names that System Settings has for them, and which are USB adapters: over those a clock leaves too unevenly for some devices.
use std::ffi::c_void;

type Ref = *const c_void;
#[link(name = "SystemConfiguration", kind = "framework")]
extern "C" {
    fn SCNetworkInterfaceCopyAll() -> Ref;
    fn SCNetworkInterfaceGetBSDName(i: Ref) -> Ref;
    fn SCNetworkInterfaceGetLocalizedDisplayName(i: Ref) -> Ref;
}
#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    fn CFArrayGetCount(a: Ref) -> isize;
    fn CFArrayGetValueAtIndex(a: Ref, i: isize) -> Ref;
}

#[link(name = "IOKit", kind = "framework")]
extern "C" {
    fn IOBSDNameMatching(port: u32, options: u32, name: *const std::ffi::c_char) -> Ref;
    fn IOServiceGetMatchingService(port: u32, matching: Ref) -> u32;
    fn IORegistryEntrySearchCFProperty(entry: u32, plane: *const std::ffi::c_char, key: Ref, allocator: Ref, options: u32) -> Ref;
    fn IOObjectRelease(o: u32) -> i32;
}
#[link(name = "CoreFoundation", kind = "framework")]
extern "C" { fn CFStringCreateWithCString(allocator: Ref, s: *const std::ffi::c_char, encoding: u32) -> Ref; }

/// An interface: its name for the system, and for people.
#[derive(Clone, PartialEq, Debug)]
pub struct Known { pub name: String, pub label: String }

/// One of the things that the interface `name` hangs on is a USB device: those alone have this property.
pub fn is_usb(name: &str) -> bool {
    const PARENTS: u32 = 1 | 2;
    const UTF8: u32 = 0x0800_0100;
    let Ok(name) = std::ffi::CString::new(name) else { return false };
    // SAFETY: the matching dictionary is given away with the call, everything else that is made here is released here.
    unsafe {
        let entry = IOServiceGetMatchingService(0, IOBSDNameMatching(0, 0, name.as_ptr()));
        if entry == 0 { return false; }
        let key = CFStringCreateWithCString(std::ptr::null(), c"idVendor".as_ptr(), UTF8);
        let found = IORegistryEntrySearchCFProperty(entry, c"IOService".as_ptr(), key, std::ptr::null(), PARENTS);
        if !found.is_null() { crate::core_audio::CFRelease(found); }
        crate::core_audio::CFRelease(key);
        IOObjectRelease(entry);
        !found.is_null()
    }
}

/// Every interface that can be an audio network.
pub fn all() -> Vec<Known> {
    // SAFETY: the array is ours, and what is taken from it lives as long as it does.
    unsafe {
        let a = SCNetworkInterfaceCopyAll();
        if a.is_null() { return vec![]; }
        let found = (0..CFArrayGetCount(a)).filter_map(|i| {
            let n = CFArrayGetValueAtIndex(a, i);
            let name = crate::core_audio::text(SCNetworkInterfaceGetBSDName(n))?;
            let label = crate::core_audio::text(SCNetworkInterfaceGetLocalizedDisplayName(n)).unwrap_or(name.clone());
            Some(Known { name, label })
        }).filter(|Known { name: n, .. }| ["en", "bridge", "vlan", "bond"].iter().any(|k| n.starts_with(k))).collect();
        crate::core_audio::CFRelease(a);
        found
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn every_mac_has_one() { assert!(super::all().iter().any(|k| k.name.starts_with("en") && !k.label.is_empty() && !super::is_usb(&k.name))); }
}
