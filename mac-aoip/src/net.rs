// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! UDP on a Mac with two networks: what is sent over an interface leaves there or not at all, and of what comes we know over which one. The only module with calls of the system for
//! sockets.
use libc::{c_int, c_void, sockaddr_in, socklen_t};
use std::io;
use std::mem::{size_of, size_of_val, zeroed};
use std::net::{Ipv4Addr, SocketAddrV4, UdpSocket};
use std::os::fd::{AsRawFd, FromRawFd};

// Of <netinet/in.h>, <netinet/udp.h>, <sys/socket.h> and <mach/mach_time.h>; the package libc does not have them all.
const IP_BOUND_IF: c_int = 25;
const IP_PKTINFO: c_int = 26;
const MCAST_JOIN_GROUP: c_int = 80;
const UDP_NOCKSUM: c_int = 1;
const SO_TIMESTAMP_MONOTONIC: c_int = 0x0800;
const SCM_TIMESTAMP_MONOTONIC: c_int = 4;
#[repr(C)]
struct Timebase { numer: u32, denom: u32 }
extern "C" {
    fn mach_absolute_time() -> u64;
    fn mach_continuous_time() -> u64;
    fn mach_timebase_info(t: *mut Timebase) -> c_int;
}

fn done(r: c_int) -> io::Result<()> { if r < 0 { Err(io::Error::last_os_error()) } else { Ok(()) } }

fn option<T>(s: &UdpSocket, level: c_int, name: c_int, v: &T) -> io::Result<()> {
    // SAFETY: the system copies as many bytes as `v` has.
    done(unsafe { libc::setsockopt(s.as_raw_fd(), level, name, (v as *const T).cast(), size_of_val(v) as socklen_t) })
}

fn address(ip: Ipv4Addr, port: u16) -> sockaddr_in {
    sockaddr_in { sin_len: size_of::<sockaddr_in>() as u8, sin_family: libc::AF_INET as u8, sin_port: port.to_be(), sin_addr: libc::in_addr { s_addr: u32::from(ip).to_be() }, sin_zero: [0; 8] }
}

/// A socket that does not wait and says where and when datagrams came. Not bound yet.
fn new() -> io::Result<UdpSocket> {
    // SAFETY: a new descriptor that nobody else owns.
    let s = unsafe {
        let fd = libc::socket(libc::AF_INET, libc::SOCK_DGRAM, 0);
        done(fd)?;
        UdpSocket::from_raw_fd(fd)
    };
    // SAFETY: a flag of our own descriptor.
    done(unsafe { libc::fcntl(s.as_raw_fd(), libc::F_SETFD, libc::FD_CLOEXEC) })?;
    s.set_nonblocking(true)?;
    option(&s, libc::IPPROTO_IP, IP_PKTINFO, &1i32)?;
    option(&s, libc::SOL_SOCKET, SO_TIMESTAMP_MONOTONIC, &1i32)?;
    Ok(s)
}

fn bind(s: &UdpSocket, ip: Ipv4Addr, port: u16) -> io::Result<()> {
    let a = address(ip, port);
    // SAFETY: `a` is an address of the size given.
    done(unsafe { libc::bind(s.as_raw_fd(), (&raw const a).cast(), size_of::<sockaddr_in>() as socklen_t) })
}

/// An interface of this Mac as it is now.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Interface { pub index: u32, pub mac: [u8; 6], pub ip: Option<Ipv4Addr>, pub mask: Ipv4Addr }

/// A datagram: length, sender, number of the interface, and when it came (ns, the clock of now()).
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Got { pub len: usize, pub from: SocketAddrV4, pub index: u32, pub at: i64 }

/// The interface `name`; None: there is none, or it is off. `ip` None: it has no address.
pub fn interface(name: &str) -> Option<Interface> {
    let (mut found, mut mac, mut ip, mut up) = (None, None, None, false);
    each_address(name, |i| {
        up = i.ifa_flags as c_int & (libc::IFF_UP | libc::IFF_RUNNING) == libc::IFF_UP | libc::IFF_RUNNING;
        // SAFETY: an address is read as what its family says.
        let ipv4 = |a: *mut libc::sockaddr| Ipv4Addr::from(u32::from_be(unsafe { (*a.cast::<sockaddr_in>()).sin_addr.s_addr }));
        match family(i) {
            libc::AF_LINK => {
                // SAFETY: as above. Name and address lie one behind the other, and may go on behind the field that the package declares: so from the beginning, within the length
                // that the system says.
                unsafe {
                    let l = &*i.ifa_addr.cast::<libc::sockaddr_dl>();
                    found = Some(l.sdl_index as u32);
                    let at = std::mem::offset_of!(libc::sockaddr_dl, sdl_data) + l.sdl_nlen as usize;
                    if l.sdl_alen == 6 && at + 6 <= l.sdl_len as usize { mac = Some(i.ifa_addr.cast::<u8>().add(at).cast::<[u8; 6]>().read_unaligned()); }
                }
            }
            libc::AF_INET if ip.is_none() && !i.ifa_netmask.is_null() => ip = Some((ipv4(i.ifa_addr), ipv4(i.ifa_netmask))),
            _ => {}
        }
    });
    let index = found.filter(|_| up)?;
    Some(Interface { index, mac: mac.unwrap_or_default(), ip: ip.map(|i| i.0), mask: ip.map_or(Ipv4Addr::UNSPECIFIED, |i| i.1) })
}
/// What has gone through an interface since it is there: bytes out and in, errors out and in, each of them beginning again at 2^32; and its speed, Mb/s.
#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub struct Counters { pub counts: [u32; 4], pub speed: u16 }

/// The counters of the interface `name`; zeros if there is none.
pub fn counters(name: &str) -> Counters {
    let mut found = Counters::default();
    each_address(name, |i| {
        // SAFETY: beside the address of its hardware the system gives the counters of an interface.
        let Some(d) = (unsafe { (family(i) == libc::AF_LINK).then(|| i.ifa_data.cast::<libc::if_data>().as_ref()).flatten() }) else { return };
        found = Counters { counts: [d.ifi_obytes, d.ifi_ibytes, d.ifi_oerrors, d.ifi_ierrors], speed: (d.ifi_baudrate / 1_000_000) as u16 };
    });
    found
}

/// Every entry of the interface `name` in the list of the system that has an address.
fn each_address(name: &str, mut f: impl FnMut(&libc::ifaddrs)) {
    // SAFETY: the list is ours until freeifaddrs(), and `f` gets each entry before that.
    unsafe {
        let mut first = std::ptr::null_mut();
        if libc::getifaddrs(&mut first) != 0 { return; }
        let mut p = first;
        while !p.is_null() {
            let i = &*p;
            p = i.ifa_next;
            if std::ffi::CStr::from_ptr(i.ifa_name).to_bytes() == name.as_bytes() && !i.ifa_addr.is_null() { f(i); }
        }
        libc::freeifaddrs(first);
    }
}

// SAFETY: each_address() gives only entries with an address.
fn family(i: &libc::ifaddrs) -> c_int { unsafe { (*i.ifa_addr).sa_family as c_int } }
/// A socket on `port` that nobody else has.
pub fn listener(port: u16) -> io::Result<UdpSocket> {
    let s = new()?;
    bind(&s, Ipv4Addr::UNSPECIFIED, port)?;
    Ok(s)
}
/// Hears `group` on the interfaces `indexes`, beside other programs on the same port.
pub fn group(group: Ipv4Addr, port: u16, indexes: &[u32]) -> io::Result<UdpSocket> {
    let s = new()?;
    option(&s, libc::SOL_SOCKET, libc::SO_REUSEPORT, &1i32)?;
    // To the group and not to every address, so that we never get what was sent to another program on this port alone. Below 1024 only the administrator may do that; there it is
    // every address, and what comes to nobody but us is dropped by whoever reads it.
    bind(&s, group, port).or_else(|_| bind(&s, Ipv4Addr::UNSPECIFIED, port))?;
    #[repr(C, packed(4))]
    struct Request { index: u32, group: libc::sockaddr_storage }
    let mut joined = vec![];
    for index in indexes {
        if joined.contains(index) { continue; }
        joined.push(*index);
        // By the number of the interface: the older IP_ADD_MEMBERSHIP overlooks it on macOS and joins on that of the default route.
        // SAFETY: zeros are a sockaddr_storage, and it has room for a sockaddr_in.
        let r = unsafe {
            let mut r: Request = zeroed();
            r.index = *index;
            (&raw mut r.group).cast::<sockaddr_in>().write(address(group, 0));
            r
        };
        option(&s, libc::IPPROTO_IP, MCAST_JOIN_GROUP, &r)?;
    }
    Ok(s)
}
/// Sends audio over interface `index` only, to `to` if that is given; the signs of life of receivers come back to it.
pub fn audio(index: u32, to: Option<SocketAddrV4>) -> io::Result<UdpSocket> {
    let s = new()?;
    option(&s, libc::IPPROTO_IP, IP_BOUND_IF, &index)?;
    bind(&s, Ipv4Addr::UNSPECIFIED, 0)?;
    // As real units have it: priority 46, no checksum.
    option(&s, libc::IPPROTO_IP, libc::IP_TOS, &(46i32 << 2))?;
    option(&s, libc::IPPROTO_UDP, UDP_NOCKSUM, &1i32)?;
    option(&s, libc::SOL_SOCKET, libc::SO_SNDBUF, &(1i32 << 18))?;
    if let Some(to) = to {
        // To a group: as many hops as real units give it, and the interface by its own option.
        if to.ip().is_multicast() {
            option(&s, libc::IPPROTO_IP, libc::IP_MULTICAST_TTL, &32u8)?;
            option(&s, libc::IPPROTO_IP, libc::IP_MULTICAST_IF, &[0, 0, index])?;
        }
        s.connect(to)?;
    }
    Ok(s)
}

/// Room for what the system says beside a datagram; the numbers make it lie as a cmsghdr must.
type Beside = [u64; 16];
/// The next datagram, None if none waits.
pub fn receive(s: &UdpSocket, room: &mut [u8]) -> Option<Got> {
    let mut beside: Beside = [0; 16];
    // SAFETY: all addresses in `m` are of things that live until the end of this block, with their sizes; what stands beside is read as the kind that it says.
    unsafe {
        let mut from: sockaddr_in = zeroed();
        let mut v = libc::iovec { iov_base: room.as_mut_ptr().cast(), iov_len: room.len() };
        let mut m: libc::msghdr = zeroed();
        (m.msg_name, m.msg_namelen) = ((&raw mut from).cast(), size_of::<sockaddr_in>() as socklen_t);
        (m.msg_iov, m.msg_iovlen) = (&mut v, 1);
        (m.msg_control, m.msg_controllen) = (beside.as_mut_ptr().cast(), size_of::<Beside>() as socklen_t);
        let len = usize::try_from(libc::recvmsg(s.as_raw_fd(), &mut m, 0)).ok()?;
        let (mut index, mut at) = (0, now());
        let mut c = libc::CMSG_FIRSTHDR(&m);
        while !c.is_null() {
            let data = libc::CMSG_DATA(c);
            match ((*c).cmsg_level, (*c).cmsg_type) {
                (libc::IPPROTO_IP, IP_PKTINFO) => index = data.cast::<u32>().read_unaligned(),
                (libc::SOL_SOCKET, SCM_TIMESTAMP_MONOTONIC) => at = ns(data.cast::<u64>().read_unaligned()),
                _ => {}
            }
            c = libc::CMSG_NXTHDR(&m, c);
        }
        let from = SocketAddrV4::new(Ipv4Addr::from(u32::from_be(from.sin_addr.s_addr)), u16::from_be(from.sin_port));
        Some(Got { len, from, index, at })
    }
}
/// Sends from the port of `s` over interface `index`.
pub fn send(s: &UdpSocket, d: &[u8], to: SocketAddrV4, index: u32) -> io::Result<()> {
    if to.ip().is_multicast() {
        // To a group the system takes the interface from this option alone, not from what stands beside the datagram.
        option(s, libc::IPPROTO_IP, libc::IP_MULTICAST_TTL, &TTL)?;
        option(s, libc::IPPROTO_IP, libc::IP_MULTICAST_IF, &[0, 0, index])?;           // ip_mreqn: group, address, number
        return s.send_to(d, to).map(|_| ());
    }
    let mut beside: Beside = [0; 16];
    let info = libc::in_pktinfo { ipi_ifindex: index, ipi_spec_dst: libc::in_addr { s_addr: 0 }, ipi_addr: libc::in_addr { s_addr: 0 } };
    // SAFETY: all addresses in `m` are of things that live until the end of this block, with their sizes; `beside` has room for one header and `info`.
    let sent = unsafe {
        let mut a = address(*to.ip(), to.port());
        let mut v = libc::iovec { iov_base: d.as_ptr().cast_mut().cast::<c_void>(), iov_len: d.len() };
        let mut m: libc::msghdr = zeroed();
        (m.msg_name, m.msg_namelen) = ((&raw mut a).cast(), size_of::<sockaddr_in>() as socklen_t);
        (m.msg_iov, m.msg_iovlen) = (&mut v, 1);
        (m.msg_control, m.msg_controllen) = (beside.as_mut_ptr().cast(), libc::CMSG_SPACE(size_of_val(&info) as u32));
        let c = libc::CMSG_FIRSTHDR(&m);
        ((*c).cmsg_level, (*c).cmsg_type, (*c).cmsg_len) = (libc::IPPROTO_IP, IP_PKTINFO, libc::CMSG_LEN(size_of_val(&info) as u32));
        libc::CMSG_DATA(c).cast::<libc::in_pktinfo>().write_unaligned(info);
        libc::sendmsg(s.as_raw_fd(), &m, 0)
    };
    done(sent as c_int)
}
/// Of what goes to a group: as mDNS wants it. The other groups are of the link too, no router passes them on.
const TTL: u8 = 255;
/// Sends to a group from `port`, which other programs have too: through a socket that lives for this moment only, or it could catch what others wait for.
pub fn send_shared(d: &[u8], group: Ipv4Addr, port: u16, index: u32) -> io::Result<()> {
    let s = new()?;
    option(&s, libc::SOL_SOCKET, libc::SO_REUSEPORT, &1i32)?;
    bind(&s, Ipv4Addr::UNSPECIFIED, port)?;
    send(&s, d, SocketAddrV4::new(group, port), index)
}
/// Time of this Mac, ns; stands still while it sleeps.
// SAFETY: reads a counter.
pub fn now() -> i64 { ns(unsafe { mach_absolute_time() }) }

/// How long this Mac has slept since it was started, ns.
pub fn asleep() -> i64 {
    // SAFETY: both read a counter; one goes on in sleep, the other does not.
    unsafe { ns(mach_continuous_time()) - ns(mach_absolute_time()) }
}

fn timebase() -> (u32, u32) {
    static BASE: std::sync::OnceLock<(u32, u32)> = std::sync::OnceLock::new();
    *BASE.get_or_init(|| {
        let mut t = Timebase { numer: 1, denom: 1 };
        // SAFETY: fills `t`.
        unsafe { mach_timebase_info(&mut t) };
        (t.numer, t.denom)
    })
}
/// Ticks of the Mac's clock in ns.
pub fn ns(ticks: u64) -> i64 {
    let (n, d) = timebase();
    (ticks as u128 * n as u128 / d as u128) as i64
}
/// And back.
pub fn ticks(ns: i64) -> u64 {
    let (n, d) = timebase();
    (ns.max(0) as u128 * d as u128 / n as u128) as u64
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    fn wait(s: &UdpSocket, d: &mut [u8]) -> Option<Got> {
        (0..100).find_map(|_| receive(s, d).or_else(|| { std::thread::sleep(Duration::from_millis(5)); None }))
    }
    fn port(s: &UdpSocket) -> u16 { s.local_addr().unwrap().port() }

    #[test]
    fn finds_loopback_and_nothing_that_is_not_there() {
        let l = interface("lo0").unwrap();
        assert_eq!((l.ip, l.mask, l.index > 0), (Some(Ipv4Addr::LOCALHOST), Ipv4Addr::new(255, 0, 0, 0), true));
        assert_eq!(interface("nothing9"), None);
    }

    #[test]
    fn counts_what_goes_through() {
        let (s, before) = (audio(interface("lo0").unwrap().index, None).unwrap(), counters("lo0").counts);
        for _ in 0..100 { s.send_to(&[0; 1000], ("127.0.0.1", 9)).unwrap(); }
        let after = counters("lo0").counts;
        assert!(after[0].wrapping_sub(before[0]) >= 99_000 && after[1].wrapping_sub(before[1]) >= 99_000, "{before:?} {after:?}");
        assert_eq!(counters("nothing9"), Counters::default());
    }

    #[test]
    fn says_where_and_when_a_datagram_came() {
        let (s, a, l, mut d) = (listener(0).unwrap(), audio(interface("lo0").unwrap().index, None).unwrap(), interface("lo0").unwrap(), [0; 100]);
        assert_eq!(receive(&s, &mut d), None);
        let before = now();
        a.send_to(b"hello", ("127.0.0.1", port(&s))).unwrap();
        let g = wait(&s, &mut d).unwrap();
        assert_eq!((&d[..g.len], g.from.port(), g.index), (&b"hello"[..], port(&a), l.index));
        assert!(g.at >= before && g.at <= now(), "{} {}", before, g.at);
        send(&s, b"back", g.from, g.index).unwrap();
        assert_eq!(wait(&a, &mut d).unwrap().from.port(), port(&s));
    }

    #[test]
    fn hears_a_group_on_its_interface() {
        let (l, g, mut d) = (interface("lo0").unwrap(), Ipv4Addr::new(239, 255, 77, 78), [0; 100]);
        let (s, second) = (group(g, 25353, &[l.index, l.index]).unwrap(), group(g, 25353, &[l.index]).unwrap());
        send_shared(b"x", g, 25353, l.index).unwrap();
        assert_eq!((wait(&s, &mut d).unwrap().index, wait(&second, &mut d).unwrap().from.port()), (l.index, 25353));
        let from = listener(0).unwrap();
        send(&from, b"y", SocketAddrV4::new(g, 25353), l.index).unwrap();
        assert_eq!(wait(&s, &mut d).unwrap().from.port(), port(&from));
    }

    #[test]
    fn a_port_is_ours_alone() {
        let s = listener(0).unwrap();
        assert!(listener(port(&s)).is_err());
    }
}
