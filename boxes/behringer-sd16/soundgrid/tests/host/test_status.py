#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The tool that asks an SD16 for its status record (tools/diagnostics/sd16_status.py, raw_ethernet.py), against the control
plane in C. No network: the link is replaced by the firmware built for the host. Usage: test_status.py <sgtest>"""
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../../../tools/diagnostics'))
import raw_ethernet  # noqa: E402
import sd16_status  # noqa: E402

UNIT, US, OTHER = bytes.fromhex('02003a000001'), bytes.fromhex('020000000002'), bytes.fromhex('020000000003')


class FakeLink:
    """The unit behind a link that loses the first `lost` requests and also brings frames of others. `old`: it has no record and
    answers with the number 1, like any property it does not know."""

    def __init__(self, prog, lost=0, old=False):
        self.prog, self.lost, self.old, self.sent, self.arrived = prog, lost, old, 0, []

    def send(self, frame):
        self.sent += 1
        self.arrived = [frame, OTHER + UNIT + frame[12:], US + OTHER + bytes(60)]
        if self.sent > self.lost:
            out = subprocess.run([self.prog, 'IONIC', UNIT.hex()], input='H 0 0 %s\n' % frame.ljust(60, b'\0').hex(),
                                 capture_output=True, text=True, check=True).stdout
            reply = [bytes.fromhex(x[2:]) for x in out.splitlines() if x.startswith('F ')][0]
            if self.old:
                reply = reply[:44] + struct.pack('<HHI', 4, 0, 1)
            self.arrived += [OTHER + reply[6:], US + OTHER + reply[12:], reply]     # to another host, from another unit, ours

    def receive(self, _seconds):
        yield from self.arrived


def main():
    errors = []

    def check(name, got, want):
        if got != want:
            errors.append('%s: %s, want %s' % (name, got, want))

    for lost, sent in ((0, 1), (2, 3), (9, 3)):
        link = FakeLink(sys.argv[1], lost)
        r = sd16_status.ask(link, UNIT, US)
        check('%d requests lost, sent' % lost, link.sent, sent)
        check('%d requests lost, answered' % lost, r is not None and (r['version'], r['words'], r['rate']) == (1, 21, 48000), lost < 3)
    check('silence', sd16_status.ask(FakeLink(sys.argv[1], 9), UNIT, US), None)

    words = [1, 20, 48000] + [0] * 17
    for more, said in (([], 'none in this image'), ([6], 'left off their pads'), ([1], 'on their pads')):
        w = words[:1] + [20 + len(more)] + words[2:] + more
        r = sd16_status.records(struct.pack('<IIHH', 0, sd16_status.PROPERTY, 4 * len(w), 1) + struct.pack('<%dI' % len(w), *w))
        check('digital outputs', len(r) == 1 and 'digital outputs 9 to 12: ' + said in sd16_status.show(r[0]), True)

    link = FakeLink(sys.argv[1], old=True)
    check('image without the record', (sd16_status.ask(link, UNIT, US), link.sent), ({}, 1))

    # What a BPF device gives: 18 bytes of header, padding, frames of any length; one of them cut short
    frames = [bytes([n & 255]) * n for n in (60, 61, 142, 1514)]
    buf = b''
    for f, whole in [(frames[0], 60), (frames[1], 61), (bytes(64), 900), (frames[2], 142), (frames[3], 1514)]:
        buf += (struct.pack('<iiIIH', 1, 2, len(f), whole, 18) + f).ljust((18 + len(f) + 3) & ~3, b'\0')
    check('frames of a BPF read', list(raw_ethernet.bpf_frames(buf)), frames)
    check('empty BPF read', list(raw_ethernet.bpf_frames(b'')), [])

    print('\n'.join(errors + ['FAILED' if errors else 'OK']))
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
