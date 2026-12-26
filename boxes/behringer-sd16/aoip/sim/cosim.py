# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The simulated unit, for a test that is the network around it while the simulation runs: sim/tb_top.v with SYSTEM, the firmware on
its processor. The bench stops every 100 us, says what the unit has sent, and takes the frames that are due next (sim/rmii.v, LIVE).
Everything goes through the pipes of the simulator; nothing touches a network.

Times are ns of the simulation. A frame is the bytes on the wire without the check sequence."""
import subprocess
import sys
import zlib
from pathlib import Path

SD16 = Path(__file__).resolve().parent.parent / 'base/sd16'
sys.path.insert(0, str(SD16 / 'tests' / 'host'))
import net_bench as nb  # noqa: E402

PERIOD = 10                                                  # ns of a period of the player
STEP = 100_000                                               # ns between two stops of the bench (STEP of rmii_player)
PREAMBLE = 640                                               # ns from the start of a frame to the end of its start delimiter
AT_PINS = 24                                                 # ns from there to the first bit behind it at the pins of the unit (tb_top.v)


def moved(ip):
    """The unit has another address from now on: every frame to it that net_bench builds goes there."""
    for build in (nb.ip, nb.udp, nb.tcp):
        build.__defaults__ = tuple(ip if x == nb.IP_US else x for x in build.__defaults__)
    nb.IP_US = ip


class Sim:
    """The running simulation. `hear` are called with (time of the start delimiter, frame) for every frame of the unit through port A, `hear_b` the
    same for port B, `each` at every stop of the bench."""

    def __init__(self, folder, switch=0, turned=None):
        """`switch`: position of the OUT switch, 0 1-8, 1 9-16, 2 17-24. `turned`: (position, ms), somebody turns it then."""
        self.folder = Path(folder)
        plays = ['vvp', '-n', 'tb.vvp', '+out=%d' % switch] + (['+turned=%d' % turned[0], '+at=%d' % turned[1]] if turned else [])
        self.run = subprocess.Popen(plays, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.now, self.stopped, self.waiting, self.hear, self.hear_b, self.each = 0, False, [], [], [], []
        self.sent, self.sent_b = [], []                      # every frame of the unit through A, through B
        self.fresh, self.fresh_b = [], []                    # those of the last step
        self.numbers = 0                                     # frames given to send() until now
        self.handed, self.landed, self.arrived = ([], []), [0, 0], {}    # frames given to the bench for each port, in order, and how many of them have come; when the delimiter of each ended
        self.plug = None                                     # an order for the cables, for the next stop
        self.wire = open(self.folder / 'wire.txt', 'w', buffering=1)     # both directions, for whoever looks for a fault

    def cables(self, a, b):
        """From the next stop on: 1 in, 0 out. At the start A is in and B out."""
        self.plug = 'C %d %d\n' % (a, b)

    def send(self, frame, at=0, side=0):
        """Puts `frame` on the wire of port A, or of B for `side` = 1, at `at`, or as soon as can be. Returns its number: `arrived` has the time at which its start
        delimiter ended, once it is there; a frame waits for the one before it."""
        self.numbers += 1
        self.waiting.append((max(at, self.now + PERIOD), frame, self.numbers, side))
        return self.numbers

    def step(self):
        """Runs to the next stop of the bench. Returns the frames that the unit sent through A meanwhile."""
        if self.stopped:                                     # the bench waits for the frames that begin before its next stop
            due = sorted((f for f in self.waiting if f[0] < self.now + STEP), key=lambda f: f[0])
            self.waiting = [f for f in self.waiting if f[0] >= self.now + STEP]
            if self.plug:
                self.wire.write('%d %s' % (self.now, self.plug))
                self.run.stdin.write(self.plug)
                self.plug = None
            for at, frame, number, side in due:
                self.handed[side].append(number)
                self.wire.write('%d %s %s\n' % (at, ('>', '>B')[side], frame.hex()))
                self.run.stdin.write('FG'[side] + ' %08x%04x00%s\n' % (at // PERIOD, len(frame), frame.hex()))
            self.run.stdin.write('.\n')
            self.run.stdin.flush()
        self.fresh, self.fresh_b = [], []
        while True:
            line = self.run.stdout.readline()
            assert line, 'the simulation has ended by itself: ' + self.folder.name
            word = line.split()
            if word[0] == 't':
                self.now, self.stopped = int(word[1]) * PERIOD, True
                break
            if word[0] in ('r', 's'):
                side = 'rs'.index(word[0])
                self.arrived[self.handed[side][self.landed[side]]] = int(word[1])
                self.landed[side] += 1
                continue
            side = word[0] == 'B'
            if len(word) == 3 + side and word[side].isdigit():       # a frame of the unit: silence before it, time, bytes
                at, text = word[1 + side:]
                frame = bytes.fromhex(text)
                assert zlib.crc32(frame[:-4]) == int.from_bytes(frame[-4:], 'little'), 'check sequence of a frame of the unit'
                self.wire.write('%s %s %s\n' % (at, ('<', '<B')[side], text[:-8]))
                (self.fresh_b if side else self.fresh).append((int(at), frame[:-4]))
            else:
                print('  bench:', line.rstrip())
        self.sent += self.fresh
        self.sent_b += self.fresh_b
        for frames, listeners in ((self.fresh, self.hear), (self.fresh_b, self.hear_b)):
            for at, frame in frames:
                for hear in listeners:
                    hear(at, frame)
        for each in self.each:
            each()
        return self.fresh

    def until(self, at):
        while self.now < at:
            self.step()

    def end(self):
        """Lets the bench write its files and stop."""
        self.run.stdin.write('E\n')
        self.run.stdin.flush()
        rest = self.run.stdout.read()
        self.wire.close()
        assert self.run.wait() == 0, rest


def readdressed(f, src, dst, mac, from_mac):
    """The TCP frame `f` as it is between two other hosts."""
    t = f[34:14 + int.from_bytes(f[16:18], 'big')]
    t = t[:16] + bytes(2) + t[18:]
    return nb.ip(6, t[:16] + nb.csum(nb.pseudo(src, dst, 6, len(t)) + t).to_bytes(2, 'big') + t[18:], src, dst, mac=mac, from_mac=from_mac)


class Browser:
    """What net_bench.Client of the sd16 target wants of a bench, so that the same browser talks to the simulated unit: a frame goes
    in, and the TCP frames that come back within a while are the answer. `far`: (address of the browser, IPv4 and Ethernet address of the unit) if it is in
    the network of port B; the client itself knows only the addresses of net_bench."""

    def __init__(self, sim, far=None, quiet=1_500_000, longest=25_000_000):
        self.sim, self.far, self.quiet, self.longest, self.ms = sim, far, quiet, longest, 0

    def heard(self, since, first=True):
        got, last = [], self.sim.now
        while self.sim.now - since < self.longest and (self.sim.now - last < self.quiet if got or not first else True):
            frames = self.sim.step()
            for at, f in self.sim.fresh_b if self.far else frames:
                if f[12:14] == b'\x08\0' and f[23] == 6:
                    if self.far:
                        assert f[26:34] == self.far[1] + self.far[0] and f[6:12] == self.far[2], 'an answer with the addresses of the other port'
                        f = readdressed(f, nb.IP_US, nb.IP_HOST, f[:6], nb.US)
                    got.append(nb.Sent(f[:14 + int.from_bytes(f[16:18], 'big')]))        # without what fills a short frame up
                    last = self.sim.now
        return got

    def rx(self, frame):
        self.sim.send(readdressed(frame, *self.far, nb.HOST) if self.far else frame, side=int(bool(self.far)))
        return self.heard(self.sim.now, first=bool(frame[47] & (nb.SYN | nb.FIN | nb.PSH)))      # a bare acknowledgement may get no answer

    def tick(self, ms=0, link=1, port=0):
        self.ms += ms
        return self.heard(self.sim.now, first=False)
