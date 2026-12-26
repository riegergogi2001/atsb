#!/usr/bin/env python3
# Copyright (c) 2026 S32 AoIP port contributors
"""Prepares and checks the simulation of the whole gateware at its pins (tb_s32.v). usage: s32_top_test.py prepare|check <folder> <PORT_B>"""
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parents[2] / 'behringer-sd16/aoip/sim'))
from frames import MAC, MAC_B, play, sent_by, udp  # noqa: E402


def prepare(d):
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    # UDP frame at 10 ms (1,000,000 cycles of 10 ns), 60 bytes + 4 FCS = 64.
    frame = udp(4440, bytes(range(60 - 42)))  # 8-byte UDP header + 18-byte payload = 60 bytes
    assert len(frame) == 60
    play(str(d / 'frames.hex'), [(1_000_000, frame, 0)])
    # The same to port B a little later, and one that comes from ourselves through the other port.
    other = udp(4440, bytes(range(60 - 42)), to=MAC_B)
    play(str(d / 'frames_b.hex'), [(1_004_000, other, 0), (1_005_000, sent_by(MAC, other), 0)])
    # eth_rxq stores frame bytes without the FCS, in little-endian words.
    words = []
    for i in range(0, len(frame), 4):
        w = frame[i] | frame[i + 1] << 8 | frame[i + 2] << 16 | frame[i + 3] << 24
        words.append(f'{(w & 0xffffffff):08x}')
    (d / 'frame_words.hex').write_text('\n'.join(words) + '\n')


def check(d, port_b):
    log = (Path(d) / 'vvp.log').read_text()
    print(log, end='')
    if 'FAIL' in log or 'PASS: S32 top safe/reset/SPI/clock/RX/TX/abort checks' not in log:
        raise SystemExit('top-level simulation did not pass')

    def expected(words, length):
        raw = b''.join(w.to_bytes(4, 'little') for w in words)[:length]
        raw += b'\0' * max(0, 60 - len(raw))
        crc = zlib.crc32(raw) & 0xffffffff
        return raw + crc.to_bytes(4, 'little')

    def sent(name):
        return [bytes.fromhex(line.split()[2]) for line in (Path(d) / name).read_text().splitlines()]

    want = [
        expected([(0x55aa55aa ^ i) & 0xffffffff for i in range(16)], 60),
        expected([(0x11223344 ^ i) & 0xffffffff for i in range(10)], 37),
        expected([(0x13579bdf ^ i) & 0xffffffff for i in range(32)], 128),
        expected([0xdeadbeef], 4),
    ]
    want_b = [expected([(0x0badcafe ^ i) & 0xffffffff for i in range(16)], 60)] if port_b else []
    for name, frames in ('sent.txt', want), ('sent_b.txt', want_b):
        if sent(name) != frames:
            raise SystemExit(f'{name}: got {[f.hex() for f in sent(name)]}, want {[f.hex() for f in frames]}')
    print(f'OK S32 top-level safe state, registers, clocks, RX, TX frames/FCS, SPI aborts, port B {"sends and receives" if port_b else "silent"}')


if __name__ == '__main__':
    what, folder, *port = sys.argv[1:]
    prepare(folder) if what == 'prepare' else check(folder, port == ['1'])
