#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Status record of an SD16 with the SoundGrid firmware: asks for it over Ethernet, or only builds the request and decodes
the reply. Reading it clears no counter (docs/protocols/soundgrid/ionic-16.md).

Usage:
  sudo sd16_status.py read <interface> <address of the SD16> <our address>
                                                               ask the unit, print the record; macOS and Linux
  sd16_status.py request <address of the SD16> <our address>   the Ethernet frame to send, in hexadecimal
  sd16_status.py decode <reply in hexadecimal>                 a whole frame, or any part with the record in it
  sd16_status.py decode <capture file>                         every record in it, pcap or pcapng

Only `read` sends: one frame to that unit, at most three times. "Our address" is that of the interface (ifconfig, ip link).
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import raw_ethernet  # noqa: E402

PROPERTY = 0x53443136                    # "SD16"
VERSION = 1
# The words in their order, the last one from the first image with digital outputs on; same list as fw/sg_status.c, fw/sg_status.h and the protocol page.
FIELDS = ['version', 'words', 'rate', 'token', 'running', 'unknown_requests', 'refused_updates', 'state', 'pll', 'ethernet', 'rx_check',
          'rx_phase', 'converter_frames', 'converter_cells', 'adc_link', 'preamps', 'audio_packets', 'audio_errors', 'audio_gaps', 'ms',
          'digital_outputs']
MODES = {0: 'waiting', 1: 'up to 48 kHz (earlier images)', 2: 'error: controller silent', 3: 'error: no Device DNA', 4: 'normal', 5: 'safe'}
CLOCK = {0: 'no master', 1: 'locked', 2: 'synchronising'}


def request(unit, us, cookie=1):
    """The frame that asks for the record: a read of the property, without data."""
    return unit + us + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, 2, 0x66, 0x16, 2, 0, cookie) + struct.pack('<IHH', PROPERTY, 0, 0)


def records(data):
    """Every record in `data`, as dictionaries. Found by the head of the reply: status 0, property, length; so any capture
    format will do."""
    out, at = [], 0
    while (at := data.find(struct.pack('<II', 0, PROPERTY), at)) >= 0:
        size = struct.unpack_from('<H', data, at + 8)[0] if at + 12 <= len(data) else 0
        body = data[at + 12:at + 12 + size]
        at += 8
        if size >= 8 and len(body) == size and struct.unpack_from('<I', body, 4)[0] * 4 == size:
            out.append(dict(zip(FIELDS, struct.unpack('<%dI' % (size // 4), body))))
    return out


def ask(link, unit, us, tries=3, wait=1.0):
    """The record of `unit`, asked for over `link` (raw_ethernet.Link). None if it does not answer, {} if it answers
    without a record, as an image older than the record does."""
    plain = None
    for _ in range(tries):
        link.send(request(unit, us))
        for f in link.receive(wait):
            if f[:12] == us + unit and (found := records(f)):
                return found[0]
            if f[:12] == us + unit and f[24:26] == b'\x16\x82' and f[40:44] == struct.pack('<I', PROPERTY):
                plain = {}
        if plain is not None:
            break
    return plain


def address(text):
    """A 6-byte Ethernet address of one device, from its usual text."""
    try:
        a = bytes.fromhex(text.replace(':', '').replace('-', ''))
    except ValueError:
        a = b''
    if len(a) != 6 or a[0] & 1:
        sys.exit('%s: not the address of a device' % text)
    return a


def show(r):
    """The record as text."""
    if r['version'] != VERSION or len(r) < len(FIELDS) - 1:          # an image without digital outputs has one word less
        return 'record of version %d, %d words: this tool knows version %d' % (r['version'], r['words'], VERSION)
    s, cells, pre = r['state'], r['converter_cells'], r['preamps']
    return '\n'.join([
        'mode %s; up %.1f s' % (MODES.get(s >> 14 & 7, '?'), r['ms'] / 1000),
        'links: A %s, B %s, port %s in use; %s' % ('yes' if s & 1 else 'no', 'yes' if s & 2 else 'no', 'B' if s & 4 else 'A', 'in use by a host' if s >> 4 & 1 else 'free'),
        'clock: %s%s, %d Hz; PLL %d Hz, edge difference %d, measurement %d' % (
            CLOCK.get(s >> 8 & 3, '?'), ', MASTER' if s >> 12 & 1 else '', r['rate'], r['pll'] & 0x3ffff, r['pll'] >> 18 & 255, r['pll'] >> 26),
        'configuration %08x, running %08x%s' % (r['token'], r['running'], '' if s >> 13 & 1 or not r['token'] else ' (not the last one yet)'),
        'Ethernet: %d control frames, %d lost; right check sequence %d, wrong %d, starts %d (they wrap at 65536, 256, 256)' % (
            r['ethernet'] & 0xffff, r['ethernet'] >> 16, r['rx_check'] & 0xffff, r['rx_check'] >> 16 & 255, r['rx_check'] >> 24),
        'receive phase %d, changed %d times' % (r['rx_phase'] & 255, r['rx_phase'] >> 8),
        'converters: %d frames, DAC samples in cell %d, %d to %d since the outputs opened, frame seated %d times' % (
            r['converter_frames'] & 0xffff, r['converter_frames'] >> 16 & 255, cells & 255, cells >> 8 & 255, cells >> 16),
        'ADC link: %d misread frames, capture offset %d' % (r['adc_link'] & 0xffff, r['adc_link'] >> 16 & 3),
        'digital outputs 9 to 12: %s' % ('none in this image' if 'digital_outputs' not in r else
                                         'on their pads' if r['digital_outputs'] & 1 else 'left off their pads (AES_PINS=0)'),
        'preamps: %s, %s%s' % ('released' if pre & 1 else 'not released', 'driven' if pre & 2 else 'off', ', LOCKED UNTIL POWER-OFF' if pre & 4 else ''),
        'audio: %d packets received, %d sent, %d damaged, %d gaps' % (r['audio_packets'] >> 16, r['audio_packets'] & 0xffff, r['audio_errors'], r['audio_gaps']),
        'requests: %d unknown, %d updates refused' % (r['unknown_requests'], r['refused_updates'])])


def main():
    if len(sys.argv) == 4 and sys.argv[1] == 'request':
        print(request(*map(address, sys.argv[2:])).hex())
    elif len(sys.argv) == 5 and sys.argv[1] == 'read':
        unit, us = map(address, sys.argv[3:])
        try:
            link = raw_ethernet.Link(sys.argv[2])
            try:
                r = ask(link, unit, us)
            finally:
                link.close()
        except OSError as e:
            sys.exit('%s: %s (administrator rights are needed)' % (sys.argv[2], e))
        print(show(r) if r else 'the unit answers, its image has no status record' if r is not None else 'no answer: check the interface, both addresses and the LEDs of the ports')
        sys.exit(0 if r else 1)
    elif len(sys.argv) == 3 and sys.argv[1] == 'decode':
        if os.path.exists(sys.argv[2]):
            with open(sys.argv[2], 'rb') as fh:
                data = fh.read()
        else:
            data = bytes.fromhex(sys.argv[2])
        found = records(data)
        print('\n\n'.join(show(r) for r in found) or 'no status record')
        sys.exit(0 if found else 1)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
