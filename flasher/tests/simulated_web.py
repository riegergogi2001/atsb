# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""SIMULATED stageboxes with a web interface, as boxes/behringer-sd16/soundgrid/docs/http-api.md describes it, and a network to find them
in. Nothing here touches a real one."""
import copy
import math
import threading
import time
from ipaddress import IPv4Address, IPv4Interface

from atsb.live.web_api import NoStagebox, Page
from atsb.platform.networks import Port

MODELS = {"SD8": "behringer-sd8", "SD16": "behringer-sd16", "S32": "behringer-s32", "DL32": "midas-dl32"}
STATE = {"firmware": "Dec 22 2026, 12:00:00 (sd16-soundgrid 2)", "safe": 0, "locked": 2, "lv1": 1, "clock": 3, "rate": 96000, "identify": 0, "damaged": 0,
         "gaps": 0, "silence": 0, "reserve": [40, 255, 255, 255], "gain": [24, 30, 12, 0, 40, 18, 22, 10] * 2,
         "p48": [1, 0, 0, 0, 1, 0, 0, 0] * 2, "ref": [24] * 8, "lv1gain": [24] * 16, "lv1p48": [0] * 16,
         "in": [-94] * 16, "out": [-94] * 8, "aes": [-94] * 4}
DETAILS = {"mac": [2, 83, 58, 1, 2, 3], "ip": [198, 51, 100, 21], "mask": [255, 255, 255, 0], "router": [0] * 4, "lease": 100, "link": [1, 1],
           "speed": [6, 6], "port": 0, "changes": 0, "crc": 0, "lost": 0, "control": [10, 0], "worst": 38}
AOIP_STATE = {"firmware": "0.2.0 2026-12-25 20f67d5", "label": "Dante mode", "locked": 0, "clock": 1, "rate": 48000, "damaged": 0, "gaps": 0,
              "state": [3, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], "gain": [20] * 16, "p48": [0] * 16, "ref": [24] * 8, "in": [-40] * 16,
              "out": [-30] * 8, "aes": [-94] * 4}
AOIP_DETAILS = {"name": "SD16-010203", "label": "Dante mode", "version": "0.2.0", "mac": [2, 83, 58, 9, 9, 9], "reserve": 255, "lost": 3,
                "ip": [198, 51, 100, 30], "link": [1, 1], "port": 0, "from": [""] * 12}


class WebBox:
    """One box. `state` and `details` are what it says; change them as you like."""

    def __init__(self, tail=1, aoip=False):
        self.state, self.details = copy.deepcopy((AOIP_STATE, AOIP_DETAILS) if aoip else (STATE, DETAILS))
        self.details["mac"][-1] = tail
        self.on, self.delay, self.asked, self.at_once, self.most = True, 0.0, [], 0, 0
        self._lock = threading.Lock()

    @property
    def mac(self):
        return bytes(self.details["mac"]).hex(":")

    def play(self, seed=0.0):
        """Different levels on every socket."""
        def level(i, kind):
            x = abs(math.sin(seed * 7.3 + kind * 3.1 + i * 1.7))
            return -94 if kind < 2 and (i + kind + int(seed)) % 4 == 0 else round(-34 + 34 * x) if kind < 2 else round(-32 + 16 * x)
        self.state["in"] = [level(i % 8, i // 8) for i in range(16)]
        self.state["out"] = [level(i, 2) for i in range(8)]

    def answer(self, page):
        with self._lock:
            self.at_once += 1
            self.most = max(self.most, self.at_once)
        try:
            self.asked.append((time.monotonic(), page))
            time.sleep(self.delay)
            if not self.on:
                raise NoStagebox("silent")
            return copy.deepcopy(self.state if page is Page.STATE else self.details)
        finally:
            with self._lock:
                self.at_once -= 1


class WebNetwork:
    """{address: box}. `fetch` and `ports` stand in for those of the program."""

    def __init__(self, *boxes, network="198.51.100.0/24", cable=True):
        self.at = {IPv4Address(int(IPv4Interface(network).ip) + 21 + i): b for i, b in enumerate(boxes)}
        self.listing = [Port("sim0", "USB LAN", cable, (IPv4Interface(network.replace(".0/", ".2/")),))]
        self.tried = []

    def fetch(self, address, page):
        assert isinstance(page, Page)
        self.tried.append(address)
        if address not in self.at:
            raise NoStagebox("nobody")
        return self.at[address].answer(page)

    def ports(self):
        return self.listing
