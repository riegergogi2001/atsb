#!/usr/bin/env python3
"""Convert a binary image to hexadecimal files for $readmemh, one 32-bit word per line.

usage: bin2hex.py [--beside <file>] <image.bin> <output.hex> <number of words> [<output2.hex> <number of words> ...]

The image is cut in order: first words to the first output, the rest to the next one (the program
memory of the SD8 soft core is made of two memories, see firmware/targets/sd8/rtl/soc.v of OpenStagebox).
--beside: a second image, for memories with 36 bits a word (boxes/behringer-sd16/soundgrid/rtl/cpu/prog_rom.v). Half a byte of it goes in
front of each word, the lower half first; what is left over of the memory is zero.
"""
import struct
import sys

args, beside = sys.argv[1:], None
if args[0] == '--beside':
    beside, args = open(args[1], 'rb').read(), args[2:]
data = open(args[0], 'rb').read()
parts = [(args[i], int(args[i + 1])) for i in range(1, len(args), 2)]
size, words = len(data), sum(w for _, w in parts)
if size > 4 * words:
    sys.exit(f'image too large: {size} bytes for {4 * words}')
lines = ['%08x' % w for w in struct.unpack('<%dI' % words, data + bytes(4 * words - size))]
if beside is not None:
    if 2 * len(beside) > words:
        sys.exit(f'too much beside the image: {len(beside)} bytes for {words // 2}')
    beside += bytes(words // 2 - len(beside))
    lines = ['%x' % (beside[i >> 1] >> 4 * (i & 1) & 15) + line for i, line in enumerate(lines)]
pos = 0
for name, n in parts:
    with open(name, 'w') as f:
        f.write('\n'.join(lines[pos:pos + n]) + '\n')
    pos += n
print(f'{args[0]}: {size} bytes of {4 * words}')
