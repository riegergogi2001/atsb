#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Label, maker, model, version and build: every place that shows one of them says what fw/version.h says, and no two of them differ.

usage: test_version.py <control_server> <webbench> <folder of a firmware build>

The places: discovery (mDNS), the records and answers that a controller fills its device information and status views from, the JSON
of the web page, the page itself, and the program of the unit. Both test programs are compiled with the stamp of the build, as the
program is. Then fw/stamp.sh itself, in a repository made for it: the date is the one of the commit, and changed files show."""
import gzip
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import version
from test_control import NAME, Unit, dns_records, question, query, text, word

HERE = Path(__file__).resolve().parent
CONTROL, WEB, FW = sys.argv[1], sys.argv[2], Path(sys.argv[3])
V = version.version()
MODEL8 = V['MODEL'].encode().ljust(8, b'\0')
MAKER8 = V['MAKER'].encode().ljust(8, b'\0')
VERSION4 = struct.pack('>BBH', int(V['MAJOR']), int(V['MINOR']), int(V['PATCH']))
MAC = bytes.fromhex('02533da00bff')                      # of control_server.c
SERIAL = MAC[:3] + b'\xff\xfe' + MAC[3:]


def record(unit, ask):
    """The content of the record that the request `ask` on port 8700 brings."""
    request = bytes.fromhex('ffff002000010000' + '00' * 8) + b'Audinate' + struct.pack('>HHI', 0x073e, ask, 0x64)
    got = [d[32:] for ip, port, source, d in unit.datagram(8700, request) if port == 8702 and word(d, 26) == (ask & ~1 if ask != 0x13 else 0x11)]
    assert got, hex(ask)
    return got[0]


def padded(field):
    """The text of a field that is filled up with zeros."""
    name = field.rstrip(b'\0')
    assert b'\0' not in name and len(name) < len(field)
    return name.decode()


def test_controller(build):
    """What Dante Controller shows of a unit: product, model, maker, their versions, serial number, address and link speed."""
    unit = Unit(CONTROL)
    unit.ms = 10
    unit.datagram(5353, b'')
    txt = {}
    for service in ('arc', 'cmc'):
        full = f'{NAME}._netaudio-{service}._udp.local'
        entries = [r[5] for p in query(unit, question(full, 16)) for r in p if r[1] == full and r[2] == 16]
        txt[service] = dict(e.split('=', 1) for e in entries[0])
    for service in txt:
        assert txt[service]['mf'] == V['MAKER'] and txt[service]['model'] == '_' + MODEL8.hex(), (service, txt[service])
    assert txt['arc']['router_info'] == V['MODEL'] and txt['cmc']['id'] == SERIAL.hex()
    # The versions of the network part are those of real units, not ours.
    assert (txt['arc']['arcp_vers'], txt['arc']['router_vers'], txt['cmc']['cmcp_vers'], txt['cmc']['server_vers']) == ('2.8.9', '4.4.0', '1.2.0', '4.1.0')

    board, product, network = record(unit, 0x61), record(unit, 0xc1), record(unit, 0x13)
    assert board[12:20] == MODEL8 and padded(board[0x38:0xb8]) == V['MODEL'], 'model of the board'
    assert board[:8].hex() == '0401000604010003', 'versions of the network part'
    assert (product[:8], product[8:16], product[16:24]) == (MAKER8, MODEL8, SERIAL), 'maker, model, serial number'
    assert product[24:28] == product[28:32] == product[0x12c:0x130] == VERSION4, 'software, firmware and product version'
    assert (padded(product[0x2c:0xac]), padded(product[0xac:0x12c]), padded(product[0x130:])) == (V['MAKER'], V['MODEL'], build)
    assert len(product) == 336 and len(board) == 200, 'the lengths of real records'
    assert word(network, 6) == 100 and network[10:16] == MAC and network[16:20] == bytes((169, 254, 7, 9)), 'link speed, addresses'

    result, a = unit.ask(0x1003)
    assert result == 1 and [text(a, word(a, 10 + k)) for k in (6, 8, 20, 22)] == [V['MODEL'], ':1', NAME, NAME]
    assert unit.ask(0x1002)[1][10:] == NAME.encode() + b'\0'
    assert unit.ask(0x1001, bytes(10), 8800, 0x1200)[1][12:20] == SERIAL
    assert NAME == V['MODEL'] + '-' + MAC[3:].hex() and 'Dante' not in NAME + V['MAKER'] + V['MODEL'], 'no such name goes on the network'
    unit.process.stdin.close()
    assert unit.process.wait() == 0


def test_web(build, stamp):
    """The page and the API of the unit: label, version, date and commit of the build, name and addresses."""
    sys.path.insert(0, str(HERE.parent / 'base/sd16/tests/host'))
    import net_bench as nb
    b = nb.Bench(WEB)
    nb.lease(b, lease=0xffffffff)
    code, _, body = nb.get(b, b'/s', 1030)
    s = json.loads(body)
    assert code == 200 and (s['firmware'], s['label']) == (build, V['LABEL']), s
    d = json.loads(nb.get(b, b'/d', 1031)[2])
    assert (d['label'], d['version'], d['built'], d['commit']) == (V['LABEL'], V['VERSION']) + stamp, d
    assert d['name'] == V['MODEL'] + '-' + nb.US[3:].hex() and bytes(d['mac']) == nb.US and bytes(d['ip']) == nb.IP_US, d
    page = gzip.decompress(nb.get(b, b'/', 1032)[2]).decode()
    # The page shows them where they come from: nothing of it is spelled in the page.
    for shown in ('S.label', "Firmware<td>'+S.firmware", "'Name',m.name", "'Ethernet',m.mac", "'Address',m.ip"):
        assert shown in page, shown
    assert not any(x in page for x in (V['LABEL'], V['VERSION'], stamp[1]))
    b.close()


def test_program(build, stamp):
    """The program that would be written to the unit carries the same texts, and its stamp is that of the sources as they are."""
    assert version.stamp(FW / 'build.h') == stamp == version.sources(), (version.stamp(FW / 'build.h'), stamp, version.sources())
    program = (FW / 'fw.bin').read_bytes()
    for part in (build, V['LABEL'], V['MAKER'], V['MODEL']):
        assert part.encode() in program, part
    assert {'SD16': b'SD8-', 'SD8': b'SD16-'}[V['MODEL']] not in program, 'the name of another box'


def test_stamp():
    """fw/stamp.sh: the date of the commit and not of today, a + for a changed or a new file of the firmware, and no file written twice."""
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_DATE='2001-02-03T04:05:06+0000',
               GIT_COMMITTER_DATE='2001-02-03T04:05:06+0000')
    with tempfile.TemporaryDirectory() as root:
        root = Path(root)

        def git(*words):
            return subprocess.run(('git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid') + words,
                                  check=True, capture_output=True, text=True, env=env).stdout.strip()

        def stamp():
            subprocess.run(('sh', str(script), str(root / 'out' / 'build.h')), check=True, env=env)
            return version.stamp(root / 'out' / 'build.h')
        script = root / 'boxes/behringer-sd16/aoip' / 'fw' / 'stamp.sh'
        script.parent.mkdir(parents=True)
        shutil.copy(version.FW / 'stamp.sh', script)
        (root / 'boxes/behringer-sd16/aoip' / 'a.c').write_text('1\n')
        (root / '.gitignore').write_text('out/\n')
        git('init', '-q')
        git('add', '.')
        git('commit', '-q', '-m', 'first')
        name = git('log', '-1', '--format=%H')[:7]
        assert stamp() == ('2001-02-03', name)
        written = (root / 'out' / 'build.h').stat().st_mtime_ns
        assert stamp() == ('2001-02-03', name) and (root / 'out' / 'build.h').stat().st_mtime_ns == written, 'written again for the same sources'
        (root / 'notes.txt').write_text('not a file of the firmware\n')
        assert stamp() == ('2001-02-03', name)
        (root / 'boxes/behringer-sd16/aoip' / 'a.c').write_text('2\n')
        assert stamp() == ('2001-02-03', name + '+'), 'a changed file does not show'
        git('checkout', '-q', '--', 'boxes/behringer-sd16/aoip/a.c')
        for path in 'boxes/behringer-sd16/aoip/new.c', 'boxes/behringer-sd8/aoip/web.txt':
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text('3\n')
            assert stamp() == ('2001-02-03', name + '+'), 'a new file does not show'
            (root / path).unlink()


def main():
    stamp = version.stamp(Path(WEB).parent / 'build.h')
    build = version.build_text(Path(WEB).parent / 'build.h')
    assert re.fullmatch(r'\d+\.\d+\.\d+ \d{4}-\d\d-\d\d [0-9a-f]{7}\+?', build), build
    test_controller(build)
    test_web(build, stamp)
    test_program(build, stamp)
    test_stamp()
    print(f'version: {V["MAKER"]} {V["MODEL"]} "{V["LABEL"]}" {build} in discovery, records, answers, web page, API and program')


if __name__ == '__main__':
    main()
