#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""A service that is none: it speaks section 2 of ../../interfaces.md on a socket, for the window and its pictures.

    fake_service.py PATH [--out 32] [--in 4] [--faults one-network] [--clock none] [--driver away] [--b none] ...
    fake_service.py --check        talks to itself once and says what it found

Levels move, orders are obeyed and kept in memory, nothing touches audio or a network. PATH is never under /var/run."""
import argparse
import asyncio
import json
import math
import os
import random
import sys
import tempfile
import time

# What --faults puts on the inputs, one after the other.
INPUT_STATES = {"none": ["A and B"], "one-network": ["A and B", "A and B", "A only", "A and B", "A and B", "A and B", "B only"],
                "all": ["A and B", "A and B", "A only", "B only", "asked for", "not found", "other rate", "no connection", "refused"]}
NAMES = ["Kick", "Snare", "Vox 1", "Vox 2", "Bass", "Gtr L", "Gtr R", "Keys"]
MOST = 64
INTERFACES = [{"interface": "en7", "label": "USB 10/100/1000 LAN", "ip": "192.0.2.10"},
              {"interface": "en21", "label": "Ethernet Adapter", "ip": "198.51.100.10"},
              {"interface": "en0", "label": "Wi-Fi", "ip": "203.0.113.7"}]


class Fake:
    def __init__(self, a):
        self.a = a
        self.on, self.name, self.rate, self.outs, self.ins, self.latency = not a.off, "ATSB-MAC", a.rate, a.outs, a.ins, 5
        self.lead, self.remote_address = a.lead or ("prefer" if a.clock == "leading" else "never"), False
        self.transmit, self.receive = not a.no_transmit, not a.no_receive
        self.chosen = ["en7", "" if a.b == "none" else "en21"]
        self.sources = ["mac"] * MOST
        self.tone = {"kind": "sine", "hz": 1000, "dbfs": -40}
        self.counts, self.since = [0, 0, 0], time.strftime("%H:%M:%S")
        self.random = random.Random(a.seed)

    def usb(self, n):
        return self.a.usb in ("ab"[n], "both")

    def network(self, n):
        name = self.chosen[n]
        if not name:
            return {"interface": "", "label": "", "ip": "", "speed": 0, "usb": False, "state": "not used", "out_mbps": 0, "in_mbps": 0}
        found = next((i for i in INTERFACES if i["interface"] == name), {"label": name, "ip": ""})
        if (self.a.a, self.a.b)[n] == "no-address":
            return {"interface": name, "label": found["label"], "ip": "", "speed": 0, "usb": self.usb(n), "state": "no address", "out_mbps": 0, "in_mbps": 0}
        busy = self.on and self.a.clock in ("locked", "leading")
        mbps = round((self.outs + self.ins) / 2 * self.rate * 27e-6 + self.random.uniform(-0.05, 0.05), 1) if busy else 0
        return {"interface": name, "label": found["label"], "ip": found["ip"], "speed": 1000, "usb": self.usb(n), "state": "in use" if busy else "not used",
                "out_mbps": mbps, "in_mbps": mbps}

    def level(self, n, t):
        """Something like music: a slow swell with quick peaks, another one on every channel."""
        if self.a.silent or not self.on:
            return -120
        swell = math.sin(t * (0.6 + 0.11 * n) + n) * 14
        return round(min(0, -22 + swell + self.random.uniform(-6, 6) + (16 if self.random.random() < 0.02 else 0)), 1)

    def state(self):
        t, both = time.monotonic(), self.chosen[1] and self.a.b == "ok" and self.a.a == "ok"
        ways = "A and B" if both else "A only"
        outputs, inputs = [], []
        faulty, states = self.a.faults != "none", INPUT_STATES[self.a.faults]
        for n in range(self.outs):
            source = self.sources[n]
            peak = {"mac": self.level(n, t), "tone": self.tone["dbfs"] if self.on else -120, "off": -120}[source]
            to = [{"unit": "Multicast" if n == 2 else f"SD16-{n // 16 + 1}", "ways": ways}] + ([{"unit": "192.0.2.20", "ways": "A only"}] if n == 1 and faulty else [])
            sent = self.transmit and self.on
            outputs.append({"source": source, "peak_db": peak if sent else -120, "to": to if (n < self.outs - 1 or self.outs < 3) and sent else []})
        for n in range(self.ins):
            patched = (n < self.ins - 1 or self.ins < 3) and self.receive
            state = states[n % len(states)] if both else "A only"
            heard = patched and self.on and state in ("A and B", "A only", "B only")
            channel = NAMES[n] if n < len(NAMES) and self.ins <= 8 else f"{n % 16 + 1:02}"
            inputs.append({"peak_db": self.level(n + MOST, t) if heard else -120,
                           "from": {"channel": channel, "unit": f"SD16-{n // 16 + 1}"} if patched else None, "state": state if patched else ""})
        if self.a.count:
            self.counts[0] += self.random.random() < 0.3
        return {"version": "0.2.0", "on": self.on, "name": self.name, "rate": self.rate, "channels_out": self.outs, "channels_in": self.ins, "latency_ms": self.latency,
                "transmit": self.transmit, "receive": self.receive,
                "clock": self.a.clock, "lead": self.lead, "leader": "02:53:3d:3d:fc:96" if self.a.clock != "none" else "", "driver": self.a.driver, "remote_address": self.remote_address,
                "networks": [self.network(0), self.network(1)], "interfaces": INTERFACES, "outputs": outputs, "inputs": inputs, "tone": self.tone,
                "gaps": self.counts[0], "late": self.counts[1], "lost": self.counts[2], "since": self.since}

    def obey(self, order):
        """The text of a refusal, or None."""
        if self.a.refuse:
            return "This order cannot be carried out now."
        key = next(iter(order), None)
        value = order.get(key)
        if key == "on":
            self.on = bool(value)
        elif key == "name":
            self.name = str(value)[:31]
        elif key == "rate" and value in (48000, 96000):
            self.rate = value
        elif key in ("channels_out", "channels_in"):
            wanted = (order.get("channels_out", self.outs), order.get("channels_in", self.ins))
            if not all(isinstance(n, int) and 1 <= n <= MOST for n in wanted):
                return f"Channels: 1 to {MOST} each way."
            self.outs, self.ins = wanted
        elif key == "latency_ms" and value in (1, 2, 5, 10):
            self.latency = value
        elif key == "lead" and value in ("never", "auto", "prefer"):
            if value != "never" and self.usb(0):
                return "Leading the clock needs a Thunderbolt or built-in Ethernet port on network A."
            self.lead = value
        elif key == "remote_address":
            self.remote_address = bool(value)
        elif key in ("transmit", "receive"):
            if not value and not (self.receive if key == "transmit" else self.transmit):
                return "Transmit and receive cannot both be off. Use Off instead."
            setattr(self, key, bool(value))
        elif key == "networks" and len(value) == 2 and value[0] and value[0] != value[1]:
            self.chosen = list(value)
        elif key == "output" and value == 0:
            self.sources = [order["source"]] * MOST
        elif key == "output" and 1 <= value <= self.outs:
            self.sources[value - 1] = order["source"]
        elif key == "tone":
            self.tone = {"kind": value["kind"], "hz": value["hz"], "dbfs": min(-6, value["dbfs"])}
        elif key == "reset_counts":
            self.counts, self.since = [0, 0, 0], time.strftime("%H:%M:%S")
        elif key != "input":
            return f"Not possible: {json.dumps(order)}"
        return None

    async def client(self, reader, writer):
        async def orders():
            while line := await reader.readline():
                if self.a.log:
                    print(line.decode().strip(), flush=True)
                refusal = self.obey(json.loads(line))
                if refusal:
                    writer.write(json.dumps({"error": refusal}).encode() + b"\n")

        task = asyncio.ensure_future(orders())
        try:
            while not task.done():
                writer.write(b'{"version":"9"}\n' if self.a.bad else json.dumps(self.state()).encode() + b"\n")
                await writer.drain()
                await asyncio.sleep(0.1)
        except ConnectionError:
            pass
        task.cancel()
        writer.close()


async def serve(fake, path):
    if os.path.exists(path):
        os.unlink(path)
    async with await asyncio.start_unix_server(fake.client, path):
        await asyncio.Event().wait()


async def check(a):
    path = os.path.join(tempfile.mkdtemp(), "control.sock")
    server = asyncio.ensure_future(serve(Fake(a), path))
    await asyncio.sleep(0.2)
    reader, writer = await asyncio.open_unix_connection(path)
    first = json.loads(await reader.readline())
    assert (len(first["outputs"]), len(first["inputs"])) == (first["channels_out"], first["channels_in"]) == (a.outs, a.ins), first
    writer.write(b'{"channels_out":32,"channels_in":3}\n{"output":0,"source":"tone"}\n{"tone":{"kind":"pink","hz":440,"dbfs":0}}\n{"channels_in":65}\n')
    await asyncio.sleep(0.3)
    lines = [json.loads(await reader.readline()) for _ in range(5)]
    assert sum("error" in line for line in lines) == 1, "the one wrong order is refused"
    last = [line for line in lines if "error" not in line][-1]
    assert (len(last["outputs"]), len(last["inputs"])) == (32, 3) and last["outputs"][31]["source"] == "tone" and last["tone"]["dbfs"] == -6, last
    server.cancel()
    os.unlink(path)
    print("ok  fake service: state, orders, refusal")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", dest="outs", type=int, default=4, choices=range(1, MOST + 1), metavar="1-64", help="channels sent")
    ap.add_argument("--in", dest="ins", type=int, default=4, choices=range(1, MOST + 1), metavar="1-64", help="channels received")
    ap.add_argument("--faults", default="none", choices=tuple(INPUT_STATES), help="channels over one network, or every state an input can have")
    ap.add_argument("--rate", type=int, default=96000, choices=(48000, 96000))
    ap.add_argument("--off", action="store_true")
    ap.add_argument("--clock", default="locked", choices=("locked", "leading", "heard", "none"))
    ap.add_argument("--usb", default="none", choices=("none", "a", "b", "both"), help="which networks are USB adapters")
    ap.add_argument("--lead", choices=("never", "auto", "prefer"))
    ap.add_argument("--driver", default="running", choices=("running", "ready", "away"))
    ap.add_argument("--a", default="ok", choices=("ok", "no-address"))
    ap.add_argument("--b", default="ok", choices=("ok", "no-address", "none"))
    ap.add_argument("--no-transmit", action="store_true")
    ap.add_argument("--no-receive", action="store_true")
    ap.add_argument("--refuse", action="store_true", help="every order is refused")
    ap.add_argument("--bad", action="store_true", help="lines that are not the contract")
    ap.add_argument("--silent", action="store_true", help="no level anywhere")
    ap.add_argument("--count", action="store_true", help="the gap counter runs")
    ap.add_argument("--log", action="store_true", help="print every order that arrives")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.check:
        return asyncio.run(check(a))
    if not a.path or os.path.realpath(a.path).startswith(os.path.realpath("/var/run")):
        sys.exit("give a path for the socket, not under /var/run")
    try:
        asyncio.run(serve(Fake(a), a.path))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
