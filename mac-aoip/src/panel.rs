// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The socket on which the window sees the service and gives orders: lines of JSON (interfaces.md, section 2). Nobody is waited for: a client that is slow gets fewer lines, and one that
//! does not read at all is let go.
use serde_json::Value;
use std::io::{self, Read, Write};
use std::os::fd::{AsRawFd, RawFd};
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};

/// Longest line.
const LINE: usize = 1 << 16;
const CLIENTS: usize = 16;

/// So many lines passed over, some 10 s, and a client is let go.
const PATIENCE: u32 = 100;

/// An order of a client: whom to answer, what, and whether an administrator of this Mac gives it.
#[derive(PartialEq, Debug)]
pub struct Said { pub whom: RawFd, pub order: Value, pub admin: bool }

/// `rest`: what the system had no room for yet; `missed`: lines that were passed over since it had.
struct Client { stream: UnixStream, admin: bool, got: Vec<u8>, rest: Vec<u8>, missed: u32 }

impl Client {
    /// Gives as much as there is room for. False: it is gone.
    fn flush(&mut self) -> bool {
        while !self.rest.is_empty() {
            match self.stream.write(&self.rest) {
                Ok(n) if n > 0 => { self.rest.drain(..n); }
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => return true,
                Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
                _ => return false,
            }
        }
        true
    }
}

pub struct Panel { listener: UnixListener, path: PathBuf, clients: Vec<Client> }

impl Panel {
    /// Opens the socket at `path`, in place of one that an earlier life has left.
    pub fn open(path: &Path) -> io::Result<Panel> {
        if UnixStream::connect(path).is_ok() { return Err(io::Error::new(io::ErrorKind::AddrInUse, "the service runs already")); }
        if let Some(d) = path.parent() { std::fs::create_dir_all(d)?; }
        if let Err(e) = std::fs::remove_file(path) { if e.kind() != io::ErrorKind::NotFound { return Err(e); } }
        let listener = UnixListener::bind(path)?;
        listener.set_nonblocking(true)?;
        // Whoever sits at this Mac may set it, as with the volume. The service runs as another user.
        std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o666))?;
        Ok(Panel { listener, path: path.into(), clients: vec![] })
    }

    /// What to sleep on.
    pub fn descriptors(&self) -> Vec<RawFd> { std::iter::once(self.listener.as_raw_fd()).chain(self.clients.iter().map(|c| c.stream.as_raw_fd())).collect() }

    /// Somebody looks.
    pub fn is_watched(&self) -> bool { !self.clients.is_empty() }

    /// Takes new clients and what they say. True: somebody has come.
    pub fn read(&mut self) -> (Vec<Said>, bool) {
        let (mut orders, mut came) = (vec![], false);
        while let Ok((stream, _)) = self.listener.accept() {
            if self.clients.len() < CLIENTS && stream.set_nonblocking(true).is_ok() { let admin = is_admin(&stream); self.clients.push(Client { stream, admin, got: vec![], rest: vec![], missed: 0 }); came = true; }
        }
        self.clients.retain_mut(|c| {
            let mut d = [0; 4096];
            let open = loop {
                match c.stream.read(&mut d) {
                    Ok(0) => break false,
                    Ok(n) => c.got.extend_from_slice(&d[..n]),
                    Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
                    Err(e) => break e.kind() == io::ErrorKind::WouldBlock,
                }
                if c.got.len() > LINE { break false; }
            };
            while let Some(end) = c.got.iter().position(|b| *b == b'\n') {
                let line: Vec<u8> = c.got.drain(..=end).collect();
                // What cannot be read is an order that nobody knows, and is answered as such.
                orders.push(Said { whom: c.stream.as_raw_fd(), order: serde_json::from_slice(&line).unwrap_or(Value::Null), admin: c.admin });
            }
            open
        });
        (orders, came)
    }

    /// Gives a line to one client, or to all.
    pub fn tell(&mut self, whom: Option<RawFd>, v: &Value) {
        let line = format!("{v}\n");
        self.clients.retain_mut(|c| {
            if whom.is_some_and(|w| w != c.stream.as_raw_fd()) { return true; }
            if !c.flush() { return false; }
            // Half a line is still on its way: the next state says it all anyway.
            if !c.rest.is_empty() {
                c.missed += 1;
                return c.missed < PATIENCE;
            }
            c.missed = 0;
            c.rest = line.clone().into_bytes();
            c.flush()
        });
    }
}

/// Whether the user at the other end may administer this Mac: root, or one of the group `admin`.
fn is_admin(s: &UnixStream) -> bool {
    const ADMIN: libc::gid_t = 80;
    let (mut user, mut group) = (libc::uid_t::MAX, 0);
    // SAFETY: fills the two numbers; the entry of the user is read before anybody asks for another one, since only this thread does.
    unsafe {
        if libc::getpeereid(s.as_raw_fd(), &mut user, &mut group) != 0 { return false; }
        if user == 0 { return true; }
        let entry = libc::getpwuid(user);
        if entry.is_null() { return false; }
        let mut groups = [0; 256];
        let mut n = groups.len() as libc::c_int;
        // With more groups than that the first ones are there, and it says -1.
        libc::getgrouplist((*entry).pw_name, (*entry).pw_gid as libc::c_int, groups.as_mut_ptr(), &mut n);
        groups[..(n.max(0) as usize).min(groups.len())].contains(&(ADMIN as libc::c_int))
    }
}

impl Drop for Panel {
    fn drop(&mut self) { let _ = std::fs::remove_file(&self.path); }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::io::{BufRead, BufReader};

    #[test]
    fn orders_come_whole_and_answers_go_where_they_belong() {
        let path = std::env::temp_dir().join(format!("atsb-panel-{}.sock", std::process::id()));
        let mut p = Panel::open(&path).unwrap();
        assert!(Panel::open(&path).is_err(), "one service at a time");
        p.read();
        let (mut a, b) = (UnixStream::connect(&path).unwrap(), UnixStream::connect(&path).unwrap());
        a.write_all(b"{\"on\":tr").unwrap();
        assert_eq!(p.read(), (vec![], true));
        a.write_all(b"ue}\nnonsense\n").unwrap();
        let (orders, _) = p.read();
        assert_eq!(orders.iter().map(|o| o.order.clone()).collect::<Vec<_>>(), [json!({"on": true}), Value::Null]);
        p.tell(Some(orders[0].whom), &json!({"error": "x"}));
        p.tell(None, &json!({"state": 1}));
        let lines = |s: &UnixStream, n: usize| BufReader::new(s.try_clone().unwrap()).lines().take(n).map(Result::unwrap).collect::<Vec<_>>();
        assert_eq!((lines(&a, 2), lines(&b, 1)), (vec!["{\"error\":\"x\"}".to_string(), "{\"state\":1}".into()], vec!["{\"state\":1}".into()]));
        drop(b);
        p.read();
        assert_eq!(p.clients.len(), 1);
        a.set_nonblocking(true).unwrap();
        for _ in 0..200 {
            let _ = a.write(&[b'x'; 1000]);
            p.read();
        }
        assert!(!p.is_watched(), "a line without an end");
        for _ in 0..3 { let _ = UnixStream::connect(&path).unwrap(); }
        drop(p);
        assert!(!path.exists());
    }

    #[test]
    fn a_slow_client_gets_whole_lines_and_one_that_does_not_read_is_let_go() {
        let path = std::env::temp_dir().join(format!("atsb-panel-slow-{}.sock", std::process::id()));
        let mut p = Panel::open(&path).unwrap();
        let slow = UnixStream::connect(&path).unwrap();
        p.read();
        let long = json!({ "x": "y".repeat(3000) });
        for _ in 0..50 { p.tell(None, &long); }
        assert!(p.is_watched());
        let mut lines = BufReader::new(slow.try_clone().unwrap()).lines();
        slow.set_read_timeout(Some(std::time::Duration::from_millis(50))).unwrap();
        for _ in 0..3 {
            assert_eq!(serde_json::from_str::<Value>(&lines.next().unwrap().unwrap()).unwrap(), long);
            p.tell(None, &long);
        }
        for _ in 0..300 { p.tell(None, &long); }
        assert!(!p.is_watched());
    }
}
