#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""One web page for both firmwares of the SD16 (base/web): a line changed in the common source is changed in the packed page of
each, and what one firmware alone shows is not in the page of the other. usage: test_page.py <common web folder> <parts of the
SoundGrid firmware> <parts of this firmware> <parts of the SD8>"""
import gzip
import re
import shutil
import sys
import tempfile
from pathlib import Path

COMMON, FIRMWARES, SD8 = Path(sys.argv[1]), sys.argv[2:4], sys.argv[4]
sys.dont_write_bytecode = True
sys.path.insert(0, str(COMMON))
import pack_page  # noqa: E402

# A line of each common file, and what it becomes.
CHANGES = (('page.txt', '<button id=f>Identify</button>', '<button id=f>Find the box</button>'),
           ('style.txt', 'h1{padding:0 8px;', 'h1{padding:0 9px;'),
           ('script.txt', "S.identify&&'Port LEDs blink'", "S.identify&&'The LEDs of the ports blink'"))


def pages(folder):
    """The page of each firmware as a browser gets it, out of its packed answer."""
    return [gzip.decompress(pack_page.pack(pack_page.page(f, str(folder / 'page.txt'))).partition(b'\r\n\r\n')[2]).decode() for f in FIRMWARES]


def test_changed_once_changed_in_both():
    before = pages(COMMON)
    with tempfile.TemporaryDirectory() as d:
        for name in ('page.txt', 'style.txt', 'script.txt'):
            shutil.copy(COMMON / name, d)
        for name, old, new in CHANGES:
            text = (Path(d) / name).read_text()
            assert text.count(old) == 1, (name, old)
            (Path(d) / name).write_text(text.replace(old, new))
        after = pages(Path(d))
    for was, now in zip(before, after):
        for name, old, new in CHANGES:
            assert was.count(old) == 1 and new not in was and now.count(new) == 1 and old not in now, (name, old)
        assert len(now) - len(was) == sum(len(new) - len(old) for _, old, new in CHANGES), 'nothing else moved'


def test_own_parts_only():
    soundgrid, ours = pages(COMMON)
    for text in ('LV1', 'Events', 'S.silence', 'Outputs 9-12'):
        assert text in soundgrid and text not in ours, text
    for text in ('Sent to', 'S.label', 'm.from', "'Leader'", '#e td+td'):
        assert text in ours and text not in soundgrid, text
    for text in ('n<28;', 'S.aes', 'AES 9-12', '.a i{'):     # 28 sockets, the digital outputs among them
        assert text in ours and text in soundgrid, text
    # Most of each page is the common one: its markup, its style, the meters, gain and 48 V, the requests.
    same = len(re.sub(r'\{\{\w+\}\}', '', pack_page.joined(pack_page.whole(str(COMMON / 'page.txt')))))
    # 0.9 until our page had a second network to show, which the other firmware has not.
    assert same > 0.86 * len(ours) and same > 0.85 * len(soundgrid), (same, len(ours), len(soundgrid))


def test_sd8():
    """The page of the SD8 is that of the SD16 but for its name and its two parts, which the SD16 does not carry."""
    ours, theirs = pages(COMMON)[1], pack_page.page(FIRMWARES[1], str(COMMON / 'page.txt'), 'SD8', SD8)
    own = pack_page.parts(SD8)
    assert list(own) == ['levels', 'channels'] and 'SD16' not in theirs and 'SD8' not in ours
    for part in own.values():
        assert theirs.count(part) == 1 and part not in ours, part
        theirs = theirs.replace(part, '')
    assert theirs == ours.replace('SD16', 'SD8')
    try:
        pack_page.page(FIRMWARES[1], str(COMMON / 'page.txt'), 'SD8', FIRMWARES[1])
    except SystemExit as e:
        assert 'is there too' in str(e)
    else:
        raise AssertionError('a part of the box may take the place of one of the firmware')


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-48s OK' % name)
print('page: one source for both firmwares')
