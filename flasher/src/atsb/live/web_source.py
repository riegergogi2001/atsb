# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Finds the stageboxes with a web interface and keeps reading them, all at the same time, each on a thread of its own.

How much: one request at a time to a box, `/s` four times a second (twice for a firmware that asks for less) and `/d` once a second. A
search asks each address of a network on a cable once in ten seconds, in thirty as soon as a box is there, a few at a time, and only
networks of up to 254 addresses."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from ipaddress import IPv4Address

from ..platform import networks
from . import web_api
from .source import LiveBox, Source
from .web_api import Details, NoStagebox, Page, State
from .words import live_box, model_of

log = logging.getLogger(__name__)
FIXED = (IPv4Address("192.168.10.100"), IPv4Address("192.168.11.99"))      # what the switch of the box or its firmware can choose
STATE_EVERY, GENTLE_EVERY, DETAILS_EVERY = 0.25, 0.5, 1.0                  # seconds
GONE = 3.0                  # silence before a box is shown as lost
RETRY = 2.0                 # a silent box is asked this often
SEARCH_EVERY, SEARCH_FOUND = 10.0, 30.0       # until a box is found, and after
AT_ONCE = 16                # addresses that are tried at the same time
SMALLEST = 24               # prefix of the largest network that is searched
MAX_BOXES = 16
MAX_KNOWN = 32
FOUND, TYPED = "live_addresses", "live_typed_addresses"      # settings: of boxes seen before, and those the user typed in


@dataclass
class _Box:
    address: IPv4Address
    state: State
    details: Details
    heard: float
    removed: bool = False       # by the user
    moved: bool = False         # another box answers at its address: it waits until the search finds it again


class WebSource(Source):
    def __init__(self, state, models: Mapping[str, str], fetch: Callable[[IPv4Address, Page], dict] = web_api.get, ports=None):
        """`state`: keeps the addresses of boxes on this computer. `models`: the id of each box definition by its model, such as SD8. `fetch`,
        `ports`: replaced by the tests."""
        self._store, self._models, self._fetch = state, models, fetch
        self._ports = ports or (lambda: networks.ports())
        self._lock = threading.Lock()
        self._boxes: dict[str, _Box] = {}           # by MAC
        self._allowed: set[str] = set()             # ports without a cable that the user chose, until the program ends
        self._left_out: set[IPv4Address] = set()    # removed by the user, until the program ends or he types them in
        self._stop: threading.Event | None = None   # of the current start
        self._wake = threading.Event()              # search now
        self.searched = False                       # the first search is over

    # -- used by the page --------------------------------------------------------------------------

    def start(self) -> None:
        self.stop()
        self._stop = stop = threading.Event()
        self.searched = False
        with self._lock:
            self._boxes.clear()
        self._wake.clear()
        threading.Thread(target=self._search, args=(stop,), name="live search", daemon=True).start()

    def stop(self) -> None:
        if self._stop:
            self._stop.set()
            self._wake.set()
            self._stop = None

    def boxes(self) -> tuple[LiveBox, ...]:
        now = time.monotonic()
        with self._lock:
            return tuple(live_box(self._models[m], m, str(b.address), b.state, b.details, now - b.heard < GONE)
                         for b in self._boxes.values() for m in [model_of(b.state, b.details, self._models)])

    def other_ports(self) -> list[tuple[networks.Port, bool]]:
        """The ports that are searched only when the user says so, and whether he did."""
        return [(p, p.id in self._allowed) for p in self._ports() if not p.cable]

    def allow(self, port_id: str, on: bool) -> None:
        self._allowed.symmetric_difference_update({port_id} if (port_id in self._allowed) != on else ())
        self._wake.set()

    def add(self, text: str) -> str:
        """An address by hand. Returns what is wrong with it, empty if it is taken."""
        try:
            address = IPv4Address(text.strip())
        except ValueError:
            return "Enter a valid IP address, for example 192.168.10.100."
        if address.is_multicast or address.is_unspecified or address.is_reserved or address.is_loopback:
            return "This address cannot belong to a single device."
        self._left_out.discard(address)
        self._remember(address, TYPED)
        self._wake.set()
        return ""

    def remove(self, key: str) -> None:
        """Forget the address of a box, and do not look there again until the program ends."""
        with self._lock:
            box = self._boxes.pop(key, None)
            if not box:
                return
            box.moved = box.removed = True
            self._left_out.add(box.address)
            for setting in (FOUND, TYPED):
                self._store.set_setting(setting, [str(a) for a in self._known(setting) if a != box.address])

    # -- addresses ---------------------------------------------------------------------------------

    def _known(self, setting: str) -> list[IPv4Address]:
        out, stored = [], self._store.setting(setting, [])
        for text in stored if isinstance(stored, list) else []:
            try:
                out.append(IPv4Address(text))
            except ValueError:
                log.warning("stored address ignored: %.40r", text)
        return out[:MAX_KNOWN]

    def _remember(self, address: IPv4Address, setting: str = FOUND) -> None:
        with self._lock:
            known = [address, *(a for a in self._known(setting) if a != address)][:MAX_KNOWN]
            if [str(a) for a in known] != self._store.setting(setting, []):
                self._store.set_setting(setting, [str(a) for a in known])

    def candidates(self) -> list[IPv4Address]:
        """Whom to ask: what the user typed in, wherever it is; the fixed addresses and those of boxes seen before if the computer is in
        their network now, for elsewhere they are strangers; then every address of the small networks. A network counts if it is on a
        cable or on a port the user chose."""
        ports = [p for p in self._ports() if p.cable or p.id in self._allowed]
        own = {a.ip for p in ports for a in p.addresses}
        nets = [a.network for p in ports for a in p.addresses]
        out = self._known(TYPED) + [a for a in (*FIXED, *self._known(FOUND)) if any(a in n for n in nets)]
        out += [a for n in nets if n.prefixlen >= SMALLEST for a in n.hosts()]
        with self._lock:
            busy = {b.address for b in self._boxes.values() if not b.moved}         # they are asked by their own threads
        return [a for a in dict.fromkeys(out) if a not in own and a not in busy and a not in self._left_out]

    # -- threads -----------------------------------------------------------------------------------

    def _search(self, stop: threading.Event) -> None:
        with ThreadPoolExecutor(AT_ONCE, "live try") as pool:
            while not stop.is_set():
                self._wake.clear()
                try:
                    list(pool.map(lambda a: self._try(a, stop), self.candidates()))
                except Exception:                   # noqa: BLE001 - logged: a port that vanishes must not end the search
                    log.exception("search for stageboxes")
                if not stop.is_set():
                    self.searched = True
                self._wake.wait(SEARCH_FOUND if any(not b.lost for b in self.boxes()) else SEARCH_EVERY)

    def _try(self, address: IPv4Address, stop: threading.Event) -> None:
        if stop.is_set():
            return
        try:
            state = web_api.state(self._fetch(address, Page.STATE))
            details = web_api.details(self._fetch(address, Page.DETAILS))
        except NoStagebox:
            return
        with self._lock:
            old, now = self._boxes.get(details.mac), time.monotonic()
            if stop.is_set() or address in self._left_out or old and now - old.heard < GONE or not old and len(self._boxes) >= MAX_BOXES:
                return
            if old:                                 # it came back, perhaps with another address: its thread goes on
                old.address, old.state, old.details, old.heard, old.moved = address, state, details, now, False
            else:
                box = self._boxes[details.mac] = _Box(address, state, details, now)
                threading.Thread(target=self._follow, args=(box, stop), name=f"live {address}", daemon=True).start()
        self._remember(address)
        log.info("live: stagebox %s at %s", details.mac, address)

    def _follow(self, box: _Box, stop: threading.Event) -> None:
        """Reads one box until the live side is left."""
        asked_details = time.monotonic()
        while not stop.is_set() and not box.removed:
            began = time.monotonic()
            if box.moved:
                stop.wait(STATE_EVERY)
                continue
            try:
                state = web_api.state(self._fetch(box.address, Page.STATE))
                details = box.details
                if began - asked_details >= DETAILS_EVERY and not stop.is_set():
                    asked_details = began
                    details = web_api.details(self._fetch(box.address, Page.DETAILS))
                    if details.mac != box.details.mac:
                        box.moved = True
                        continue
                with self._lock:
                    box.state, box.details, box.heard = state, details, time.monotonic()
                pause = GENTLE_EVERY if state.label is not None else STATE_EVERY
            except NoStagebox:
                pause = STATE_EVERY if time.monotonic() - box.heard < GONE else RETRY
            stop.wait(max(0.02, pause - (time.monotonic() - began)))
