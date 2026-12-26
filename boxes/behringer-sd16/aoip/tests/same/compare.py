#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Two programs of the unit side by side: every register written, every frame sent and every answer must be the same byte for byte.

usage: compare.py <library made of unit.c> <folder of the old build> <folder of the new build> [scene ...] [--seeds N] [--unseen] [--page] [--delays]

For changes that are to change nothing, as those that only make the program smaller. Both run in unit.c, turn by turn, and get the same frames
and the same readings of the hardware from the scenes (scenes.py). The web page may be packed in another way: that is fetched from each alone, and
what a browser unpacks is compared. The longest turn of each is said too, in cycles of the processor.
--unseen lists the code of the new program that no scene has run.
--page: the page and its answers may have more in them than before. Each program then plays the scene alone, with a browser that gets what this one says; every register and every
other frame must be the same in the same order, and what the old one answered must be in the new answer.
--delays: the new program asks for the delays of the receive flows (AUD_LOOK_DELAY), an old one before 0.3.1 does not. These writes are left out. Every flow then says that nothing has
come, so the heartbeats must be the same too."""
import ctypes
import re
import struct
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from box import BOX  # noqa: E402
import scenes  # noqa: E402

library = None
left_out = 0                                                 # bits of AUD_LOOK whose writes are not compared


class Program:
    """One program in its unit."""

    def __init__(self, folder, junk):
        rom, page = (Path(folder) / 'fw.bin').read_bytes(), (Path(folder) / 'web_page.bin').read_bytes()
        self.library = library if BOX != 's32' else a_copy()
        self.folder, self.unit, self.longest, self.all = folder, self.library.unit_new(rom, len(rom), page, len(page), junk), 0, 0

    def turn(self, is_out):
        n = self.library.unit_turn(self.unit, 3_000_000, is_out)
        fault = self.library.unit_fault(self.unit)
        assert not fault, '%s: %s' % (self.folder, fault.decode())
        cycles = self.last = self.library.unit_cycles(self.unit)
        self.longest, self.all = max(self.longest, cycles), self.all + cycles
        return ctypes.string_at(self.library.unit_notes(self.unit), n)


def notes(raw):
    """[(address, value, frame or None)] of what a turn has written."""
    found, at = [], 0
    while at < len(raw):
        address, value = struct.unpack_from('<II', raw, at)
        at += 8
        frame = None
        if address == 0x18:
            frame, at = raw[at:at + (value & 0xffff)], at + (value & 0xffff)
        found.append((address, value, frame))
    return found


def compared(raw):
    return [n for n in notes(raw) if not (n[0] == scenes.AUD + 4 * 5 and n[1] & left_out)]


def is_web(frame):
    return frame is not None and frame[12:14] == b'\x08\0' and frame[23] == 6


def within(old, new):
    """Everything of the old answer is in the new one, with the same value."""
    if isinstance(old, dict):
        return all(k in new and within(v, new[k]) for k, v in old.items())
    if isinstance(old, tuple):
        return all(within(x, y) for x, y in zip(old, new))
    return old == new


class Units:
    """The programs as one unit for the scenes: `old` alone answers, `new` must do the same."""

    def __init__(self, *folders):
        self.programs = [Program(f, 0xa5 + 0x11 * i) for i, f in enumerate(folders)]
        self.ms, self.turns, self.written = 0, 0, {}
        self.log = None                                      # all that was written, for whoever compares later

    def set(self, register, value):
        for p in self.programs:
            p.library.unit_set(p.unit, register, value & 0xffffffff)

    def frame(self, data, ts=0, cycles=0, port=0):
        """A frame into the receive queue of a port. False: no room."""
        return all([p.library.unit_frame(p.unit, port, data, len(data), ts, cycles) for p in self.programs])

    def turn(self, is_out=True):
        """One turn of the main loop. Returns the frames sent, one at most."""
        did = [p.turn(is_out) for p in self.programs]
        self.turns += 1
        for other in did[1:]:
            if other != did[0] and compared(other) != compared(did[0]):
                a, b = compared(did[0]), compared(other)
                k = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                show = lambda n: '%#x = %#x%s' % (n[0], n[1], '\n    ' + n[2].hex() if n[2] else '') if n else 'nothing'
                sys.exit('turn %d, %d ms: the programs differ\n  old: %s\n  new: %s' % (self.turns, self.ms, show(a[k] if k < len(a) else None), show(b[k] if k < len(b) else None)))
        self.wrote = sent = notes(did[0])                    # of this turn: (address, value, frame or None)
        if self.log is not None and sent:
            self.log.extend((self.ms, n) for n in sent if not is_web(n[2]))
        self.written.update((a, v) for a, v, _ in sent)
        return [f for _, _, f in sent if f is not None]


def unseen(folder, seen):
    """Code that no scene has run, by the lines of the source it comes from."""
    elf, cross = str(Path(folder) / 'fw.elf'), 'riscv64-elf-'
    end = int(re.search(r'^(\w+) \w _code_end$', subprocess.run([cross + 'nm', elf], capture_output=True, text=True).stdout, re.M)[1], 16)
    text = subprocess.run([cross + 'objdump', '-dl', '--stop-address=%#x' % end, elf], capture_output=True, text=True).stdout
    line, lines, codes, missed = '', {}, 0, 0
    for t in text.splitlines():
        if re.match(r'\S+:\d+', t):
            line = '/'.join(t.split(' ')[0].split('/')[-1:])
        elif m := re.match(r'\s*([0-9a-f]+):\t', t):
            codes += 1
            if not seen[int(m[1], 16) // 2]:
                missed += 1
                lines[line] = lines.get(line, 0) + 1
    print('%d of %d codes were never run:' % (missed, codes))
    for where, n in sorted(lines.items(), key=lambda x: (x[0].split(':')[0], int(x[0].split(':')[1]) if ':' in x[0] else 0)):
        print('  %-28s %d' % (where, n))


def a_copy():
    """The library once more: the program of the S32 is compiled into it and has one set of variables (boxes/behringer-s32/s32flex-plus/aoip/fw/tests/unit.c)."""
    with tempfile.NamedTemporaryFile(suffix='.lib') as f:
        shutil.copy(library.path, f.name)
        return opened(f.name)


def load(path):
    """The library made of unit.c."""
    global library
    library = opened(str(Path(path).resolve()))


def opened(path):
    library = ctypes.CDLL(path)
    library.path = path
    for name, result, takes in (('unit_new', ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_uint, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]),
                                ('unit_free', None, [ctypes.c_void_p]),
                                ('unit_set', None, [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint32]),
                                ('unit_frame', ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint32, ctypes.c_uint32]),
                                ('unit_turn', ctypes.c_uint, [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]),
                                ('unit_notes', ctypes.c_void_p, [ctypes.c_void_p]), ('unit_seen', ctypes.c_void_p, [ctypes.c_void_p]),
                                ('unit_fault', ctypes.c_char_p, [ctypes.c_void_p]), ('unit_cycles', ctypes.c_uint64, [ctypes.c_void_p]),
                                ('unit_deepest', ctypes.c_uint32, [ctypes.c_void_p])):
        getattr(library, name).restype, getattr(library, name).argtypes = result, takes
    return library


def main():
    args, options = [a for a in sys.argv[1:] if not a.startswith('--')], sys.argv[1:]
    seeds = int(options[options.index('--seeds') + 1]) if '--seeds' in options else 3
    if '--seeds' in options:
        args.remove(str(seeds))
    global left_out
    left_out = 16 if '--delays' in options else 0
    load(args[0])
    old, new, wanted = args[1], args[2], args[3:]
    alone = [Units(f) for f in (old, new)]
    pages = [scenes.page(u) for u in alone]
    apart = '--page' in options
    assert apart or pages[0] == pages[1], 'the web page is another one'
    print('page: %d and %d bytes' % (len(pages[0]), len(pages[1])), flush=True)
    seen = ctypes.string_at(library.unit_seen(alone[1].programs[0].unit), 0x9800 // 2)
    for name, scene in scenes.SCENES.items():
        if wanted and name not in wanted:
            continue
        for seed in range(seeds if name in scenes.RANDOM else 1):
            if apart:
                one, two = Units(old), Units(new)
                one.log, two.log, one.answers, two.answers = [], [], [], []
                scene(one, seed), scene(two, seed)
                for u in (one, two):
                    u.log = [n for n in u.log if n[1][0] not in scenes.MAY_DIFFER.get(name, ())]
                k = next((k for k, (x, y) in enumerate(zip(one.log, two.log)) if x != y), None)
                if k is not None or len(one.log) != len(two.log):
                    k = min(len(one.log), len(two.log)) if k is None else k
                    show = lambda n: '%d ms: %#x = %#x %s' % (n[0], n[1][0], n[1][1], n[1][2].hex() if n[1][2] else '')
                    sys.exit('%s %d: the programs differ\n  old: %s\n  new: %s' % (name, seed, *(show(u.log[k]) if k < len(u.log) else 'nothing more' for u in (one, two))))
                assert len(one.answers) == len(two.answers) and all(within(x, y) for x, y in zip(one.answers, two.answers)), 'an answer of the page has lost something'
                print('  %d writes and frames, %d answers of the page' % (len(one.log), len(one.answers)))
                units, a, b = one, one.programs[0], two.programs[0]
            else:
                units = Units(old, new)
                scene(units, seed)
                a, b = units.programs
            ran = ctypes.string_at(library.unit_seen(b.unit), len(seen))
            seen = bytearray(x | y for x, y in zip(seen, ran))
            print('%s %d: %d turns the same; longest %d and %d us, all %.1f %%, stack %d and %d' % (
                name, seed, units.turns, a.longest // 16, b.longest // 16, 100 * b.all / a.all, library.unit_deepest(a.unit), library.unit_deepest(b.unit)), flush=True)
            for p in (a, b):
                library.unit_free(p.unit)
    if '--unseen' in options:
        unseen(new, seen)
    print('OK the two programs do the same')


if __name__ == '__main__':
    main()
