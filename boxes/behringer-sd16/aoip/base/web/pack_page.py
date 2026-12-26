#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Packs the web page of the SD16 for one firmware: the whole HTTP answer, headers included, with the page compressed.

    pack_page.py [--box <name>] [--also <parts>] <firmware> <header> <beside> [<words beside>]

There is one page, for every firmware that shows it: page.txt next to this file, which names its style and its script. What only one
firmware has is not in them. Where such a part belongs they say {{name}}, and <firmware> is the file of the firmware that is being
built, with its parts: each begins behind a line that is {{name}} and nothing else, what stands before the first one describes the
file. A firmware without a part gets nothing in its place, so no page carries what belongs to another firmware. A part that no
{{name}} asks for is a mistake.

The page is written for the SD16. For another box --box puts its name in the place of that one, and its numbers (BOXES), and --also names a file with more parts, those of the box.

Lines are joined and their indentation goes: the page must not depend on it (no // comments in its script). <!-- --> and /* */
comments are left out. The bytes start in the middle of the first word, as fw/web.h asks. The first words go to the file <beside>,
for the bits beside the program memory (rtl/cpu/prog_rom.v), what is left into the C header. <words beside>: how many there are, if
not PAGE_BESIDE of fw/page_rom.h of the sd16 target.
"""
import argparse
import os
import re
import struct
import sys

sys.dont_write_bytecode = True            # nothing of a build ends up in that folder
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../web'))
from deflate import gzip  # noqa: E402

# The numbers that the script counts its sockets with, as the gateware of the box counts the channels: inputs, analogue outputs, digital ones. The SD8 has the gateware of the SD16. And who made the port.
BOXES = {'SD16': (16, 8, 4, 'SD16 port: Rieger Gerg&#337;'), 'SD8': (16, 8, 4, 'SD8 port: Rieger Gerg&#337;'), 'S32': (32, 16, 0, 'S32 AoIP port contributors')}

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page.txt')
BESIDE = 896                              # PAGE_BESIDE in fw/page_rom.h


def joined(text):
    """`text` as it is sent: without its comments, the indentation and the ends of its lines."""
    text = re.sub(r'<!--.*?-->|/\*.*?\*/', '', text, flags=re.S)
    return ''.join(line.strip() for line in text.splitlines())


def parts(firmware):
    """The parts of the file `firmware`, by name, each as it is sent."""
    found, name = {}, None
    with open(firmware, encoding='utf-8') as f:
        for line in f:
            head = re.fullmatch(r'\{\{(\w+)\}\}\n', line)
            if head:
                name = head[1]
                if name in found:
                    sys.exit('%s: the part %s is there twice' % (firmware, name))
                found[name] = ''
            elif name:
                found[name] += line
    return {name: joined(text) for name, text in found.items()}


def whole(name):
    """The text of the file `name`, with the files that it names as %name%, of the same folder, in their places."""
    with open(name, encoding='utf-8') as f:      # the names of the authors; the page itself is ASCII, pack() sees to it
        return re.sub(r'^%([\w.]+)%\n', lambda m: whole(os.path.join(os.path.dirname(name), m[1])), f.read(), flags=re.M)


def page(firmware, source=PAGE, box='SD16', also=None):
    """The page `source` for the firmware whose parts are in the file `firmware`, as it is sent. `also`: file with the parts of `box`."""
    own = parts(firmware)
    more = parts(also) if also else {}
    if own.keys() & more.keys():
        sys.exit('%s: a part of %s is there too' % (also, firmware))
    own |= more
    placed = set(own)
    inputs, analogue, digital, port = BOXES[box]
    own |= {'inputs': str(inputs), 'last_input': str(inputs - 1), 'digital': str(inputs + analogue), 'last_analogue': str(inputs + analogue - 1),
            'sockets': str(inputs + analogue + digital), 'port': port}
    used = set()

    def part(m):
        used.add(m[1])
        return own.get(m[1], '')
    text = re.sub(r'\{\{(\w+)\}\}', part, joined(whole(source)))
    if placed - used:
        sys.exit('%s: no {{%s}} in the page' % (firmware, '}}, {{'.join(sorted(placed - used))))
    return text.replace('SD16', box)


def pack(text):
    """The HTTP answer for the page `text`."""
    body = gzip(text.encode('ascii'))
    head = ('HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Encoding: gzip\r\n'
            'X-Frame-Options: DENY\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % len(body))
    return head.encode('ascii') + body


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--box', default='SD16')
    a.add_argument('--also')
    for name in ('firmware', 'header', 'beside'):
        a.add_argument(name)
    a.add_argument('words', nargs='?', type=int, default=BESIDE)
    a = a.parse_args()
    beside = 4 * a.words
    answer = pack(page(a.firmware, box=a.box, also=a.also))
    data = bytes(2) + answer
    data += bytes(-len(data) % 4)
    with open(a.beside, 'wb') as f:
        f.write(data[:beside])
    rest = data[beside:] or bytes(4)
    words = ['0x%08x' % w for w in struct.unpack('<%dI' % (len(rest) // 4), rest)]
    with open(a.header, 'w') as f:
        f.write('/* Made from the web page of the SD16 and %s by pack_page.py. Do not edit. */\n#define PAGE_LEN %du\n' % (a.firmware, len(answer)))
        f.write('static const uint32_t page_rest[] = {\n%s };\n' % ',\n'.join(', '.join(words[i:i + 10]) for i in range(0, len(words), 10)))
    print('web page: %d bytes, %d of them beside the program' % (len(answer), min(len(answer), beside - 2)))


if __name__ == '__main__':
    main()
