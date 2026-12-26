// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! A socket for every flow of ours on each network, connected to its receiver: the system then looks up the way once and not for every packet, which halves what sending costs.
use crate::flows::Flow;
use crate::net::{self, Interface};
use std::net::{SocketAddrV4, UdpSocket};
use std::sync::Arc;

/// A flow and where it leaves.
#[derive(Clone)]
pub struct Line { pub flow: Flow, /** For each network; None: it does not go there now. */ pub sockets: [Option<Arc<UdpSocket>>; 2] }

/// What a socket was made for: another receiver, interface or address of ours needs a new one.
type Made = (SocketAddrV4, Interface);

/// The sockets by the place of their flow.
#[derive(Default)]
pub struct Lines { all: Vec<[Option<(Made, Arc<UdpSocket>)>; 2]> }

impl Lines {
    /// The lines for the flows as they are now, with `networks` as our interfaces.
    pub fn update(&mut self, places: Vec<Option<Flow>>, networks: [Option<Interface>; 2]) -> Vec<Option<Line>> {
        self.all.resize_with(places.len(), Default::default);
        places.into_iter().zip(&mut self.all).map(|(flow, sides)| {
            for (side, s) in sides.iter_mut().enumerate() {
                let wanted: Option<Made> = flow.as_ref().and_then(|f| Some((f.to[side]?, networks[side]?)));
                if s.as_ref().map(|s| s.0) == wanted { continue; }
                // If that fails, the network has no way there yet, and the next turn tries again.
                *s = wanted.and_then(|w| Some((w, Arc::new(net::audio(w.1.index, Some(w.0)).ok()?))));
            }
            let sockets = [0, 1].map(|i| sides[i].as_ref().map(|s| s.1.clone()));
            flow.map(|flow| Line { flow, sockets })
        }).collect()
    }

    /// Reads the signs of life that have come: (network, receiver) of each.
    pub fn alive(&self) -> Vec<(usize, SocketAddrV4)> {
        let mut d = [0; 64];
        let sockets = self.all.iter().flat_map(|sides| sides.iter().enumerate()).filter_map(|(i, s)| Some((i, &s.as_ref()?.1)));
        sockets.flat_map(|(i, s)| std::iter::from_fn(|| net::receive(s, &mut d)).map(|g| (i, g.from)).collect::<Vec<_>>()).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_what_did_not_change_and_hears_its_receiver_alone() {
        let l = net::interface("lo0").unwrap();
        let (r, other) = (net::listener(0).unwrap(), net::listener(0).unwrap());
        let at = |s: &UdpSocket| SocketAddrV4::new([127, 0, 0, 1].into(), s.local_addr().unwrap().port());
        let flow = Flow { to: [Some(at(&r)), None], samples: 16, channels: vec![1] };
        let mut lines = Lines::default();
        let a = lines.update(vec![None, Some(flow.clone())], [Some(l), None])[1].clone().unwrap();
        let b = lines.update(vec![None, Some(Flow { channels: vec![2], ..flow.clone() })], [Some(l), None])[1].clone().unwrap();
        assert!(Arc::ptr_eq(a.sockets[0].as_ref().unwrap(), b.sockets[0].as_ref().unwrap()) && a.sockets[1].is_none());
        let ours = at(a.sockets[0].as_ref().unwrap());
        r.send_to(b"KEEPALIVE\0", ours).unwrap();
        other.send_to(b"KEEPALIVE\0", ours).unwrap();
        std::thread::sleep(std::time::Duration::from_millis(20));
        assert_eq!(lines.alive(), [(0, at(&r))]);
        assert!(lines.update(vec![None, Some(flow)], [None, None])[1].clone().unwrap().sockets[0].is_none(), "the network is away");
        assert!(lines.update(vec![None, None], [Some(l), None]).iter().all(Option::is_none) && lines.alive().is_empty());
    }
}
