#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Test of the complete system in simulation: the whole gateware (rtl/top.v) runs the real firmware and talks over RMII
with a simulated controller (sim/tb_top.v); a simulated MCU writes register 0x0E (OUT switch) and the Device DNA is
simulated.

    test_top.py defines <scenario>                      iverilog definitions of the scenario
    test_top.py prepare <folder> <scenario>             writes rx.hex
    test_top.py check <folder> <scenario> <sgtest>      checks tx.txt, jtag.txt, r0f.txt

Scenarios (https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/docs/developer/firmware-architecture.md):
  ionic              OUT switch on 1-8: IONIC 16 identity, all sample rates, gain (relay step and digital trim), 48 V,
                     output levels, address 02:53:3b:<DNA>
  ionic-9-16         the same on 9-16: nothing tells the two apart
  locked             the same in the image built with NO_PREAMPS = 1 (preamps off whatever happens): no trim either
  switch-safe        on 17-24, safe mode, address 02:53:3a:<DNA>, then moved to 9-16 while running: a line on the
                     console, and the preamps never driven whatever the network and the controller send; no trim either
  late-*             the controller reports the position of the switch 6 ms after its first write, a 0 that looks like
                     1-8: the mode is chosen by then. 17-24 must lock the preamps all the same, 1-8 and 9-16 must work
  moved-safe         on 1-8, then moved to 17-24 while running: outputs of the preamps off at once. Moved back: still
                     off, also when the processor has started again. A command given over JTAG before is not applied
                     twice
  bumped             the same move, but shorter than the time that locks for good: off meanwhile, then back as before
  controller-silent  the MCU never writes 0x0E: error once the time is up
  no-dna             Device DNA unreadable: error, nothing ever sent
  phases             the same, then the Ethernet reception with each of its 4 sampling phases: those that fall in the
                     window the PHY promises receive, the others do not; all 4 receive from a PHY that is stable except
                     for 2 ns. Then the registers of the converter link
  hears-nothing      a PHY whose data can only be read with phases 3 and 0, not with the first one: the LED of port A
                     says so, then the firmware goes to phase 3 by itself and the unit answers
  drift              Device DNA unreadable, and an audio PLL that never settles: "normal operation" is reported all the
                     same after the time allowed for it
  config-switch      clock master, two configurations one after the other (github.com/normanalie/OpenStagebox/issues/5):
                     the audio packets of the first one go on without a gap until the switch date returned by
                     activate_config, the first packet of the second one carries exactly that date
  clock-stream       clock master with nothing patched (github.com/normanalie/OpenStagebox/issues/17): LV1 asks for one
                     transmit stream to the server with no channel, the clock stream. It must be accepted and sent as
                     header-only packets from the activation date, without a gap when a patch adds real audio and when
                     the patch is removed
  rates              clock master at 44.1, then 96, then 48 kHz, with 16 inputs sent to the server, 8 outputs received
                     from it and a clock stream to a computer; every sample is followed from the model of the ADC to the
                     packet, and from the packet to the model of the DAC (rates.py). Each time the PLL locks where the
                     hand-over to or from the converters would spoil samples, until the firmware seats the frame
  web                not with NET=0: `config-switch`, with a browser that fetches the web page and changes gain, 48 V
                     and an output meanwhile (web.py)
  aes                as `rates`, at 44.1, 96, 88.2 and 48 kHz, with 12 outputs received as 10 + 2 channels; outputs 9 to
                     12 are followed to the two AES3 pairs (aes_lines.py). In every other scenario with audio, that
                     these give a valid silence
  resume             clock master, 8 outputs received: the stream starts, loses a packet, stops shortly, then for long.
                     The outputs wait until it has settled at its start and after the long stop, not otherwise
                     (resume.py)
  role               as clock master, sending 16 inputs: another master, then the unit again (role.py)
  restart            as clock master, sending audio: the processor alone starts again. No audio packet begins after that, as the
                     48 V goes off at that moment
  web-far            not with NET=0: `ionic`, as slave of a master that puts the start of a configuration hours away:
                     the web page still answers
  setup              not with NET=0: `ionic` on 9-16, with a browser at the fixed address that sets gain and 48 V next to the
                     host and gives the unit another address; the host releases it and claims it again (web.py)
  ports*             port B as the backup of port A: cables pulled and put back (ports.py)

NET=1 in the environment, set by the Makefile, tells that program and gateware have the web page: what the SD16 sends
besides SoundGrid, to find an address, is left out of the comparison. AES_PINS=0 tells that the gateware leaves out the pads of
the digital outputs.

The replies sent on the wire must be those of the same firmware compiled for the host (tests/host/sgtest.c, same
identity, same address), itself compared with the reference by test_sg.py.
The firmware is compiled with shorter delays (choice frozen after 2 stable ms, MCU silent after 6 ms): see the
Makefile.
"""
import os, struct, subprocess, sys, zlib
import aes_lines
import rates
import recorder
import resume
import role
import web

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '..', '..', '..', 'tools', 'diagnostics'))
import ports
import sd16_status
import sd8_read

DNA = 0x0123456789abcde                  # default SIM_DNA of rtl/top.v
C1 = bytes.fromhex('0a0000000001')
M = bytes.fromhex('001cd1aa0001')
SLAVE = bytes.fromhex('001cd1bb0001')
BCAST = b'\xff' * 6
SG = b'\x89\x08'
TAG = b'\x81\x00\xe0\x00'

# Of the box, sim/tb_top.v has the same: how many inputs, the one whose gain is set (from 0), and the two messages for its controller.
INPUTS = int(os.environ.get('INPUTS', 16))
GAIN, MAILBOX = {16: (10, [['01010101'] * 4, ['01010101', '01010101', '01120101', '81010101']]),
                 8: (2, [['01010101'] * 2 + ['00000000'] * 2, ['01120101', '81010101'] + ['00000000'] * 2])}[INPUTS]

SCENARIOS = {
    'ionic': ('-DSEL_POS=0', 'IONIC', 0x3b),
    'locked': ('-DSEL_POS=0 -DNO_PREAMPS=1', 'IONIC', 0x3b),
    'late-safe': ('-DSEL_POS=2 -DPOS_LATE_NS=6000000 -DBOOT_NS=9000000', 'IONIC', 0x3b),
    'late-1-8': ('-DSEL_POS=0 -DPOS_LATE_NS=6000000 -DBOOT_NS=9000000', 'IONIC', 0x3b),
    'late-9-16': ('-DSEL_POS=1 -DPOS_LATE_NS=6000000 -DBOOT_NS=9000000', 'IONIC', 0x3b),
    'moved-safe': ('-DSEL_POS=0 -DSEL_LATE=2 -DSEL_BACK=0', 'IONIC', 0x3b),
    'bumped': ('-DSEL_POS=0 -DSEL_LATE=2 -DSEL_BACK=0 -DLOCKW=18', 'IONIC', 0x3b),
    'switch-safe': ('-DSEL_POS=2 -DSEL_LATE=1', 'IONIC', 0x3a),
    'controller-silent': ('-DSEL_POS=-1 -DBOOT_NS=8000000 -DTAIL_NS=3000000', None, None),
    'no-dna': ('-DSEL_POS=0 -DSIM_DNA_ABSENT=1 -DTAIL_NS=3000000', None, None),
    'phases': ('-DSEL_POS=0 -DSIM_DNA_ABSENT=1 -DTAIL_NS=3000000 -DPHASES', None, None),
    'hears-nothing': ('-DSEL_POS=0 -DPHY_NS=15 -DTAIL_NS=45000000', 'IONIC', 0x3b),
    'drift': ('-DSEL_POS=0 -DSIM_DNA_ABSENT=1 -DTAIL_NS=3000000 -DPLL_OFF=1.01', None, None),
    'config-switch': ('-DSEL_POS=0 -DTAIL_NS=3000000', 'IONIC', 0x3b),
    'clock-stream': ('-DSEL_POS=0 -DTAIL_NS=3000000', 'IONIC', 0x3b),
    'restart': ('-DSEL_POS=0 -DTAIL_NS=3000000', 'IONIC', 0x3b),
    'role': ('-DSEL_POS=0 -DTAIL_NS=3000000', 'IONIC', 0x3b),
    'web': ('-DSEL_POS=0 -DTAIL_NS=3000000', 'IONIC', 0x3b),
    'web-far': ('-DSEL_POS=0', 'IONIC', 0x3b),
    'setup': ('-DSEL_POS=1', 'IONIC', 0x3b),
    'ionic-9-16': ('-DSEL_POS=1', 'IONIC', 0x3b),
    'resume': ('-DSEL_POS=0 -DTAIL_NS=3000000 -DSERVER', 'IONIC', 0x3b),
    'aes': ('-DSEL_POS=0 -DTAIL_NS=3000000 -DSERVER -DSRV0=10 -DSRV1=2', 'IONIC', 0x3b),
    'recorder': ('-DSEL_POS=0 -DTAIL_NS=3000000 -DSERVER', 'IONIC', 0x3b),
    'rates': ('-DSEL_POS=0 -DTAIL_NS=3000000 -DSERVER -DLOCK_CELLS=24\'hff0804', 'IONIC', 0x3b),
}
SCENARIOS.update({sc: (d, 'IONIC', 0x3a if sc == 'ports-safe' else 0x3b) for sc, d in ports.DEFINES.items()})
MODE = {'switch-safe': 3, 'ports-safe': 3}                  # operating mode (sg.h), 2 otherwise
PAUSE = object()                         # in the list of frames: pause (tenths of a ms)
GRID = object()                          # until the sample counter is a multiple of 512 and so many more
SERVER = object()                        # order to the audio server of the bench (resume.py)


def dna_mac(mode_byte):
    c = zlib.crc32(struct.pack('<Q', DNA))
    return bytes([0x02, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


def hdr(sp, dp, op, mc, cookie, minor=1, ctx=3):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0) + struct.pack('<Q', cookie)


def micro(cmd, *d):                      # frame of the IONIC controller: pairs (control, data), sum
    odd = bytes([cmd, *d]).ljust(33, b'\0')
    odd += bytes([sum(odd) & 255])
    return bytes(x for i, o in enumerate(odd) for x in (3 if i == 0 else 2, o))


def output_levels(mac):
    data = micro(3, 1, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1)
    return ('output levels', mac + C1 + SG + hdr(2, 0x66, 0x16, 0x02, 26) + struct.pack('<IHH', 0x45, len(data), 1) + data, True)


def frames(sc, mac=None):
    """(name, frame, reply expected?) for each, and the address of the SD16, `mac` if it is given."""
    _, ident, mb = SCENARIOS[sc]
    mac = mac or dna_mac(mb or 0x3b)
    if sc in ports.DEFINES:
        return ports.frames(sc, PAUSE, switch_frames(mac)[:3], frames('ionic', mac)[0]), mac
    if sc in STREAMING:
        return STREAMING[sc][0](mac), mac

    def req(svc, op, body=b'', dst=mac, cookie=0):
        return dst + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    if sc == 'hears-nothing':                    # the bench waits 6 ms for an answer: 100 ms of deafness take 16 of them
        return [('discovery %d' % i, BCAST + C1 + SG + hdr(10, 10, 0x02, 0x0a, 8, minor=2), i > 17) for i in range(24)], mac

    def tun(prop, sub, data, cookie):
        return req(2, 0x16, struct.pack('<IHH', prop, len(data), sub) + data, cookie=cookie)

    f = [
        ('presence (broadcast)', req(0, 0x06, dst=BCAST, cookie=1), True),
        ('list of services', req(0, 0x02, cookie=2), True),
        ('firmware version', req(4, 0x01, cookie=3), True),
        ('property 0x0a', req(2, 0x16, struct.pack('<IHH', 0x0a, 0, 0), cookie=4), True),
        ('claim', req(0, 0x05, struct.pack('<I', 1), cookie=5), True),
        ('presence after the claim', req(0, 0x06, dst=BCAST, cookie=6), True),
        ('capabilities', req(1, 0x10, cookie=7), True),
        ('discovery ping', BCAST + C1 + SG + hdr(10, 10, 0x02, 0x0a, 8, minor=2), True),
        ('clock state', req(2, 0x12, cookie=9), True),
        ('frame for another device', req(0, 0x02, dst=mac[:5] + bytes([mac[5] ^ 1]), cookie=10), False),
        ('audio (opcode 0)', BCAST + M + SG + hdr(1, 1, 0x00, 0x00, 11) + bytes(200), False),
    ]
    if ident == 'IONIC':
        f += [('gateway version', tun(0x46, 1, b'', 20), True),
              ('board information', tun(0x45, 1, micro(5), 21), True),
              ('gain channel %d' % (GAIN + 1), tun(0x45, 1, micro(7, GAIN, 46), 22), True),         # 43 dB: relays 42.5, trim 0.5
              output_levels(mac),
              ('HMX', tun(0x45, 1, micro(9, 10, 1), 27), True),
              ('impedance', tun(0x45, 1, micro(10, 10, 1), 28), True),
              ('power supply and temperature', tun(0x45, 1, micro(6), 29), True),
              ('status record', sd16_status.request(mac, C1, 30), True),
              ('48 V channel %d' % INPUTS, tun(0x45, 1, micro(8, INPUTS - 1, 1), 23), True)]
    f += [
        ('firmware update (refused)', req(4, 0x02, bytes(16), cookie=24), True),
        ('collision: our address as source', BCAST + mac + SG + hdr(0, 0x64, 0x06, 0x02, 25), False),
        ('clock master announced', req(2, 0x11, struct.pack('<6sBBII', M, 1, 2, 48000, 1), cookie=12), True),
        ('beacon of the master (802.1Q)', BCAST + M + TAG + SG + hdr(9, 9, 0x01, 0x09, 0, minor=4, ctx=0) +
         struct.pack('<12I', 123456, 0, 0, 0, 48000, 0, 0, 0, 0, 1, 0, 1), False),
    ]
    if sc == 'web-far':                  # words 8 and 9 of the beacon: next configuration and its date
        name, beacon, _ = f.pop()
        f.insert(-1, ('set_config', req(1, 0x1e, cfg_body(TA, [(SERV, 0, 1, [0, 1])], []), cookie=31), True))
        f = web.far(mac, f, (name, beacon[:-16] + struct.pack('<4I', TA, 123456 + 0x60000000, 0, 1), False))
    if sc == 'setup':
        f = web.setup(mac, DNA, f, PAUSE)
    if not ident:                        # not on the network: nothing answers, a few frames are enough
        f = f[:4]
    return f, mac


# ---------------------------------------------------------------- scenario config-switch (github.com/normanalie/OpenStagebox/issues/5)
SERV, PC = bytes.fromhex('0a00000a0b0c'), bytes.fromhex('0a00000a0b0d')
TA, TB = 0x11110001, 0x22220002
FPP = 16


def cfg_body(token, txs, rxs, fpp=FPP, tx_flags=0x40, rx_flags=0x20):
    def tx(dst, idx, stream, chans):
        e = dst + struct.pack('<HHHHHHH', idx, stream, 0, fpp, tx_flags, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
        return e + bytes(-len(e) % 4)

    def rx(src, stream, pairs):
        return src + struct.pack('<HHHHH', stream, 0, fpp, rx_flags, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)
    return struct.pack('<II', 1, token) + bytes(32) + struct.pack('<HH', len(txs), len(rxs)) + \
        b''.join(tx(*t) for t in txs) + b''.join(rx(*r) for r in rxs)


# Destination -> (remote stream, channels) for each configuration: same links, new token, other stream numbers and
# other channels, as LV1 does when the network buffer of the server changes.
SWITCH_CFG = {
    TA: {SERV: (1, list(range(16))), PC: (3, [0, 1])},
    TB: {SERV: (4, [0, 1, 2, 3]), PC: (6, [2, 3])},
}


def announce_us(mac):
    return ('announcement: we are the master', mac + C1 + SG + hdr(2, 0x66, 0x11, 0x02, 1) +
            struct.pack('<6sBBII', mac, 1, 2, 48000, 1), True)


def sync_requests(mac):
    return [('synchronisation of a slave %d' % i, mac + SLAVE + TAG + SG + hdr(9, 9, 0x02, 0x09, 0x100 + i, minor=4) +
             struct.pack('<I', 0x1000 + i) + bytes(16), True) for i in range(4)]


def switch_frames(mac):
    def req(svc, op, body, cookie):
        return mac + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    def cfg(token, cookie):
        c = SWITCH_CFG[token]
        txs = [(SERV, 0) + c[SERV], (PC, 1) + c[PC]]
        return req(1, 0x1e, cfg_body(token, [(d, i, st, ch) for d, i, st, ch in txs], [(SERV, 2, [(0xF00, 0), (0xF01, 1)])]), cookie)
    return [
        announce_us(mac),
        ('set_config A', cfg(TA, 2), True),
        ('activate_config A', req(1, 0x1c, struct.pack('<IH', TA, 0), 3), True),
        ('pause', PAUSE, 50),
    ] + sync_requests(mac) + [
        ('pause', PAUSE, 200),
        ('set_config B, A running', cfg(TB, 4), True),
        ('activate_config B', req(1, 0x1c, struct.pack('<IH', TB, 0), 5), True),
        ('pause', PAUSE, 250),
    ]


def check_stamps(sc, frames, stamps, mac):
    """Word 0 of the beacons and t3 of the synchronisation replies: master counter when the frame leaves (written by
    eth_txq at the start of the preamble, taken by the bench at the delimiter, 0.64 us later).
    An audio packet leaves once its last sample is taken, and before the next one of its stream is due. Only the audio of a recorder beside
    the server, which is sent last, may wait for that one too: the transmit buffer keeps it for 96 samples at least."""
    errors, res, late = [], {'beacon': [], 'op 3': []}, []
    for f, mt in zip(frames, stamps):
        if f[6:12] != mac:
            continue
        if f[12:14] == SG and f[20:25] == b'\x01\x00\x01\x00\x00':
            date, fpp = struct.unpack_from('<IH', f, 40)
            late.append((((mt - date) & 0xffffffff) - (fpp - 1), 2 * fpp if f[:6] == recorder.REC and len(f) > 64 else fpp))
        elif f[12:16] == TAG and f[16:18] == SG and f[18 + 10] == 0x01 and f[18 + 6] == 9:
            res['beacon'].append((struct.unpack_from('<I', f, 40)[0], mt))
        elif f[12:14] == SG and f[14 + 10] == 0x03 and f[14 + 6] == 9:
            res['op 3'].append((struct.unpack_from('<I', f, 56)[0], mt))
            if f[14 + 14:14 + 22] != struct.pack('<Q', 0x100 + len(res['op 3']) - 1):
                errors.append('op 3: cookie of the request not sent back')
    for k, v in res.items():
        ok = bool(v) and all((mt - w) & 0xffffffff <= 1 for w, mt in v)
        print('  %-14s %-62s %s' % (sc, 'time stamp at the departure: %s (%d frames)' % (k, len(v)),
                                    'right' if ok else 'WRONG %s' % [('%08x' % w, '%08x' % m) for w, m in v][:4]))
        if not ok:
            errors.append('time stamp at the departure: ' + k)
    ok = bool(late) and all(0 <= x < fpp for x, fpp in late)
    print('  %-14s %-62s %s' % (sc, 'audio packets: on the wire %d to %d samples after the last one' % (min(late, default=(0,))[0], max(late, default=(0,))[0]),
                                'right' if ok else 'WRONG'))
    if not ok:
        errors.append('audio packets leave late')
    return errors


def check_switch(got, mac):
    """Audio packets of each stream around the two switches."""
    errors, acts, audio = [], {}, {}
    for f in got:
        p = f[14:]
        if f[12:14] != SG or len(p) < 30:
            continue
        if f[6:12] == mac and p[10] == 0x1c and p[11] & 0x80:
            acts[struct.unpack_from('<Q', p, 14)[0]] = struct.unpack_from('<I', p, 26)[0]
        elif p[6:8] == b'\x01\x00' and p[8:10] == b'\x01\x00' and p[10] == 0 and len(f) >= 48:
            tok, date = struct.unpack_from('<II', f, 28)[0], struct.unpack_from('<I', f, 40)[0]
            fpp, stream = struct.unpack_from('<HH', f, 44)
            audio.setdefault(f[:6], []).append((tok, date, fpp, stream, (len(f) - 48) // (4 * FPP)))
    if 3 not in acts or 5 not in acts:
        return ['answers to activate_config missing (%s)' % sorted(acts)]
    at = {TA: acts[3], TB: acts[5]}
    print('  switch dates: A %08x, B %08x' % (at[TA], at[TB]))
    for dst, name in ((SERV, 'stream 0 (server)'), (PC, 'stream 1 (PC)')):
        pk = audio.get(dst, [])
        res = []
        a = [x for x in pk if x[0] == TA]
        b = [x for x in pk if x[0] == TB]
        other = [x for x in pk if x[0] not in (TA, TB)]
        res.append(('A: first packet dated at its switch', a and a[0][1] == at[TA], a and '%08x' % a[0][1]))
        res.append(('A: no gap up to the switch to B (set_config B included)',
                    a and all(y[1] - x[1] == FPP for x, y in zip(a, a[1:])) and a[-1][1] == at[TB] - FPP,
                    a and '%d packets, last %08x' % (len(a), a[-1][1])))
        res.append(('B: first packet dated exactly at the switch', b and b[0][1] == at[TB], b and '%08x' % b[0][1]))
        res.append(('B: no packet before its date, no A after it', b and all(x[1] >= at[TB] for x in b)
                    and pk.index(b[0]) == len(a) and not other, ''))
        res.append(('B: packets follow each other, no gap', len(b) >= 20 and all(y[1] - x[1] == FPP for x, y in zip(b, b[1:])),
                    '%d packets' % len(b)))
        st, ch = SWITCH_CFG[TB][dst]
        res.append(('B: header (remote stream, size, channels)', b and all(x[2:] == (FPP, st, len(ch)) for x in b),
                    b and b[0][2:]))
        for n, ok, detail in res:
            print('  %-14s %-62s %s' % (name, n, 'right' if ok else 'WRONG %s' % (detail,)))
            if not ok:
                errors.append('%s: %s' % (name, n))
    return errors


# ---------------------------------------------------------------- scenario clock-stream (github.com/normanalie/OpenStagebox/issues/17)
# What LV1 sends a clock master: with nothing patched, one transmit stream to the server with no channel;
# then a patch (16 inputs to the server, 2 outputs from it); then the patch removed, which brings back the
# first configuration with its token. (token, cookie of set_config, cookie of activate_config, streams)
CLOCK_STEPS = [
    (TA, 2, 3, [(SERV, 0, 1, [])], []),
    (TB, 4, 5, [(SERV, 0, 4, list(range(16)))], [(SERV, 2, [(0xF00, 0), (0xF01, 1)])]),
    (TA, 6, 7, [(SERV, 0, 1, [])], []),
]


def clock_frames(mac):
    def req(svc, op, body, cookie):
        return mac + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    def step(token, c_cfg, c_act, txs, rxs):
        return [('set_config %08x' % token, req(1, 0x1e, cfg_body(token, txs, rxs), c_cfg), True),
                ('activate_config %08x' % token, req(1, 0x1c, struct.pack('<IH', token, 0), c_act), True)]
    # Each pause outlasts the activation lead of the test firmware (at most 1023 samples, 21.3 ms). The slave
    # asks while the clock stream runs; the last pause reaches the second beacon, 100 ms after the first.
    return [announce_us(mac)] + step(*CLOCK_STEPS[0]) + [('pause', PAUSE, 250)] + sync_requests(mac) + \
        step(*CLOCK_STEPS[1]) + [('pause', PAUSE, 250)] + step(*CLOCK_STEPS[2]) + [('pause', PAUSE, 480)]


def check_clock(got, mac):
    """Replies to set_config and activate_config, every packet sent to the server, and the beacons."""
    replies, packets, beacons, res = {}, [], [], []
    for f in got:
        p = f[14:]
        if f[6:12] != mac:
            continue
        if f[12:16] == TAG and f[16:18] == SG and f[18 + 10] == 0x01 and f[18 + 6] == 9:
            beacons.append(struct.unpack_from('<12I', f, 40))
        elif f[12:14] == SG and p[11] & 0x80 and p[10] in (0x1c, 0x1e):
            replies[struct.unpack_from('<Q', p, 14)[0]] = p[22:]
        elif f[:6] == SERV:
            packets.append(f)
    dates = []
    for token, c_cfg, c_act, txs, rxs in CLOCK_STEPS:
        want = struct.pack('<IIIHH', 0, 1, token, len(txs), len(rxs)) + bytes(2 * (len(txs) + len(rxs)))
        r = replies.get(c_cfg, b'')
        res.append(('set_config %08x: every stream accepted (result 0, not 0x27)' % token, r[:len(want)] == want, r[:len(want)].hex()))
        r = replies.get(c_act, b'\xff' * 8)
        res.append(('activate_config %08x: accepted, date returned' % token, r[:4] == bytes(4), r[:8].hex()))
        dates.append(struct.unpack_from('<I', r, 4)[0])
    print('  switch dates: %s' % ', '.join('%08x' % d for d in dates))

    def expected(date):
        """The packet dated `date`: header only for the clock stream, padded with zeros to 60 bytes; else a header and
        room for the samples, which right() looks at."""
        token, _, _, txs, _ = CLOCK_STEPS[sum(date >= d for d in dates) - 1]
        _, _, stream, chans = txs[0]
        return SERV + mac + SG + bytes.fromhex('0105030001100100010000000000') + struct.pack('<I', token) + bytes(8) + \
            struct.pack('<IHH', date, FPP, stream) + bytes(4 * FPP * len(chans) or 12)

    def right(f, want):
        """Same packet, and each channel carries its own input: the models of the ADCs number the samples."""
        if len(want) == 60 or f[:48] != want[:48] or len(f) != len(want):
            return f == want
        v = [round(x * (1 << 23)) & 0xffffff for x in struct.unpack('<%df' % ((len(f) - 48) // 4), f[48:])]
        return all(x == (i // FPP << 20 | (v[0] + i % FPP) & 0xfffff) for i, x in enumerate(v))
    bad = [(i, f) for i, f in enumerate(packets) if not right(f, expected(dates[0] + FPP * i))]
    res.append(('first packet to the server dated at the activation', bool(packets) and struct.unpack_from('<I', packets[0], 40)[0] == dates[0],
                packets and packets[0][28:48].hex()))
    res.append(('one packet every %d samples, never a gap, across both switches' % FPP, bool(packets) and not bad,
                bad and 'packet %d: %s' % (bad[0][0], bad[0][1][:60].hex())))
    last = dates[0] + FPP * (len(packets) - 1)
    res.append(('no channel: 60 bytes, header only, zero padding; 16 channels: 1072 bytes',
                not bad and [len(expected(d)) for d in dates] == [60, 1072, 60] and last >= dates[2] + 20 * FPP,
                'last packet %08x' % last))
    # Beacons: the first one leaves when the role is taken, before any configuration runs.
    def running(st):
        return ([0] + [x[0] for x in CLOCK_STEPS])[sum((st - d) & 0x80000000 == 0 for d in dates)]
    res.append(('beacons: 10 per second, rate, running token', len(beacons) >= 2
                and all(abs(b[0] - a[0] - 4800) <= 96 for a, b in zip(beacons, beacons[1:]))
                and all(b[4] == 48000 and b[7] == running(b[0]) for b in beacons)
                and beacons[0][7] == 0 and beacons[-1][7] == TA and beacons[-1][8:12] == (0, 1, 0, 1),
                [tuple('%x' % w for w in b) for b in beacons]))
    errors = []
    for n, ok, detail in res:
        print('  %-14s %-62s %s' % ('clock-stream', n, 'right' if ok else 'WRONG %s' % (detail,)))
        if not ok:
            errors.append('clock-stream: ' + n)
    return errors


def restart_frames(mac):
    return switch_frames(mac)[:3] + [('pause', PAUSE, 300)] + sync_requests(mac) + [('processor starts again', SERVER, 3), ('pause', PAUSE, 200)]


def check_restart(got, mac):
    return []                            # by the number of the frame: check_silent_restart()


def check_silent_restart(d, got):
    """No audio packet begins after the restart: the 48 V goes off at that moment, and the program cannot mute an input yet."""
    sent, _ = [int(x) for x in open(os.path.join(d, 'restart.txt')).read().split()]
    audio = [i for i, f in enumerate(got) if f[12:14] == SG and f[20:25] == b'\x01\x00\x01\x00\x00']
    before, after = [i for i in audio if i <= sent], [i for i in audio if i > sent]      # `sent`: the one that was leaving
    ok = len(before) > 50 and not after
    print('  %-14s %-62s %s' % ('restart', '%d audio packets before the restart, %d begun after it' % (len(before), len(after)), 'right' if ok else 'WRONG'))
    return [] if ok else ['restart: audio goes on']


# Scenarios where audio streams run: their frames, their checks, configurations started (console).
STREAMING = {'config-switch': (switch_frames, check_switch, 2), 'restart': (restart_frames, check_restart, 1), 'clock-stream': (clock_frames, check_clock, 3),
             'role': (lambda mac: role.frames(mac, hdr, cfg_body, announce_us(mac), SERV, C1, PAUSE, sync_requests(mac)), role.check, 1),
             'web': (lambda mac: web.frames(mac, DNA, switch_frames, PAUSE, GRID), check_switch, 2),
             'rates': (lambda mac: rates.frames(mac, hdr, cfg_body, PAUSE, sync_requests(mac)), rates.check_streams, 3),
             'aes': (lambda mac: rates.frames(mac, hdr, cfg_body, PAUSE, sync_requests(mac), aes_lines.STEPS, aes_lines.RX, settle=100),
                     lambda got, mac: rates.check_streams(got, mac, aes_lines.STEPS, aes_lines.RX), 4),
             'recorder': (lambda mac: rates.frames(mac, hdr, cfg_body, PAUSE, sync_requests(mac), recorder.STEPS, settle=150),
                          lambda got, mac: rates.check_streams(got, mac, recorder.STEPS), 5),
             'resume': (lambda mac: resume.frames(mac, hdr, cfg_body, announce_us(mac), output_levels(mac), sync_requests(mac), PAUSE, SERVER), resume.check, 1)}


def check_mute(d, sc):
    """The last input goes silent when its 48 V is switched, until MUTE_MS of the Makefile after the controller has read the message, and
    comes back; no other input does. With the preamps locked its level does not move at all."""
    *rows, last = open(os.path.join(d, 'mute.txt')).read().split('\n')[:-1]
    rows, low = [[int(x) for x in r.split()] for r in rows], int(last)
    read = [r[0] for r in rows if r[1] < 0]              # messages taken by the controller, the last one with the 48 V
    rows = [r for r in rows if r[1] >= 0]
    if sc != 'web' and (sc in STREAMING or sc == 'hears-nothing' or not SCENARIOS[sc][1]):
        return [('48 V not switched: no input silent', all(r[2] for r in rows) and low == 8192)]
    ch16 = [r for r in rows[16:] if r[1] == INPUTS - 1]          # after the 16 levels of the start
    if sc == 'web':                      # on, and off again before the controller has read anything: the relay never moves
        took = (ch16[1][0] - ch16[0][0]) / 1e6 if len(ch16) == 2 else 0
        return [('48 V of input 16 on and off over the web: silent at once, for %.1f ms, no other input silent' % took,
                 [r[2] for r in ch16] == [0, 8192] and 14 <= took <= 60 and all(r[2] for r in rows if r[1] != INPUTS - 1) and low == 0)]
    if sc == 'setup':                    # on by the host, off by the web before the controller has read it: open again; then on by the web, as in the others
        before, ch16 = ch16[:2], ch16[2:]
        if [r[2] for r in before] != [0, 8192]:
            ch16 = []
    took = (ch16[1][0] - read[-1]) / 1e6 if len(ch16) == 2 and ch16[0][0] < read[-1] - 20e6 else 0
    # 14 ms, give or take one count and one turn of the main loop, which reads the time once, at its start
    locked = sc in ('locked', 'switch-safe', 'late-safe')
    return [('48 V of input %d: silent at once, back at 0 dB %.1f ms after the message is read, no other input silent' % (INPUTS, took),
             [r[2] for r in ch16] == [0, 8192] and 12 <= took <= 16 and all(r[2] for r in rows if r[1] != INPUTS - 1)),
            ('level reached: %d of 8192%s' % (low, ', preamps locked' if locked else ''), low == (8192 if locked else 0) or sc in ('bumped', 'moved-safe'))]


def check_preamps(d, sc):
    """What reached the preamp chain. The controller sent a word with every 48 V bit at start-up and another one
    after each message of its mailbox. Safe mode, error, or mode not known: no latch, outputs never enabled."""
    lines = open(os.path.join(d, 'pre.txt')).read().split('\n')
    slats, enables, soen_n, relays, unsafe = lines[0].split()
    # Digital levels in use, 8192 = 0 dB: the 16 inputs; then of the 12 outputs, 0 as long as no stream has settled
    levels, trims, outs = [int(x) for x in lines[1].split()], [8192] * 16, [8192 if sc in ('rates', 'aes', 'recorder') else 0] * 12
    # So +18 and +24 dBu are only seen here in `resume`; that they are asked for right is a matter of test_tunnel.py.
    works = sc in ('ionic', 'ionic-9-16', 'web-far', 'setup', 'late-1-8', 'late-9-16', 'bumped')
    if sc == 'resume':
        outs = resume.LEVELS
    if works:
        trims[GAIN] = 8677
    res = [('digital level: trims %s, outputs %s' % ('of input %d' % (GAIN + 1) if works else 'at 0 dB', 'as asked for' if any(outs) else 'silent without a stream'), levels == trims + outs),
           ('preamp outputs never on with the switch on 17-24', int(unsafe) <= 1)]
    if sc == 'locked':                       # the word goes through the registers, their outputs stay off
        return res + [('preamps off in this image: chain never latched, outputs never enabled', (slats, enables, soen_n) == ('0', '0', '1'))]
    if sc in ('moved-safe', 'bumped'):       # bit 0 released by the firmware, 1 driven, 2 locked until power-off
        want = {'moved-safe': ['5', '5'], 'bumped': ['1', '3']}[sc]
        pre, again = (lambda x: (x[:2], x[2:]))(open(os.path.join(d, 'relock.txt')).read().split())
        # Before the restart: message waiting, its inputs 1 to 4 (one of them the input with the gain, on an SD8), outputs off, another message waiting. After it: released, cycles
        # with the outputs on; message, inputs 1 to 4; then with its word: released, outputs off, latch pulses, `unsafe`, relays.
        res += [('48 V commands before the restart are forgotten, one that nobody has read too', again[:2] == ['1', '85120101' if GAIN < 4 else '85010101'] and again[3] == '1' and again[6:8] == ['1', '01010101']),
                ('processor started again: released by the firmware', again[4] == again[8] == '1')]
        res.append(('register 0x70 on 17-24, then moved back: %s, %s expected' % (pre, want), pre == want))
    if sc == 'moved-safe':                   # the start-up word had been latched before the switch moved
        return res + [('preamps enabled, then off for good, nothing latched any more', (slats, enables, soen_n) == ('1', '1', '1')),
                      ('processor started again on 1-8: still locked by the gateware', (again[2], again[5]) == ('1', '0') and again[9:12] == ['1', '1', unsafe])]
    if sc == 'bumped':                       # the restart with 48 V on
        res.append(('restart with 48 V on: outputs on before, %s cycles on until the new word, then on with it' % again[5],
                    again[2] == '0' and again[5] == '0' and again[9:] == ['0', str(int(slats) + 2), unsafe, '%036x' % sum(5 << 9 * i for i in range(INPUTS))]))
    if sc in ('switch-safe', 'late-safe', 'controller-silent', 'no-dna', 'phases', 'drift'):
        return res + [('preamps locked: chain never latched, outputs never enabled', (slats, enables, soen_n) == ('0', '0', '1'))]
    boxes = sum(1 for _ in open(os.path.join(d, 'preamp.txt')))
    word = 0
    for _ in range(INPUTS):
        word = word << 9 | (0x180 + boxes - 1 if boxes else 0x101)
    times = '2' if sc in ('bumped', 'restart') else '1'
    return res + [('preamps released: start-up word then %d more latched, outputs enabled %s time(s)' % (boxes, times),
             (int(slats), enables, soen_n, int(relays, 16)) == (1 + boxes, times, '0', word))]


# Cells in which the DAC samples may arrive after a seat (rtl/audio/adda.v). It takes 128, or 128 or 129 at 88.2 and 96 kHz, and the
# sample lies anywhere in that cell; then come one period of 16 MHz, the step of the sample clock, and half a cell of
# resynchronisation: 0.8 + 0.5 cells either way at 48 kHz, 1.5 + 0.5 at 96 kHz.
SEATED = range(126, 131)
SEATED_FAST = range(125, 133)
FAST = {'rates': (1,), 'aes': (1, 2), 'recorder': (1, 2, 3)}        # openings at 88.2 or 96 kHz, in STEPS of rates.py, aes_lines.py and recorder.py


def check_run(d, sc):
    """run.txt: "normal operation", which makes the controller open the outputs, only on a converter frame that sits right. It is seated at
    each start and change of rate, and left alone at a change of the clock role."""
    rows = [l.split() for l in open(os.path.join(d, 'run.txt'))]
    rises = [[int(x) for x in r] for r in rows if r[1] == '1']
    told = 'converter clock does not settle' in open(os.path.join(d, 'console.txt'), encoding='latin-1').read()
    if sc == 'drift':                        # PAUSE_MS + SEAT_MAX_MS of the Makefile
        return [('normal operation after %.1f ms without a still converter frame, %d seats, a line on the console' % (
            rises[0][0] / 1e6 if rises else 0, rises[0][2] if rises else 0), len(rises) == 1 and 16e6 <= rises[0][0] <= 19e6 and rises[0][2] > 2 and told)]
    want = {'rates': 3, 'role': 2}.get(sc)        # the start and each change of rate; a new start of the processor in others
    cells = [SEATED_FAST if i in FAST.get(sc, ()) else SEATED for i in range(len(rises))]
    return [('normal operation: frame seated before, then in cells %s' % ', '.join('%d to %d' % (r[4], r[5]) for r in rises),
             bool(rises) and (want is None or len(rises) == want) and all((r[2] == 0 if sc == 'role' and i else r[2] >= 1) and r[4] in c and r[5] in c for i, (r, c) in enumerate(zip(rises, cells))) and not told)]


def check_phases(d):
    """Sampling phases of the reception: what the bench got from 4 frames with each of them."""
    lines = [l.split() for l in open(os.path.join(d, 'phases.txt'))]
    res = [('phase 1 at power-up, kept when the processor starts again; that of port B set apart', lines[0] == ['1', '2', '3'])]
    for (ideal, phase, inside, good, starts), want in zip(lines[1:9], '32103210'):
        res.append(('phase %s, %s: %s of 4 frames, %s starts' % (phase, 'stable PHY' if ideal == '1' else 'PHY of the data sheet', good, starts),
                    phase == want and (good == '4' and starts == '4') == (inside == '1') and (inside == '1' or good == '0')))
    before, dropped, seated = [int(x) for x in lines[9][:3]]
    return res + [('converter frame at cell %d: request dropped in normal operation (%d), seated when muted (%d)' % (before, dropped, seated),
                   not 120 <= before <= 135 and abs(dropped - before) <= 1 and seated in SEATED),
                  ('misread converter frames in 0.5 ms: %s, with a spare bit at 1 %s; capture instant %s, setting %s' % tuple(lines[9][3:]),
                   lines[9][3] == '0' and 23 <= int(lines[9][4]) <= 25 and lines[9][5:] == ['2', '07'])]


def prepare(d, sc):
    with open(os.path.join(d, 'rx.hex'), 'w') as fh:
        for _, fr, r in frames(sc)[0]:
            if fr is SERVER:
                fh.write('fd ff %02x 00\n' % r)
                continue
            if fr is GRID:
                fh.write('fe ff %02x %02x\n' % (r & 255, r >> 8))
                continue
            if fr is ports.CABLES:
                fh.write('fd ff %02x %02x\n' % (r & 255, r >> 8))
                continue
            if fr is PAUSE:
                fh.write('ff ff %02x %02x\n' % (r & 255, r >> 8))
                continue
            fh.write('%02x %02x ' % (len(fr) & 255, len(fr) >> 8) + ' '.join('%02x' % b for b in fr) + '\n')
        fh.write('00 00\n')


def check(d, sc, bench):
    errors = []
    _, ident, mb = SCENARIOS[sc]
    fl, mac = frames(sc)
    if sc in ports.DEFINES:
        errors = ports.check(d, sc, fl, mac, MODE.get(sc, 2), DNA, bench)
        print('%s : %s' % (sc, 'FAILED' if errors else 'OK'))
        sys.exit(1 if errors else 0)
    if sc == 'setup':
        fl = [x for x in fl if isinstance(x[1], bytes)]      # without the pauses
    got = []
    lines = open(os.path.join(d, 'tx.txt')).read().split()
    stamps = [int(x, 16) for x in open(os.path.join(d, 'txst.txt')).read().split()]
    if sc in STREAMING and lines:        # the audio does not stop: the last frame is cut by the end
        last = bytes.fromhex(lines[-1])
        if len(last) < 8 or zlib.crc32(last[:-4]) != struct.unpack('<I', last[-4:])[0]:
            lines.pop()
    others, other_stamps, last_other = [], [], False       # frames that are not SoundGrid; the last one sent is one of them
    if os.environ.get('NET'):
        both = [(l, s) for l, s in zip(lines, stamps)]
        others = [bytes.fromhex(l)[:-4] for l, _ in both if l[24:26] == '08']
        other_stamps = [s for l, s in both if l[24:26] == '08']
        last_other = bool(lines) and lines[-1][24:26] == '08'
        lines, stamps = [l for l, _ in both if l[24:26] != '08'], [s for l, s in both if l[24:26] != '08']
    if sc in STREAMING:
        errors += check_stamps(sc, [bytes.fromhex(l) for l in lines], stamps, mac)
    for line in lines:
        fr = bytes.fromhex(line)
        if zlib.crc32(fr[:-4]) != struct.unpack('<I', fr[-4:])[0]:
            errors.append('wrong check sequence of a frame sent: ' + line[:60])
        got.append(fr[:-4])

    if sc in STREAMING:
        errors += STREAMING[sc][1](got, mac)
        if sc == 'rates':
            errors += rates.check_converters(d, got)
        if sc == 'resume':
            errors += resume.check_outputs(d)
        if sc == 'restart':
            errors += check_silent_restart(d, [bytes.fromhex(l)[:-4] for l in open(os.path.join(d, 'tx.txt')).read().split()])
        if os.environ.get('AES_PINS') != '0':
            errors += aes_lines.check(d, sc == 'aes', recorder.STEPS if sc == 'recorder' else rates.STEPS)
        if sc == 'web':
            date, told = next((struct.unpack_from('<I', f, 40)[0], t) for f, t in zip(got, stamps)
                              if f[24:26] == b'\x1c\x82' and f[28:36] == struct.pack('<Q', 5))
            errors += web.check(d, mac, DNA, others, other_stamps, date, date - told & 0xffffffff)
    elif ident:
        # What the firmware compiled for the host answers to the same frames
        cmds = ['H 0 0 ' + fr.hex() for _, fr, _ in fl] + ['T 5 1']
        out = subprocess.run([bench, ident, mac.hex()], input='\n'.join(cmds) + '\n', capture_output=True, text=True,
                             check=True, env={**os.environ, 'SGTEST_DNA': '%x' % DNA, 'SGTEST_MODE': str(MODE.get(sc, 2))}).stdout
        expect = [bytes.fromhex(l[2:]) for l in out.splitlines() if l.startswith('F ')]
        if sc == 'hears-nothing':
            print('  discovery answered %d times of %d' % (len(got), len(fl)))
            if not 6 <= len(got) < len(fl) or any(g != expect[0] + bytes(60 - len(expect[0])) for g in got):
                errors.append('no answer, or not the right one: %s' % [g.hex() for g in got[:2]])
            expect = got = []
        if sc == 'web-far':
            errors += web.check_far(others)
        if sc == 'setup':
            errors += web.check_setup(others)
        errors += web.check_address(sc, others) if os.environ.get('NET') else []
        if len(got) < len(expect):
            errors.append('%d frames sent, %d expected' % (len(got), len(expect)))
        names = [n for n, _, r in fl if r] + ['synchronisation exchange (802.1Q)']
        status = names.index('clock state') if sc != 'hears-nothing' else None
        for i, (e, g) in enumerate(zip(expect, got)):
            e = e + bytes(max(0, 60 - len(e)))
            if i == status:                  # sample counter: depends on the instant
                e = e[:72] + g[72:76] + e[76:]
            if i == len(expect) - 1:         # t1 of the exchange: our counter
                e = e[:40] + g[40:44] + e[44:]
            if names[i] == 'status record':  # the words of the platform: looked at below
                record = sd16_status.records(g)
                e = e[:76] + g[76:]
            ok = e == g
            print('  %-40s %s' % (names[i], 'same' if ok else 'DIFFERENT'))
            if not ok:
                errors.append('%s:\n    expected %s\n    got      %s' % (names[i], e.hex(), g.hex()))
        for g in got[len(expect):]:          # next exchanges, 100 ms later
            if not (g[:6] == M and g[12:16] == TAG and g[18 + 10] == 0x02):
                errors.append('unexpected frame: ' + g.hex())
    else:
        print('  no frame sent: %s' % ('right' if not got else 'WRONG (%d)' % len(got)))
        if got:
            errors.append('%d frames sent while not on the network' % len(got))

    s = sd8_read.parse(sd8_read.from_bits(os.path.join(d, 'jtag.txt')))
    r0f = int(open(os.path.join(d, 'r0f.txt')).read(), 16)
    if s is None:
        errors.append('wrong JTAG signature')
    else:
        con = open(os.path.join(d, 'console.txt'), encoding='latin-1').read()
        tail = con[:s['con_count']][-256:]
        macs = ':'.join('%02x' % b for b in mac)
        mode = s['dbg'][1] >> 14 & 7
        common = [('processor', s['resetn'] == 1 and s['trap'] == 0),
                  ('links', s['link'] == (1, 1)),
                  # measurement gate of 10 ms in the bench: 480 edges for 48 kHz
                  ('word clock and PLL (local clock, also in error)', s['clkctl'] == 1 and s['trim'] == 0 and (479 <= s['pll_hz'] <= 481 or sc == 'drift')),
                  # A line may be written while the chain is read, in the place of the oldest characters, and the count is from before it
                  ('console: last 256 characters read back', len(tail) == len(s['console']) > 0 and
                   all(c == t or con[s['con_count'] + i:][:1] == c for i, (c, t) in enumerate(zip(s['console'], tail)))),
                  ('no damaged frame received', s['rx_bad'] == 0),
                  ('state of the firmware', s['dbg'][0] >> 16 == 0x5347)]
        if sc in STREAMING:
            want = [('console: switches', con.count(' running') >= STREAMING[sc][2])]
        elif sc == 'hears-nothing':
            said = [con.rfind(x) for x in ('LED A: hears nothing', 'nothing received: sampling phase 3', 'LED A: out of the network')]
            want = [('LED of port A: hears nothing, then phase 3, then out of the network', -1 not in said and said == sorted(said)),
                    ('phase read back: %d' % (s['dbg'][1] >> 5 & 3), s['dbg'][1] >> 5 & 3 == 3 and con.count('sampling phase') == 1)]
        elif ident:
            accepted = sum(1 for n, fr, _ in fl if fr[:6] in (mac, BCAST) and 'audio' not in n)
            want = [('console: mode, identity, address', 'sd%d-soundgrid V2' % INPUTS in con and 'mode: %s' % ident in con
                     and ('identity %s' % ident) in con and 'address ' + macs in con),
                    ('console: host, master', 'claimed by 0a:00:00:00:00:01' in con and 'slave of 00:1c:d1:aa:00:01' in con),
                    ('console: collision reported', 'COLLISION' in con),
                    ('console: update refused', 'update refused (op 02)' in con),
                    ('address (MAC register)', s['mac'] == macs),
                    ('mode read back over JTAG', mode == {'switch-safe': 5}.get(sc, 4)),
                    ('frames received', s['rx_good'] == accepted and s['rx_bad'] == 0 and s['rx_lost'] == 0),
                    # with NET=1 the last one may leave while the JTAG chain is read
                    ('frames sent', s['tx_sent'] == len(got) + len(others) - (last_other and s['tx_sent'] < len(got) + len(others))),
                    ('claimed, slave synchronising', s['dbg'][1] >> 4 & 1 == 1 and s['dbg'][1] >> 8 & 3 == 2),
                    # LEDs: A connected in error (collision) = green at this instant; B has a link but nothing is
                    # received there = out of the network, red flash (t < 250 ms; `setup` takes longer)
                    ('LED (register 0x0F as the MCU reads it)', r0f & 0x7ffffff0 == 0 and (r0f & 0xf == 0b0010 or sc == 'setup') and 'LED A: connected, in error' in con)]
            if ident == 'IONIC':
                r = record[0] if record else dict.fromkeys(sd16_status.FIELDS, 0)
                print('    ' + sd16_status.show(r).replace('\n', '\n    '))
                # released and driven; locked by the switch meanwhile; in the others not released, or never driven
                pre = {'ionic': 3, 'ionic-9-16': 3, 'web-far': 3, 'setup': 3, 'late-1-8': 3, 'late-9-16': 3, 'bumped': 3, 'moved-safe': 5, 'late-safe': 5, 'locked': 1}.get(sc, 0)
                # While the PLL starts, the ADCs run at a wrong speed: a few frames misread, depending on the instant. None from
                # "normal operation" on.
                early, late = [int(x) for x in open(os.path.join(d, 'adclink.txt')).read().split()]
                want.append(('converter frames misread: %d while the PLL started, %d after' % (early, late - early), 0 <= early <= 4 and late == early))
                want.append(('status record: state, clocks, receive phase, converters, preamps',
                             (r['state'] & 0x1ffff) == (0x33 | mode << 14) and 479 <= r['pll'] & 0x3ffff <= 481 and r['ethernet'] & 0xffff > 10
                             and r['rx_check'] & 0xffff >= r['ethernet'] & 0xffff and r['rx_check'] >> 24 >= r['ethernet'] & 0xff and r['rx_phase'] == 1
                             and r['converter_frames'] & 0xffff > 100 and r['converter_cells'] >> 16 == 1 and r['adc_link'] == early
                             and r['preamps'] == pre and r['digital_outputs'] & 1 == (os.environ.get('AES_PINS') != '0') and r['audio_errors'] == r['audio_gaps'] == 0 and 5 <= r['ms'] < (400 if sc == 'setup' else 40)))
                want.append(('mailbox: gain of channel %d and 48 V of channel %d sent to the controller' % (GAIN + 1, INPUTS), [l.split() for l in open(os.path.join(d, 'preamp.txt'))]
                             == MAILBOX))
            if sc == 'switch-safe':
                want.append(('OUT switch moved after the start: a line and nothing else', 'OUT switch moved (position 1)' in con
                             and con.count('mode: ') == 1))
        else:
            msg = {'controller-silent': "the MCU did not write 0x0E",
                   'no-dna': 'Device DNA unreadable', 'drift': 'Device DNA unreadable', 'phases': 'Device DNA unreadable'}[sc]
            want = [('console: ' + msg, msg in con and 'identity' not in con),
                    ('address never written', s['mac'] == '00:00:00:00:00:00'),
                    ('mode read back over JTAG', mode == {'controller-silent': 2}.get(sc, 3)),
                    # red burst (t < 250 ms) on both ports, both with a link: 01 and 01
                    ('LED: error bursts', r0f & 0x7ffffff0 == 0 and r0f & 0xf == 0b0011 and 'LED A: error' in con
                     and 'LED B: error' in con),
                    ('nothing handled, nothing sent', s['dbg'][2] == 0 and s['tx_sent'] == 0)]
        if sc == 'phases':
            want += check_phases(d)
        for name, ok in common + want + check_preamps(d, sc) + check_mute(d, sc) + check_run(d, sc):
            print('  JTAG, %-50s %s' % (name, 'right' if ok else 'WRONG'))
            if not ok:
                errors.append('JTAG: ' + name)
        if errors:
            sd8_read.show(s)
    for e in errors:
        print('ERROR: ' + e)
    print('%s : %s' % (sc, 'OK' if not errors else 'FAILED'))
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    if sys.argv[1] == 'defines':
        print(SCENARIOS[sys.argv[2]][0])
    elif sys.argv[1] == 'prepare':
        prepare(sys.argv[2], sys.argv[3])
    else:
        check(sys.argv[2], sys.argv[3], sys.argv[4])
