#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Copyright (c) 2026 S32 AoIP port contributors
"""s32_record.py against the page of the finished program, which runs on the computer (fw/tests/unit.c) with a network on each port: idle, a cable of each network pulled, both out, and
48 V switched on meanwhile. The box is reached over 127.0.0.1. usage: test_s32_record.py <unit.lib> <its folder>"""
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / 'behringer-sd16/aoip/tests'))
import test_two_ports as two  # noqa: E402

LOCK = threading.Lock()


class Box(http.server.BaseHTTPRequestHandler):
    """Hands a request to the program, over the network that the port of this server stands for. Time goes by with the requests: half a second each."""
    protocol_version = 'HTTP/1.0'

    def do_GET(self):
        if self.server.world.dead == self.server.side:
            time.sleep(2.2)                                  # a cable that is out: the question runs into its time limit
            return
        with LOCK:
            w, side = self.server.world, self.server.side
            w.asked = getattr(w, 'asked', 0) + 1
            w.lines.append(self.command + ' ' + self.path)
            if w.plan and w.asked in w.plan:
                w.plan[w.asked](w)
            w.run(500, 1)
            if not w.link >> side & 1:
                self.close_connection = True                 # as a box whose cable is out: no answer
                return
            w.side = side
            try:
                with two.reached_at(w.ours[side], w.unit_mac(side)):
                    raw = w.web(b'GET ' + self.path.encode(), 40000 + w.asked % 20000)
            except (ValueError, AssertionError):             # the cable is in, but the network is not used yet, or the bench is asked for an address meanwhile: no answer either
                raw = b''
            w.side = 0
            self.wfile.write(raw)

    def log_message(self, *a):
        pass


def run(w, *rules, seconds=20, plan=None, dead=None):
    w.plan, w.asked, w.lines, w.dead = plan, 0, [], dead
    servers = []
    for side in (0, 1):
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Box)
        s.world, s.side = w, side
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servers.append(s)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'x.jsonl'
        p = subprocess.run([sys.executable, str(HERE / 's32_record.py'), '--test', 'x', '--a', '127.0.0.1:%d' % servers[0].server_port, '--b', '127.0.0.1:%d' % servers[1].server_port,
                            '--seconds', str(seconds), '--out', str(out), *rules], capture_output=True, text=True)
        lines = [json.loads(line) for line in out.read_text().splitlines()]
    for s in servers:
        s.shutdown()
    assert not p.stderr, p.stderr
    assert set(w.lines) <= {'GET /s', 'GET /d'} and len(w.lines) <= 2 * seconds + 2, (set(w.lines), len(w.lines))
    text = json.dumps(lines)
    assert not any(x in text for x in ('127.0.0.1', '"mac"', '"ip"', '"ipb"', 'STAGE', 'S32-', '"leader"', '"from"')), 'something private'
    return p.returncode, lines[-1], p.stdout


def link(value):
    return lambda w: setattr(w, 'link', value)


def main():
    two.compare.load(sys.argv[1])
    w = two.with_audio(sys.argv[2])
    w.web(b'PUT /48v/3/off', 39997)                          # that scene has it on
    w.run(200, 1)
    code, last, said = run(w, '--plays', '1', '--both', '--nets', '2,2', '--follows', '--rate', '48000', seconds=8)
    assert code == 0 and last['right'], said
    # Each cable once: away and back, and the audio goes on.
    code, last, said = run(w, '--plays', '1', '--both', '--pulls', 'A=1', '--pulls', 'B=1', plan={6: link(2), 12: link(3), 24: link(1), 30: link(3)}, seconds=30)
    assert code == 0 and last['right'] and last['ways']['1'].keys() >= {'1', '2', '3'}, said
    # A wrong expectation, and what must never happen in a test: 48 V changes.
    code, last, said = run(w, '--plays', '2', '--rate', '96000', seconds=4)
    assert code == 1 and 'output 2: free' in said and 'WRONG' in said, said
    code, last, said = run(w, seconds=5, plan={5: lambda w: w.web(b'PUT /48v/9/on?confirm=yes', 39999)})
    assert code == 1 and '48 V WAS ON at inputs [9]' in said, said
    # It was on before the test began: just as wrong.
    code, last, said = run(w, seconds=3)
    assert code == 1 and '48 V WAS ON at inputs [9]' in said, said
    w.web(b'PUT /48v/9/off', 39998)
    # A network that is dead for the whole test: the other one is asked all the same.
    code, last, said = run(w, '--gaps', '99', seconds=12, dead=0)
    assert last['ways'] and "questions answered" in said , said
    # Both out for two seconds and back: the box may have started again.
    code, last, said = run(w, '--gaps', '99', plan={4: link(0), 12: link(3)}, seconds=8)
    assert code == 1 and 'has the box started again' in said, said
    code, last, said = run(w, seconds=3, plan={1: link(0)})
    assert code == 2 and 'NO ANSWER' in said, said
    print('OK s32_record.py: idle, both cables pulled, a wrong expectation, 48 V on, a dead network, a restart, no box')


if __name__ == '__main__':
    main()
