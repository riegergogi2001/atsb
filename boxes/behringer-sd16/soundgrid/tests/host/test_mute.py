#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Silence of an input around a switch of its 48 V (fw/sg_mute.c). usage: test_mute.py <sgtest>

The same commands are played twice, with the silence and without it. Everything that is sent, to the network and to the
original controller, must be the same at the same command: the silence can then not cause, delay or repeat a 48 V command. And the
digital level of every input must be, after every command, the one without the silence, or 0: from a change of its own 48 V to
1,000 ms after the original controller has read the message with it, or to 31,000 ms after the change if it has not read it by then.
That is worked out here from the commands and a mailbox of one
message, read 40 ms after it was written."""
import random
import struct
import sys
from test_sg import C1, MASTERS, dna_mac, header, run_bench

MAC, M, MUTE, WAIT = dna_mac(0x3b), MASTERS[0], 1000, 31000


def frame(svc, op, body=b''):
    return (MAC + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 2) + body).hex()


def micro(cmd, *d):
    odd = bytes([cmd, *d]).ljust(33, b'\0')
    odd += bytes([sum(odd) & 255])
    data = bytes(x for i, o in enumerate(odd) for x in (3 if i == 0 else 2, o))
    return frame(2, 0x16, struct.pack('<IHH', 0x45, len(data), 1) + data)


def v48(ch, on): return ('48V', ch, on), micro(8, ch, on)
def gain(ch, db): return None, micro(7, ch, db + 3)
def reads(yes): return None, yes         # the controller reads its messages from now on, or not
def clock(who, rate): return None, frame(2, 0x11, struct.pack('<6sBBII', who, 1, 2, rate, 1))
RELEASE, CLAIM = (None, frame(0, 0x0a)), (None, frame(0, 0x05, struct.pack('<I', 1)))


def play(name, script, until, first=0):
    """`script`: (ms, command). A call every 5 ms, as the main loop but slower."""
    cmds, notes, todo = [], [], sorted(script, key=lambda x: x[0])
    for ms in range(0, until, 5):
        while todo and todo[0][0] <= ms:
            _, (note, f) = todo.pop(0)
            cmds.append('%s %d %d %s' % ('H' if isinstance(f, str) else 'K', 48 * ms, first + ms & 0xffffffff, f if isinstance(f, str) else int(f))); notes.append((ms, note))
        cmds.append('T %d %d' % (48 * ms, first + ms & 0xffffffff)); notes.append((ms, None))
    with_, without = (run_bench(BENCH, cmds, ('IONIC', MAC.hex()), {'SGTEST_PREAMPS': '1', 'SGTEST_MUTE': x}) for x in '10')
    sent = lambda got: [[x for x in g if x[0] != 'L'] for g in got]
    assert sent(with_) == sent(without), name + ': the silence changes what is sent'
    level, plain, on = [8192] * 16, [8192] * 16, [0] * 16
    until_, unread = [-1] * 16, [False] * 16             # silent before this; the controller does not have the new 48 V yet
    box, box_ms, relay, due, reading = None, 0, [0] * 16, False, True      # 48 V in the mailbox, as read, a message to write, the controller reads
    silent, commands = 0, 0
    for (ms, note), cmd, a, b in zip(notes, cmds, with_, without):
        if reading and box is not None and ms - box_ms >= 40:
            relay, box = box, None
        if cmd[0] == 'K':
            reading = cmd.endswith('1')
        if note:
            _, ch, new = note
            if on[ch] != new:
                until_[ch], unread[ch] = ms + WAIT, None         # looked at from the next command on
                commands += 1
            on[ch] = new
        for ch in range(16):
            # With another message due, the program sees that this one was read when it writes that: one turn of its loop later.
            if unread[ch] and relay[ch] == on[ch] and (not due if box is None else box[ch] == on[ch]):
                until_[ch], unread[ch] = ms + MUTE if ms < until_[ch] else -1, False
            unread[ch] = unread[ch] is None or unread[ch]
        due |= any(x[0] == 'P' for x in a)
        if due and box is None:
            box, box_ms, due = on[:], ms, False
        for got, to in ((a, level), (b, plain)):
            for x in got:
                if x[0] == 'L' and int(x.split()[1]) < 16:
                    to[int(x.split()[1])] = int(x.split()[2])
        want = [0 if ms < u else p for u, p in zip(until_, plain)]
        assert level == want, '%s: %d ms, levels %s, expected %s' % (name, ms, level, want)
        silent += note is None and cmd[0] == 'T' and level.count(0)
    assert level == plain and 0 not in level, name + ': an input stays silent'
    messages = sum(x[0] == 'P' for g in with_ for x in g)
    print('  %-60s %3d changes of 48 V, %3d messages to the controller, ok' % (name, commands, messages))
    return silent * 5


def main():
    rnd = random.Random(3)
    assert play('nothing switched', [(100, gain(3, 20)), (2000, gain(3, 40))], 4000) == 0
    play('on, off 3 s later', [(100, v48(5, 1)), (3100, v48(5, 0))], 5000)
    assert play('the value that it has already', [(100, v48(5, 0)), (200, v48(6, 0))], 2000) == 0
    play('on, then on again while silent', [(100, v48(5, 1)), (900, v48(5, 1)), (1090, v48(5, 1))], 3000)
    for step in (5, 50, 400, 995, 1000):
        play('on, off, on, off, on every %d ms' % step, [(100 + i * step, v48(2, 1 - i % 2)) for i in range(5)], 8000)
    play('all 16 within 80 ms', [(100 + 5 * ch, v48(ch, 1)) for ch in range(16)], 3000)
    # The gain moves meanwhile: relays and trim, up and down, before, during and at the end.
    for a, b in ((0, 60), (60, 0), (43, 44), (44, 41), (-3, 2)):
        play('gain from %d to %d dB while silent' % (a, b), [(100, gain(7, a)), (1000, v48(7, 1)), (1300, gain(7, b)), (1900, gain(8, b)), (1990, gain(7, a)), (3000, gain(7, b))], 5000)
    # What happens to the unit meanwhile. No frame at all, as with the cable out, is the case above.
    play('sample rate changes while silent', [(50, clock(MAC, 48000)), (100, v48(1, 1)), (500, clock(MAC, 96000)), (700, clock(MAC, 44100))], 3000)
    play('clock role changes while silent', [(50, clock(MAC, 48000)), (100, v48(1, 1)), (400, clock(M, 48000)), (800, clock(MAC, 48000))], 3000)
    play('host lets go and comes back while silent', [(50, CLAIM), (100, v48(1, 1)), (300, RELEASE), (600, CLAIM), (620, v48(1, 1)), (640, v48(2, 1))], 3000)
    for first in (0xffffffff - 500, 0x7fffffff - 500, 65535 - 500):
        play('across %#x ms' % (first + 501), [(100, v48(4, 1)), (400, v48(9, 1)), (3000, v48(4, 0))], 5000, first)
    # The controller does not read: no link, or the LEDs say so. The relay moves when it reads again, and that must not be heard.
    for back in (1050, 1100, 2100, 5000, 30000):
        play('command read %d ms later' % (back - 100), [(50, reads(0)), (100, v48(5, 1)), (back, reads(1))], back + 2000)
    play('one input silent already, another command, both unread', [(100, v48(5, 1)), (600, reads(0)), (700, v48(6, 1)), (3000, reads(1))], 6000)
    play('gain moved at the end of a silence, unread', [(100, v48(5, 1)), (900, reads(0)), (950, gain(5, 40)), (2500, reads(1))], 5000)
    # How long, in ms: nothing but the 48 V of the input itself counts.
    turning = [(600 + 500 * i, gain(5, 60 - 20 * (i % 2))) for i in range(40)]
    def lasts(name, script, until, ms, first=0):
        took = play(name, script, until, first)
        assert ms <= took <= ms + 50, '%s: silent for %d ms, %d expected' % (name, took, ms)
    lasts('gain turned every 500 ms after the 48 V', [(100, v48(5, 1))] + turning, 25000, 1040)
    lasts('48 V of input 7 every 20 s, controller reads', [(100, v48(5, 1))] + [(20000 * i, v48(6, i % 2)) for i in range(1, 5)], 90000, 5 * 1040)
    lasts('read after 3 s, gain turned all along', [(50, reads(0)), (100, v48(5, 1))] + turning + [(3100, reads(1))], 25000, 4000)
    for first in (0, 0xffffffff - 20000):
        lasts('never read: open after 31 s, and for good', [(50, reads(0)), (100, v48(5, 1))] + turning, 100000, 31000, first)
    lasts('never read, input 7 switched later', [(50, reads(0)), (100, v48(5, 1)), (20000, v48(6, 1))], 100000, 62000)
    lasts('on and off before the controller reads, on read first', [(100, v48(5, 1)), (105, reads(0)), (200, v48(5, 0)), (3000, reads(1))], 9000, 3900)
    script = []
    for i in range(600):
        t = rnd.randrange(60000)
        script.append((t, rnd.choice([v48(rnd.randrange(16), rnd.randrange(2)), v48(rnd.randrange(3), rnd.randrange(2)), gain(rnd.randrange(16), rnd.randrange(-3, 61)),
                                      clock(rnd.choice([MAC, M]), rnd.choice([44100, 48000, 88200, 96000])), CLAIM, RELEASE, reads(0), reads(1), reads(1)])))
    play('600 commands at random in a minute', script + [(60000, reads(1))], 63000)
    print('OK')


BENCH = sys.argv[1]
main()
