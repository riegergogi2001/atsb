# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Turns what a box says on its web interface into the words of the live side. Two firmwares share the interface: “SoundGrid” names no
mode, the other one calls itself by its `label`."""
from __future__ import annotations

import re
from collections.abc import Mapping

from .source import DASH, LiveBox
from .web_api import RATES, Details, State

AOIP = ("Dante mode", "AoIP")               # what the same firmware calls itself, before and after its change of name
CLOCK = ("No master", "Locked", "Synchronising", "Master")


def mode(s: State) -> str:
    return "SoundGrid" if s.label is None else "AoIP" if s.label in AOIP else s.label or DASH


def _port(s: State, d: Details) -> str:
    """The port in use, and whether the other one could take over. Only the firmware for SoundGrid has a backup."""
    if not d.link[d.port]:
        return DASH
    other = 1 - d.port
    return "AB"[d.port] + (f", {'AB'[other]} ready" if s.label is None and d.link[other] else "")


def _host(s: State) -> tuple[str, str]:
    """The fifth fact: who works with the box, or how much of it plays."""
    if s.lv1 is not None:
        return "LV1", "Connected" if s.lv1 else "Not connected"
    if s.playing:
        return "Streams", "{} of {}".format(*s.playing)
    return "LV1", DASH


def _faults(s: State) -> str:
    return ", ".join(f"{n} {one if n == 1 else many}" for n, one, many in ((s.damaged, "damaged packet", "damaged packets"), (s.gaps, "gap", "gaps")) if n)


# A box that says no model we know, such as one with AoIP that somebody renamed: at least the sockets are right.
BY_INPUTS = {8: "SD8", 16: "SD16", 32: "DL32"}


def model_of(s: State, d: Details, models: Mapping[str, str]) -> str:
    """Which of `models` a box is: the build of SoundGrid names it, "(sd8-soundgrid 2)", and so does the network name of AoIP, "SD8-1a2b3c", until somebody changes it."""
    build = re.search(r"\((\w+)-soundgrid", s.firmware)
    said = (build[1] if build else d.name.partition("-")[0]).upper()
    said = "S32" if said == "S32A" else said             # the older S32 has a build name of its own
    return said if said in models else BY_INPUTS.get(len(s.inputs), "SD16")


def live_box(model: str, name: str, address: str, s: State, d: Details, present: bool) -> LiveBox:
    """`model`, `name`: of the box definition. `present`: it answered lately."""
    rate = f"{s.rate / 1000:g} kHz" if s.rate in RATES else DASH
    # The box counts losses for SoundGrid only while LV1 asks for them: a zero without LV1 would promise too much.
    lost = str(d.lost) if d.lost or s.lv1 is not False else DASH
    facts = (("Rate", rate), ("Clock", CLOCK[s.clock]), ("Port", _port(s, d)), ("Lost packets", lost), _host(s))
    if not present:
        facts = tuple((k, DASH) for k, _ in facts)
    levels = {(side, i): float(v) for side, values in (("in", s.inputs), ("out", s.outputs)) for i, v in enumerate(values, 1)}
    return LiveBox(
        d.mac, model, d.name or f"{name} {d.mac.replace(':', '')[-6:]}", mode(s),
        "neutral" if not present else "warning" if s.clock in (0, 2) else "ok", rate if present else "lost", facts,
        _faults(s), levels if present else None,
        tuple((i, g, bool(p)) for i, (g, p) in enumerate(zip(s.gain, s.p48, strict=True), 1)) if present else (),
        (("Address", address), ("Network address", d.mac), *([("Firmware", d.version)] if d.version else [])))
