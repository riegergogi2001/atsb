# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Reads the web interface of a running stagebox: boxes/behringer-sd16/soundgrid/docs/http-api.md.

READ ONLY. `Page` is the whole list of what this program may ask, and there is no other way to the network than `get`: the same
interface changes gain and 48 V. Whoever answers may be anybody: the answer has a limit in size and time, every value a type and a
range, and a page that does not look like ours is no stagebox."""
from __future__ import annotations

import json
import re
import socket
import time
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address

PORT = 80
LIMIT = 16 << 10            # bytes of one answer; ours have about 1 KB
CONNECT, ANSWER = 0.4, 1.0  # seconds
RATES = (44100, 48000, 88200, 96000)
MAX_CHANNELS = 32
MAX_TEXT = 40


class Page(Enum):
    STATE = "/s"
    DETAILS = "/d"


class NoStagebox(Exception):
    """Nobody answered, or not a stagebox."""


@dataclass(frozen=True)
class State:
    """`label`: None from a firmware that names no mode. `lv1`: None if the firmware does not know LV1. `playing`: streams that play
    and all there are, None without the list."""
    label: str | None
    clock: int
    rate: int
    lv1: bool | None
    playing: tuple[int, int] | None
    damaged: int
    gaps: int
    gain: tuple[int, ...]
    p48: tuple[int, ...]
    inputs: tuple[int, ...]
    outputs: tuple[int, ...]
    firmware: str = ""          # the build, which names the box in SoundGrid


@dataclass(frozen=True)
class Details:
    mac: str
    name: str
    version: str                # empty from a firmware that tells none
    link: tuple[bool, bool]
    port: int
    lost: int


def _complete(data: bytes) -> bool:
    """The whole length that the answer announces is there. Without an announced length only the end of the connection says it."""
    head, end, body = data.partition(b"\r\n\r\n")
    length = re.search(rb"(?i)\r\ncontent-length: *(\d{1,9}) *(?:\r\n|$)", head)
    return bool(end and length) and len(body) >= int(length[1])


def get(address: IPv4Address, page: Page, port: int = PORT) -> dict:
    """One request on a connection of its own. Raise NoStagebox unless a JSON object came back in time."""
    if not isinstance(page, Page):
        raise PermissionError("the live side only reads")
    end = time.monotonic() + CONNECT + ANSWER
    try:
        with socket.create_connection((str(address), port), timeout=CONNECT) as s:
            s.sendall(f"GET {page.value} HTTP/1.1\r\nHost: {address}\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while (left := end - time.monotonic()) > 0:
                s.settimeout(left)
                part = s.recv(4096)
                if not part:
                    break
                data += part
                if len(data) > LIMIT:
                    raise NoStagebox("too long")
                if _complete(data):                 # the other side may leave the connection open
                    break
            else:
                raise NoStagebox("too slow")
        head, _, body = data.partition(b"\r\n\r\n")
        if head.split(b" ")[1:2] != [b"200"] or not head.startswith(b"HTTP/1."):
            raise NoStagebox("not a page of a stagebox")
        found = json.loads(body)
    except (OSError, ValueError, RecursionError) as e:
        raise NoStagebox(repr(e)) from e
    if not isinstance(found, dict):
        raise NoStagebox("not an object")
    return found


# -- what the values may be --------------------------------------------------------------------------

def _number(d: dict, key: str, low: int, high: int, default: int | None = None) -> int:
    v = d.get(key, default)
    if not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high:
        raise NoStagebox(f"{key}: {str(v)[:20]!r}")
    return v


def _numbers(d: dict, key: str, low: int, high: int, count: int | None = None) -> tuple[int, ...]:
    v = d.get(key)
    if not isinstance(v, list) or not 0 < len(v) <= MAX_CHANNELS or count is not None and len(v) != count or \
            any(not isinstance(x, int) or isinstance(x, bool) or not low <= x <= high for x in v):
        raise NoStagebox(key)
    return tuple(v)


def _text(d: dict, key: str) -> str:
    """One short line of letters that can be shown."""
    v = d.get(key, "")
    if not isinstance(v, str):
        raise NoStagebox(key)
    return "".join(x for x in v if x.isprintable())[:MAX_TEXT].strip()


def state(d: dict) -> State:
    gain, p48 = _numbers(d, "gain", -20, 100), _numbers(d, "p48", 0, 1)
    inputs, outputs = _numbers(d, "in", -200, 20), _numbers(d, "out", -200, 20)
    if len(gain) != len(p48) or len(gain) != len(inputs) or not isinstance(d.get("firmware"), str):
        raise NoStagebox("not the state of a stagebox")
    streams = _numbers(d, "state", 0, 255) if "state" in d else None
    return State(_text(d, "label") if "label" in d else None, _number(d, "clock", 0, 3),
                 _number(d, "rate", 0, 1_000_000), bool(_number(d, "lv1", 0, 1)) if "lv1" in d else None,
                 (sum(x == 3 for x in streams), len(streams)) if streams else None, _number(d, "damaged", 0, 1 << 32, 0),
                 _number(d, "gaps", 0, 1 << 32, 0), gain, p48, inputs, outputs, _text(d, "firmware"))


def details(d: dict) -> Details:
    mac = _numbers(d, "mac", 0, 255, 6)
    if not any(mac):
        raise NoStagebox("no address")
    a, b = _numbers(d, "link", 0, 1, 2)
    return Details(bytes(mac).hex(":"), _text(d, "name"), _text(d, "version"), (bool(a), bool(b)), _number(d, "port", 0, 1), _number(d, "lost", 0, 1 << 32))
