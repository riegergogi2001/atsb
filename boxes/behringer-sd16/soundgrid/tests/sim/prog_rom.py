#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What tb_prog_rom.v read out of the program memory against the program and the web page that went in. usage: prog_rom.py <folder>"""
import sys

d = sys.argv[1] + '/'
lines = open(d + 'rom.txt').read().split()
words, wrong = lines[:-1], int(lines[-1])
assert len(words) == 7168 and all(set(w) <= set('0123456789abcdef') for w in words), 'words missing or unknown'
program = b''.join(int(w[1:], 16).to_bytes(4, 'little') for w in words)
page = bytes(int(a[0], 16) | int(b[0], 16) << 4 for a, b in zip(words[::2], words[1::2]))
want, beside = open(d + 'fw.bin', 'rb').read(), open(d + 'web_page.bin', 'rb').read()
assert len(want) > 24576 and program[:len(want)] == want and not any(program[len(want):]), 'the program'
assert len(beside) == 3584 and page == beside, 'the page'
assert wrong == 0, '%d words differ in another order' % wrong
print('program memory: %d bytes of program and %d of the web page come out as they went in' % (len(want), len(beside)))
