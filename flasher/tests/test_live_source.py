# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Finding and following running boxes, one, two and eight at a time, on a SIMULATED network."""
import time
from ipaddress import IPv4Address, IPv4Interface

import pytest

from atsb.core.state import State
from atsb.live import web_source
from atsb.live.web_api import Page
from atsb.live.web_source import WebSource
from atsb.platform.networks import Port
from simulated_web import MODELS, WebBox, WebNetwork


@pytest.fixture
def follow(tmp_path, monkeypatch):
    """Starts a source on a network. Everything is faster than in the program, the proportions are the same."""
    monkeypatch.setattr(web_source, "GONE", 0.5)
    monkeypatch.setattr(web_source, "RETRY", 0.2)
    monkeypatch.setattr(web_source, "SEARCH_EVERY", 0.4)
    monkeypatch.setattr(web_source, "SEARCH_FOUND", 0.6)
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "state").mkdir(exist_ok=True)
    running = []

    def start(net):
        s = WebSource(State(tmp_path / "state"), MODELS, net.fetch, net.ports)
        running.append(s)
        s.start()
        return s
    yield start
    for s in running:
        s.stop()


def wait(until, seconds=4):
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        time.sleep(.01)
    return until()


@pytest.mark.parametrize("count", [1, 2, 8])
def test_every_box_is_followed_with_its_own_levels(follow, count):
    boxes = [WebBox(i + 1, aoip=i == 1) for i in range(count)]
    for i, b in enumerate(boxes):
        b.state["in"][0], b.state["rate"] = -10 - i, 48000
    s = follow(WebNetwork(*boxes))
    assert wait(lambda: len(s.boxes()) == count)
    boxes[0].state["in"][0] = -3
    assert wait(lambda: {b.key: b.levels["in", 1] for b in s.boxes()} == {
        b.mac: float(-3 if not i else -10 - i) for i, b in enumerate(boxes)})
    assert {b.mode for b in s.boxes()} == ({"SoundGrid", "AoIP"} if count > 1 else {"SoundGrid"})


@pytest.mark.parametrize("aoip, says, inputs, model", [
    (False, "Dec 22 2026, 12:00:00 (sd8-soundgrid 2)", 8, "behringer-sd8"), (False, "Dec 26 2026, 12:00:00 (s32a-soundgrid 1)", 32, "behringer-s32"),
    (True, "SD8-010203", 8, "behringer-sd8"), (True, "SD16-010203", 16, "behringer-sd16"),
    (True, "Stage left", 8, "behringer-sd8"), (True, "Drums", 32, "midas-dl32")])
def test_a_box_is_drawn_as_the_model_that_it_says(follow, aoip, says, inputs, model):
    """An SD8 was drawn as an SD16 (public issue 10). A name that somebody gave to a box with AoIP says no model: then the number of inputs does."""
    box = WebBox(1, aoip=aoip)
    (box.details if aoip else box.state)["name" if aoip else "firmware"] = says
    for key in ("gain", "p48", "in"):
        box.state[key] = (box.state[key] * 2)[:inputs]
    s = follow(WebNetwork(box))
    assert wait(lambda: s.boxes())
    assert (s.boxes()[0].model, len(s.boxes()[0].preamps)) == (model, inputs)


def test_how_much_is_asked(follow):
    """At most four and two times a second the state, once the details, never two requests at a time to one box."""
    boxes = [WebBox(1), WebBox(2, aoip=True)]
    for b in boxes:
        b.delay = .01
    s = follow(WebNetwork(*boxes))
    assert wait(lambda: len(s.boxes()) == 2)
    for b, state_every in zip(boxes, (web_source.STATE_EVERY, web_source.GENTLE_EVERY), strict=True):
        b.asked.clear()
        assert wait(lambda b=b: [p for _, p in b.asked].count(Page.DETAILS) >= 3, 20)
        for page, every in ((Page.STATE, state_every), (Page.DETAILS, web_source.DETAILS_EVERY)):
            times = [t for t, p in b.asked if p is page]
            # Over several requests: a late one may be followed by a punctual one, however busy this computer is.
            assert (times[-1] - times[0]) >= (len(times) - 1) * every - .1, page
        assert b.most == 1


def test_nothing_is_asked_after_the_live_side_is_left(follow):
    net = WebNetwork(box := WebBox())
    s = follow(net)
    assert wait(lambda: s.boxes())
    s.stop()
    time.sleep(.15)
    count, tried = len(box.asked), len(net.tried)
    time.sleep(.8)
    assert (len(box.asked), len(net.tried)) == (count, tried)
    box.on = False
    s.start()
    assert not s.boxes(), "from the beginning"
    box.on = True
    assert wait(lambda: s.boxes())


def test_a_box_that_falls_silent_stays_as_lost_and_comes_back(follow):
    s = follow(WebNetwork(a := WebBox(1), WebBox(2)))
    assert wait(lambda: len(s.boxes()) == 2)
    a.on = False
    assert wait(lambda: any(b.lost for b in s.boxes())) and len(s.boxes()) == 2
    lost = next(b for b in s.boxes() if b.lost)
    assert lost.key == a.mac and lost.levels is None and not lost.preamps and {v for _, v in lost.facts} == {"–"} and lost.rate == "lost"
    a.on = True
    assert wait(lambda: not any(b.lost for b in s.boxes()))


def test_a_box_with_a_new_address_is_the_same_box(follow):
    net = WebNetwork(box := WebBox())
    s = follow(net)
    assert wait(lambda: s.boxes())
    old, new = next(iter(net.at)), IPv4Address("198.51.100.77")
    net.at = {new: box}
    assert wait(lambda: s.boxes()[0].lost) and wait(lambda: not s.boxes()[0].lost) and len(s.boxes()) == 1
    assert dict(s.boxes()[0].more)["Address"] == str(new)
    other = WebBox(9)
    net.at = {new: other, old: box}
    assert wait(lambda: {b.key: dict(b.more)["Address"] for b in s.boxes()} == {box.mac: str(old), other.mac: str(new)}), \
        "two boxes that changed places are not mixed up"


@pytest.mark.parametrize("damage", [{"in": "loud"}, {"gain": [1]}, {"rate": 1e99}])
def test_a_box_that_begins_to_talk_nonsense_is_lost(follow, damage):
    s = follow(WebNetwork(box := WebBox()))
    assert wait(lambda: s.boxes())
    box.state |= damage
    assert wait(lambda: s.boxes()[0].lost)


def test_a_slow_box_does_not_hold_up_the_others(follow):
    slow, fast = WebBox(1), WebBox(2)
    s = follow(WebNetwork(slow, fast))
    assert wait(lambda: len(s.boxes()) == 2)
    slow.delay = 1
    began = len(slow.asked)
    assert wait(lambda: len(slow.asked) > began, 10)
    done, before = len(fast.asked), len(slow.asked)
    assert wait(lambda: len(fast.asked) >= done + 2, 10) and len(slow.asked) <= before + 1 and slow.most == 1


def test_only_small_networks_on_a_cable_are_searched(follow):
    net = WebNetwork(network="203.0.113.0/24")
    net.listing += [Port("en0", "Wi-Fi", False, (IPv4Interface("198.51.100.5/24"),)), Port("vpn", "VPN", False, (IPv4Interface("192.0.2.5/24"),)),
                    Port("en8", "Large", True, (IPv4Interface("198.18.0.5/16"),)), Port("en9", "Link", True, (IPv4Interface("169.254.3.4/16"),))]
    s = follow(net)
    assert wait(lambda: s.searched) and wait(lambda: len(set(net.tried)) >= 253)
    assert {str(a).rsplit(".", 1)[0] for a in net.tried} == {"203.0.113"} and IPv4Address("203.0.113.2") not in net.tried, "not itself"
    assert [(p.name, on) for p, on in s.other_ports()] == [("Wi-Fi", False), ("VPN", False)]
    s.allow("en0", True)
    assert wait(lambda: IPv4Address("198.51.100.200") in net.tried) and not any(str(a).startswith("192.0.2.") for a in net.tried)
    s.allow("en0", False)
    s.stop()
    assert not [a for a in s.candidates() if str(a).startswith("198.51.100.")]


def test_fixed_addresses_first_and_only_in_their_network(follow):
    first, second = web_source.FIXED
    net = WebNetwork(network=str(IPv4Interface(f"{first}/24").network))
    s = follow(net)
    s.stop()
    assert s.candidates()[0] == first and second not in s.candidates()
    net.listing = [Port("x", "x", True, (IPv4Interface(f"{first + 5}/16"),))]
    assert s.candidates() == [first, second], "a large network: only what is known"


def test_a_box_seen_before_is_only_asked_for_in_its_own_network(follow):
    """Elsewhere its address belongs to a stranger. One that the user typed in is asked for wherever the computer is."""
    net = WebNetwork(WebBox())
    s = follow(net)
    assert wait(lambda: s.boxes())
    seen = next(iter(net.at))
    s.stop()
    s._boxes.clear()
    assert seen in s.candidates()
    net.listing = [Port("en7", "USB LAN", True, (IPv4Interface("203.0.113.7/24"),)), Port("en0", "Wi-Fi", False, (IPv4Interface("198.51.100.9/24"),))]
    assert seen not in s.candidates()
    assert s.add(str(seen)) == "" and s.candidates()[0] == seen


def test_a_removed_address_is_left_alone(follow):
    net = WebNetwork(box := WebBox(1), WebBox(2))
    s = follow(net)
    assert wait(lambda: len(s.boxes()) == 2)
    address = next(a for a, b in net.at.items() if b is box)
    s.add(str(address))
    s.remove(box.mac)
    s.remove("nobody")
    assert [b.key for b in s.boxes()] != [] and box.mac not in {b.key for b in s.boxes()}
    assert address not in s.candidates() and str(address) not in str([s._store.setting(k) for k in (web_source.FOUND, web_source.TYPED)])
    s.stop()
    wait(lambda: not box.at_once)
    count = len(box.asked)
    s.start()
    assert wait(lambda: s.searched and s.boxes()) and len(box.asked) == count
    s.add(str(address))
    assert wait(lambda: box.mac in {b.key for b in s.boxes()}), "until it is typed in again"


def test_the_search_is_slower_once_a_box_is_there(follow, monkeypatch):
    monkeypatch.setattr(web_source, "SEARCH_FOUND", 60)
    net = WebNetwork(box := WebBox())
    box.on = False
    s = follow(net)
    far = IPv4Address("198.51.100.200")
    assert wait(lambda: net.tried.count(far) >= 2), "again and again while there is none"
    box.on = True
    assert wait(lambda: s.boxes() and net.tried.count(far) == net.tried.count(IPv4Address("198.51.100.254")))
    count = net.tried.count(far)
    time.sleep(1)
    assert net.tried.count(far) == count


def test_an_address_by_hand_is_kept_and_a_found_one_too(follow):
    net = WebNetwork(box := WebBox())
    net.at = {IPv4Address("169.254.7.8"): box}
    net.listing = [Port("en9", "Link", True, (IPv4Interface("169.254.3.4/16"),))]
    s = follow(net)
    for wrong in ("", "sd16.local", "1.2.3", "224.0.0.1", "0.0.0.0", "127.0.0.1", "255.255.255.255", "::1"):
        assert s.add(wrong), wrong
    assert s.add(" 169.254.7.8 ") == "" and wait(lambda: s.boxes())
    again = follow(net)
    assert wait(lambda: again.boxes()), "known at the next start"


@pytest.mark.parametrize("stored", ["x", {"a": 1}, [1, None, "1.2.3.4.5", "203.0.113.9"], None])
def test_damaged_settings_do_not_stop_the_search(follow, stored):
    s = follow(WebNetwork(WebBox()))
    s._store.set_setting(web_source.FOUND, stored)
    assert wait(lambda: s.boxes()) and s.candidates()


def test_words_of_both_modes(follow):
    a, b = WebBox(1), WebBox(2, aoip=True)
    b.details["name"] = ""
    a.state |= {"damaged": 2, "gaps": 59}
    s = follow(WebNetwork(a, b))
    assert wait(lambda: len(s.boxes()) == 2)
    sound, aoip = sorted(s.boxes(), key=lambda x: x.mode, reverse=True)
    assert dict(sound.facts) == {"Rate": "96 kHz", "Clock": "Master", "Port": "A, B ready", "Lost packets": "0", "LV1": "Connected"}
    assert sound.name == "SD16 010201" and sound.faults == "2 damaged packets, 59 gaps"
    assert "Firmware" not in dict(sound.more), "it tells a fixed text, no version"
    assert dict(aoip.facts) == {"Rate": "48 kHz", "Clock": "Locked", "Port": "A", "Lost packets": "3", "Streams": "2 of 12"}
    assert aoip.mode == "AoIP" and dict(aoip.more)["Firmware"] == "0.2.0" and aoip.faults == ""
    a.state |= {"lv1": 0, "clock": 0, "rate": 12345}
    a.details |= {"port": 1, "link": [0, 1]}
    assert wait(lambda: any(dict(x.facts).get("Port") == "B" for x in s.boxes()))
    sound = next(x for x in s.boxes() if x.key == a.mac)
    assert dict(sound.facts) == {"Rate": "–", "Clock": "No master", "Port": "B", "Lost packets": "–", "LV1": "Not connected"} and sound.status == "warning"
