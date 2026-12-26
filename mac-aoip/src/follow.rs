// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Whom we follow: the leader of network A, or of B while A says nothing. Joins each Sync with the Follow_Up that says when it left. No sockets here.
use crate::clock::{Clock, Map};
use crate::ptp::{Kind, Message};

/// The clock of both networks as one.
#[derive(Default)]
pub struct Follower {
    clock: Clock,
    sides: [Side; 2],
    /// Arrival of the last Sync that counted.
    last: Option<i64>,
    /// How long this Mac had slept when we last looked.
    asleep: i64,
}

/// What a network has said last.
#[derive(Default)]
struct Side {
    /// The Sync that waits for its Follow_Up, and when it came.
    sync: Option<(Message, i64)>,
    /// The leader there, and when it was heard.
    leader: Option<([u8; 6], i64)>,
}

const S: i64 = 1_000_000_000;
/// After so long without a Sync over A the leader of B counts.
const AWAY: i64 = 3 * S;
/// So long this Mac's own crystal is good enough: 10 s at a well known speed are some microseconds.
const ALONE: i64 = 10 * S;

impl Follower {
    /// A message that came over network `side` at `at` of this Mac.
    pub fn message(&mut self, side: usize, m: &Message, at: i64) {
        let here = &mut self.sides[side];
        let (sync, came, left) = match m.kind {
            Kind::Sync => {
                here.leader = Some((m.leader, at));
                here.sync = m.two_step.then_some((*m, at));
                if m.two_step { return; }
                (*m, at, m.ns)
            }
            Kind::FollowUp => match here.sync.take() {
                Some((sync, came)) if sync.source == m.source && sync.seq == m.seq => (sync, came, m.ns),
                _ => return,
            },
            Kind::DelayReq => return,
        };
        if self.leader(at) != Some(sync.leader) { return; }
        self.clock.see(came, left);
        // One that is not believed yet does not make the old time good again.
        if self.clock.believes() { self.last = Some(came); }
    }
    /// `asleep`: how long this Mac has slept since it was started, ns. Its clock stands still then, and the leader's does not: whatever we knew is wrong.
    pub fn slept(&mut self, asleep: i64) {
        const NOTHING: i64 = 1_000_000;
        if asleep - self.asleep > NOTHING { *self = Follower::default(); }
        self.asleep = asleep;
    }
    /// The leader's time at `now`; None: not known yet, or too long without a word of the leader.
    pub fn map(&self, now: i64) -> Option<Map> { self.clock.map().filter(|_| self.last.is_some_and(|l| now - l <= ALONE)) }
    /// The last time that we knew, however old: better than another one.
    pub fn last_map(&self) -> Option<Map> { self.clock.map() }
    /// Address of the clock that we follow, if it was heard lately.
    pub fn leader(&self, now: i64) -> Option<[u8; 6]> {
        let heard = |i: usize, within: i64| self.sides[i].leader.filter(|l| now - l.1 <= within).map(|l| l.0);
        heard(0, AWAY).or(heard(1, AWAY)).or(heard(0, ALONE))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sync(leader: u8, seq: u16, ns: i64) -> Message { Message { kind: Kind::Sync, source: [leader; 6], port: 1, leader: [leader; 6], rank: [1; 8], seq, ns, two_step: true } }
    /// Four Syncs a second from `leader` on `sides`, whose time is `ahead` of ours.
    fn run(f: &mut Follower, leader: u8, sides: &[usize], from: i64, to: i64, ahead: i64) {
        for k in from * 4..to * 4 {
            for side in sides {
                let (at, m) = (k * S / 4 + *side as i64 * 1000, sync(leader, k as u16, 0));
                f.message(*side, &m, at);
                f.message(*side, &Message { kind: Kind::FollowUp, ns: at + ahead, ..m }, at + 90_000);
            }
        }
    }
    fn ahead(f: &Follower, now: i64) -> Option<i64> { f.map(now).map(|m| m.there(now) - now) }

    #[test]
    fn follows_the_time_that_the_follow_up_says() {
        let mut f = Follower::default();
        assert_eq!((f.map(0), f.leader(0)), (None, None));
        run(&mut f, 1, &[0, 1], 0, 10, 77 * S);
        assert_eq!((ahead(&f, 10 * S), f.leader(10 * S)), (Some(77 * S), Some([1; 6])));
    }

    #[test]
    fn goes_on_over_b_and_back() {
        let mut f = Follower::default();
        run(&mut f, 1, &[0, 1], 0, 10, S);
        for s in 10..40 {
            run(&mut f, 1, if s < 25 { &[1] } else { &[0, 1] }, s, s + 1, S);
            assert_eq!(ahead(&f, (s + 1) * S), Some(S), "{s}");
        }
    }

    #[test]
    fn another_leader_on_b_is_not_mixed_in() {
        let mut f = Follower::default();
        for s in 0..20 {
            run(&mut f, 1, &[0], s, s + 1, S);
            run(&mut f, 2, &[1], s, s + 1, 500 * S);
        }
        assert_eq!((ahead(&f, 20 * S), f.leader(20 * S)), (Some(S), Some([1; 6])));
        run(&mut f, 2, &[1], 20, 40, 500 * S);
        assert_eq!((ahead(&f, 40 * S), f.leader(40 * S)), (Some(500 * S), Some([2; 6])), "A is gone: its time is that of B now");
    }

    #[test]
    fn after_a_sleep_nothing_is_known() {
        let mut f = Follower::default();
        run(&mut f, 1, &[0], 0, 10, S);
        f.slept(5);
        assert!(f.map(10 * S).is_some());
        f.slept(5 + S);
        assert_eq!((f.map(10 * S), f.leader(10 * S)), (None, None));
        run(&mut f, 1, &[0], 10, 20, 31 * S);
        f.slept(6 + S);
        assert_eq!(ahead(&f, 20 * S), Some(31 * S));
    }

    #[test]
    fn a_leader_that_is_silent_too_long_is_none() {
        let mut f = Follower::default();
        run(&mut f, 1, &[0], 0, 10, S);
        assert!(f.map(18 * S).is_some());
        assert!(f.map(21 * S).is_none());
        assert_eq!(f.leader(21 * S), None);
    }

    #[test]
    fn a_follow_up_without_its_sync_says_nothing() {
        let mut f = Follower::default();
        for k in 0..100 { f.message(0, &Message { kind: Kind::FollowUp, ..sync(1, k, 5) }, k as i64 * S / 4); }
        assert_eq!(f.map(25 * S), None);
        for k in 0..100u16 {
            f.message(0, &sync(1, k, 0), k as i64 * S / 4);
            f.message(0, &Message { kind: Kind::FollowUp, ..sync(1, k.wrapping_sub(1), 5) }, k as i64 * S / 4 + 1);
        }
        assert_eq!(f.map(25 * S), None);
    }

    #[test]
    fn a_one_step_leader_says_it_at_once() {
        let mut f = Follower::default();
        for k in 0..40 { let at = k * S / 4; f.message(0, &Message { two_step: false, ..sync(1, k as u16, at + S) }, at); }
        assert_eq!(ahead(&f, 10 * S), Some(S));
    }

    #[test]
    fn a_sync_that_is_not_believed_does_not_revive_the_old_time() {
        let mut f = Follower::default();
        let say = |f: &mut Follower, seq: u16, at: i64, ahead: i64| {
            let m = sync(1, seq, 0);
            f.message(0, &m, at);
            f.message(0, &Message { kind: Kind::FollowUp, ns: at + ahead, ..m }, at + 90_000);
        };
        for k in 0..40 { say(&mut f, k as u16, k * S / 4, S); }
        assert!(f.map(10 * S).is_some() && f.map(25 * S).is_none());
        say(&mut f, 100, 25 * S, 500 * S);
        assert_eq!(f.map(25 * S + S / 10), None);
    }
}
