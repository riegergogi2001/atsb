// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! The time of the network: that of somebody whom we follow, or our own while we lead. The election is that of PTP version 1, as the SD16 firmware holds it (clock.c there): preferred,
//! then how good a clock is, then the lower address. A Mac says that it is the worst clock that may lead, because its messages leave less evenly than those of a box, so any other
//! device goes first unless the owner prefers us. No sockets here.
use crate::clock::Map;
use crate::follow::Follower;
use crate::ptp::{self, Kind, Message, STRATUM};

/// Whether we may lead.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Lead {
    Never,
    /// While nobody else does.
    Auto,
    /// Before everybody who is not preferred too.
    Prefer,
}

impl Lead {
    /// As settings and window have it.
    pub fn word(self) -> &'static str { match self { Lead::Never => "never", Lead::Auto => "auto", Lead::Prefer => "prefer" } }
}

const S: i64 = 1_000_000_000;
/// We begin when nobody has been heard for so long: a second later than boxes do, so that one of them takes it.
const QUIET: i64 = 4 * S;
/// So long our own time goes on after somebody has taken over, until we know that one's.
const HANDOVER: i64 = 9 * S;

pub struct Time {
    follower: Follower,
    pub lead: Lead,
    mac: [u8; 6],
    /// When somebody else was heard last, on any network, or when we began to listen; and how good that one's clock is.
    heard: Option<i64>,
    theirs: Option<[u8; 8]>,
    /// Our own time: since we lead, or until the given moment.
    own: Option<(Map, Option<i64>)>,
    asleep: i64,
}

impl Time {
    /// `mac`: our address as a unit.
    pub fn new(mac: [u8; 6], lead: Lead) -> Time { Time { follower: Follower::default(), lead, mac, heard: None, theirs: None, own: None, asleep: 0 } }

    fn rank(&self) -> [u8; 8] {
        let m = self.mac;
        [(self.lead != Lead::Prefer) as u8, STRATUM, m[0], m[1], m[2], m[3], m[4], m[5]]
    }

    /// We lead now.
    pub fn leads(&self) -> bool { matches!(self.own, Some((_, None))) }

    /// A message of somebody else that came over network `side` at `at`. Returns the answer to a question about our time.
    pub fn message(&mut self, side: usize, m: &Message, at: i64) -> Option<Vec<u8>> {
        if m.kind == Kind::DelayReq { return self.own.filter(|o| o.1.is_none()).map(|(map, _)| ptp::delay_resp(&self.mac, m, map.there(at))); }
        // Our own time, passed on by another box.
        if m.leader == self.mac { return None; }
        if m.kind == Kind::Sync {
            (self.heard, self.theirs) = (Some(at), Some(m.rank));
            if let Some((map, None)) = self.own { if m.rank < self.rank() { self.own = Some((map, Some(at + HANDOVER))); } }
        }
        if !self.leads() { self.follower.message(side, m, at); }
        None
    }

    /// Now and then: whether we begin to lead, or end.
    pub fn turn(&mut self, now: i64) {
        let since = *self.heard.get_or_insert(now);
        match self.own {
            Some((map, None)) if self.lead == Lead::Never => self.own = Some((map, Some(now))),
            Some((_, Some(end))) if now >= end || self.follower.map(now).is_some() => self.own = None,
            Some((_, None)) => return,
            _ => {}
        }
        let known = self.follower.map(now);
        let begins = match self.lead {
            Lead::Never => false,
            _ if now - since >= QUIET => true,
            // With the time that everybody has already: nobody notices.
            Lead::Prefer => known.is_some() && self.theirs.is_some_and(|t| self.rank() < t),
            Lead::Auto => false,
        };
        if begins {
            // The time that we followed goes on. If there was none, ours begins; a small number is as good as any.
            let map = known.or(self.own.map(|o| o.0)).or(self.follower.last_map()).unwrap_or(Map { at: now, there: S, speed: 1.0 });
            self.own = Some((map, None));
        }
    }

    /// Our own time while we lead, for the thread that tells it (pulse.rs).
    pub fn given(&self) -> Option<Map> { self.own.filter(|o| o.1.is_none()).map(|o| o.0) }

    /// `asleep`: how long this Mac has slept since it was started, ns. Whatever we knew is wrong then, our own time too.
    pub fn slept(&mut self, asleep: i64) {
        if asleep - self.asleep > S / 1000 { (self.own, self.heard) = (None, None); }
        self.asleep = asleep;
        self.follower.slept(asleep);
    }

    /// The time of the network at `now`; None: not known.
    pub fn map(&self, now: i64) -> Option<Map> { if self.leads() { self.own.map(|o| o.0) } else { self.follower.map(now).or(self.own.map(|o| o.0)) } }

    /// Address of the clock that leads.
    pub fn leader(&self, now: i64) -> Option<[u8; 6]> { if self.leads() { Some(self.mac) } else { self.follower.leader(now) } }
}

#[cfg(test)]
mod tests {
    use super::*;

    const US: [u8; 6] = [2, 0, 0, 0, 0, 9];
    /// Another unit as a leader: a Sync of rank `first`, `stratum`, and its Follow_Up, from `from` to `to` in quarters of a second.
    fn other(t: &mut Time, rank: [u8; 2], from: i64, to: i64, ahead: i64) {
        for k in from..to {
            let at = k * S / 4;
            let m = Message { kind: Kind::Sync, source: [7; 6], port: 1, leader: [7; 6], rank: [rank[0], rank[1], 7, 7, 7, 7, 7, 7], seq: k as u16, ns: 0, two_step: true };
            t.message(0, &m, at);
            t.message(0, &Message { kind: Kind::FollowUp, ns: at + ahead, ..m }, at + 1000);
            t.turn(at + 2000);
        }
    }
    fn alone(t: &mut Time, from: i64, to: i64) { for k in from..to { t.turn(k * S / 4); } }
    fn ahead(t: &Time, k: i64) -> i64 { let now = k * S / 4; t.map(now).map_or(0, |m| m.there(now) - now) }

    #[test]
    fn leads_when_nobody_does_and_only_if_it_may() {
        for (lead, leads) in [(Lead::Never, false), (Lead::Auto, true), (Lead::Prefer, true)] {
            let mut t = Time::new(US, lead);
            alone(&mut t, 0, 15);
            assert!(!t.leads());
            alone(&mut t, 15, 20);
            assert_eq!((t.leads(), t.map(5 * S).is_some(), t.leader(5 * S)), (leads, leads, leads.then_some(US)));
        }
    }

    #[test]
    fn goes_on_with_the_time_of_a_leader_that_is_gone() {
        let mut t = Time::new(US, Lead::Auto);
        other(&mut t, [1, 0x99], 0, 60, 77 * S);
        assert!(!t.leads());
        for k in 60..200 {
            t.turn(k * S / 4);
            assert!((ahead(&t, k) - 77 * S).abs() < 1000, "{k}: no step, at no moment");
        }
        assert!(t.leads());
    }

    #[test]
    fn gives_way_to_a_better_clock_without_a_moment_without_time() {
        let mut t = Time::new(US, Lead::Auto);
        alone(&mut t, 0, 40);
        assert!(t.leads());
        for k in 40..100 {
            other(&mut t, [1, 0x99], k, k + 1, 500 * S);
            assert!(!t.leads() && t.map(k * S / 4).is_some(), "{k}");
        }
        assert_eq!((ahead(&t, 100), t.leader(25 * S)), (500 * S, Some([7; 6])));
    }

    #[test]
    fn a_worse_clock_does_not_drive_us_out() {
        let mut t = Time::new(US, Lead::Auto);
        alone(&mut t, 0, 40);
        other(&mut t, [1, 255], 40, 80, 500 * S);
        assert!(t.leads());
    }

    #[test]
    fn preferred_takes_over_with_the_time_that_all_have() {
        let mut t = Time::new(US, Lead::Prefer);
        for k in 0..60 {
            other(&mut t, [1, 0x99], k, k + 1, 77 * S);
            if k > 30 { assert!(t.leads() && (ahead(&t, k) - 77 * S).abs() < 1000); }
        }
        let mut other_preferred = Time::new(US, Lead::Prefer);
        other(&mut other_preferred, [0, 0x99], 0, 60, S);
        assert!(!other_preferred.leads(), "a better one that is preferred too");
    }

    #[test]
    fn stops_when_it_may_no_more_and_after_a_sleep() {
        let mut t = Time::new(US, Lead::Auto);
        alone(&mut t, 0, 40);
        t.slept(S);
        assert!(!t.leads() && t.map(10 * S).is_none());
        alone(&mut t, 40, 80);
        assert!(t.leads());
        t.lead = Lead::Never;
        alone(&mut t, 80, 90);
        assert!(!t.leads());
    }

    #[test]
    fn answers_questions_only_while_it_leads() {
        let mut t = Time::new(US, Lead::Auto);
        let q = Message { kind: Kind::DelayReq, source: [7; 6], port: 1, leader: [7; 6], rank: [0; 8], seq: 5, ns: 0, two_step: false };
        assert!(t.message(0, &q, 0).is_none() && t.given().is_none());
        alone(&mut t, 0, 40);
        let a = t.message(0, &q, 11 * S).unwrap();
        assert_eq!(crate::wire::r32(&a, 40).unwrap() as i64, t.given().unwrap().there(11 * S) / S);
    }
}
