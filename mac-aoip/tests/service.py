#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The program as a service on loopback, with this file in place of the window: every order of interfaces.md, the state line, and what is there again after a restart.

Argument: the program. Ports are moved, folder and socket are temporary: a running service is not touched."""
import json
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class Window:
    def __init__(self, path):
        end = time.time() + 5
        while True:
            self.s = socket.socket(socket.AF_UNIX)
            try:
                self.s.connect(str(path))
                break
            except OSError:
                assert time.time() < end, "no socket"
                time.sleep(0.05)
        self.s.settimeout(3)
        self.lines = self.s.makefile("r")

    def next(self):
        return json.loads(self.lines.readline())

    def say(self, order):
        self.s.sendall((json.dumps(order) + "\n").encode())

    def until(self, what, check):
        end = time.time() + 8
        while True:
            v = self.next()
            if "error" not in v and check(v):
                return v
            assert time.time() < end, (what, v)

    def refused(self, order):
        self.say(order)
        return next(v["error"] for v in iter(self.next, None) if "error" in v)


def controller():
    """Channels out and in, as a controller reads them."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(2)
    s.sendto(struct.pack(">5H", 0x2809, 10, 1, 0x1000, 0), ("127.0.0.1", 24440 + 22000))
    return struct.unpack(">2H", s.recv(200)[12:16])


def board():
    """What the unit offers a controller, as its record says."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind(("224.0.0.231", 8702 + 22000))
    s.setsockopt(socket.IPPROTO_IP, 80, struct.pack("IBBH4s120x", socket.if_nametoindex("lo0"), 16, 2, 0, socket.inet_aton("224.0.0.231")))
    s.settimeout(3)
    while True:
        d = s.recv(1500)
        if d[26:28] == b"\0\x60":
            return struct.unpack(">I", d[52:56])[0]


def main():
    folder = Path(tempfile.mkdtemp())
    path = folder / "run" / "control.sock"
    start = lambda: subprocess.Popen([sys.argv[1], "--service", "--folder", str(folder), "--control", str(path), "--test-ports", "22000"])
    p = start()
    try:
        w = Window(path)
        v = w.next()
        assert (v["on"], v["name"], v["rate"], v["channels_out"], v["channels_in"], v["latency_ms"], v["clock"], v["driver"]) == (True, "ATSB-MAC", 96000, 4, 4, 5, "none", "away"), v
        assert [n["state"] for n in v["networks"]] == ["not used"] * 2 and len(v["outputs"]) == len(v["inputs"]) == 4
        assert not v["remote_address"] and v["lead"] == "never" and [n["usb"] for n in v["networks"]] == [False] * 2, "nothing that was not asked for"
        assert all(o["source"] == "mac" for o in v["outputs"]) and any(i["label"] for i in v["interfaces"])
        t = time.time()
        for _ in range(10):
            w.next()
        assert 0.7 < time.time() - t < 1.5, "10 a second"
        for order, check in (
            ({"networks": ["lo0", ""]}, lambda v: v["networks"][0]["state"] == "in use" and v["networks"][0]["ip"] == "127.0.0.1"),
            ({"channels_out": 64, "channels_in": 3}, lambda v: (len(v["outputs"]), len(v["inputs"])) == (64, 3) and controller() == (64, 3)),
            ({"channels_in": 64}, lambda v: controller() == (64, 64)),
            ({"channels_out": 16, "channels_in": 16}, lambda v: len(v["outputs"]) == len(v["inputs"]) == 16),
            ({"transmit": False}, lambda v: not v["transmit"] and v["receive"] and controller() == (0, 16)),
            ({"transmit": True}, lambda v: controller() == (16, 16)),
            ({"receive": False}, lambda v: controller() == (16, 0)),
            ({"receive": True}, lambda v: controller() == (16, 16)),
            ({"rate": 48000}, lambda v: v["rate"] == 48000),
            ({"latency_ms": 2}, lambda v: v["latency_ms"] == 2),
            ({"name": "STAGE-1"}, lambda v: v["name"] == "STAGE-1"),
            ({"output": 0, "source": "off"}, lambda v: all(o["source"] == "off" for o in v["outputs"])),
            ({"output": 3, "source": "tone"}, lambda v: [o["source"] for o in v["outputs"]].count("tone") == 1),
            ({"tone": {"kind": "pink", "hz": 440, "dbfs": 0}}, lambda v: v["tone"] == {"kind": "pink", "hz": 440, "dbfs": -6}),
            ({"input": 16, "from": {"channel": "Kick in", "unit": "SD16-1"}}, lambda v: v["inputs"][15]["from"] == {"channel": "Kick in", "unit": "SD16-1"} and v["inputs"][15]["state"] == "not found"),
            ({"transmit": False}, lambda v: not v["transmit"]),
            ({"lead": "auto"}, lambda v: v["lead"] == "auto"),
            ({"remote_address": True}, lambda v: v["remote_address"] and board() & 0x4000),
            ({"remote_address": False}, lambda v: not v["remote_address"] and not board() & 0x4000),
            ({"on": False}, lambda v: not v["on"] and v["networks"][0]["state"] == "no address"),
        ):
            w.say(order)
            w.until(order, check)
        for order in ({"receive": False}, {"rate": 44100}, {"channels_out": 0}, {"channels_in": 65}, {"input": 1, "from": {"channel": "a\tb", "unit": "c"}}, {"latency_ms": 3}, {"name": "a b"}, {"networks": ["lo0", "lo0"]}, {"fly": 1}):
            assert len(w.refused(order)) > 5
        w.say({"latency_ms": 10})
        w.until("the last change", lambda v: v["latency_ms"] == 10)
        p.terminate()
        assert p.wait(3) == 0 and not path.exists()
        p = start()
        v = Window(path).next()
        assert (v["on"], v["name"], v["rate"], v["channels_out"], v["channels_in"], v["latency_ms"]) == (False, "STAGE-1", 48000, 16, 16, 10)
        assert [o["source"] for o in v["outputs"]] == ["off", "off", "mac"] + ["off"] * 13, "no tone after a start"
        assert v["inputs"][15]["from"] == {"channel": "Kick in", "unit": "SD16-1"} and v["networks"][0]["interface"] == "lo0"
    finally:
        p.kill()
    print("ok  the service, its window and its settings")


main()
