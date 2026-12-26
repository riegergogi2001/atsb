#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
"""multiboot_install.py --dry-run with made-up images and a made-up key: right ones pass and lie where the loader looks for them, a bitstream that the loader would refuse is refused."""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import mcu_image  # noqa: E402
import multiboot_install as install  # noqa: E402

KEY = bytes(range(1, 161))


def program(base, body=b''):
    """A packed program for the slot at `base`."""
    raw = struct.pack('<II', 0x2000C000, base + 0x151) + bytes(0x158) + body
    return mcu_image.xor_mask(mcu_image.build_plain(raw, b'S32 ', base), KEY)


def main():
    sg, aoip = bytes(range(256)) * 20, bytes(range(255, -1, -1)) * 9 + b'end'
    table = b'S32bits:' + b''.join(struct.pack('<II', len(b), install.crc_words(len(b).to_bytes(4, 'big') + b)) for b in (sg, aoip))
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'key').write_bytes(KEY)

        def run(**changed):
            files = {'loader.packed.bin': program(install.LOADER_BASE, table), 'soundgrid-program.packed.bin': program(install.SG_MCU_BASE),
                     'aoip-program.packed.bin': program(install.AOIP_MCU_BASE), 'soundgrid.bit': sg, 'aoip.bit': aoip}
            for name, data in {**files, **{k.replace('__', '.').replace('_', '-'): v for k, v in changed.items()}}.items():
                (d / name).write_bytes(data)
            r = subprocess.run([sys.executable, str(TOOLS / 'multiboot_install.py'), '--dry-run', '--images', str(d), '--key', str(d / 'key')], capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

        status, text = run()
        assert status == 0 and 'nothing written' in text, text
        # 5,124 bytes are two sectors of 4 KB: the second record begins at 0x2000, four blocks of 2 KB behind 0x1000
        assert 'AoIP bitstream record: blocks 4100..' in text, text
        for wrong, why in (({'aoip__bit': aoip[:-1] + b'?'}, 'record CRC'), ({'soundgrid__bit': sg[:-1]}, 'expected 5120'),
                           ({'loader__packed__bin': program(install.LOADER_BASE)}, 'does not say'), ({'aoip_program__packed__bin': program(install.SG_MCU_BASE)}, 'not in slot')):
            status, text = run(**wrong)
            assert status != 0 and why in text, (wrong.keys(), text)
    print('installer: right images pass, four kinds of wrong ones are refused')


if __name__ == '__main__':
    main()
