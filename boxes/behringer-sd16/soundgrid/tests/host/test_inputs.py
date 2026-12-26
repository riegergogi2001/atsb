#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""An SD8 has 8 preamps: the web takes no gain and no 48 V for an input above 8. usage: test_inputs.py <nettest built for an SD8>"""
from test_web_api import Unit

u = Unit()
assert u.send(b'PUT /gain/8/24')[1]['gain'][7] == 24 and u.send(b'PUT /48v/8/on?confirm=yes')[1]['p48'][7] == 1
before = u.does()
for ch in (9, 10, 16, 17):
    for line in (b'PUT /gain/%d/24', b'PATCH /gain/%d/up', b'PUT /48v/%d/on?confirm=yes', b'PUT /48v/%d/off'):
        assert u.send(line % ch)[0] == 400, line % ch
assert u.does() == before and before[0] == 0x80, 'nothing changed, 48 V on input 8 alone'
assert u.send(b'PUT /48v/8/off')[0] == 200 and u.does()[0] == 0
u.close()
print('OK inputs: 8 with gain and 48 V, none above')
