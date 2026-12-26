#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The 48 V button of the web page: its lines of script.txt, as they are sent, run in node with invented events and a clock of their own.
48 V comes on only after one press of 2 s that nothing has interrupted; what a browser does not tell, such as the release of a key while
Cmd is down on a Mac, must not count as holding on. Without node nothing is tested. usage: test_hold.py <firmware>"""
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
import pack_page  # noqa: E402

BENCH = r"""
let now = 1e6, timers = new Map, id = 0, sent = [];
Date.now = () => now;
globalThis.setInterval = (f, ms) => (timers.set(++id, {f, ms, at: now + ms}), id);
globalThis.clearInterval = i => timers.delete(i);
const wait = ms => { for (let end = now + ms; now < end; Y = ++now) for (const t of [...timers.values()]) if (now >= t.at) { t.at += t.ms; t.f(); } };
var S = {p48: [0], locked: 0}, N = 0, X = 0, Y = now, I = 0, Z = 1, h_ = 0, b_ = 0;
var document = {hidden: false}, p = {style: {setProperty() {}}, releasePointerCapture() {}}, $ = () => p;
var E = (path, v) => { sent.push(v); S.p48[0] = +(v != 'off'); };
SCRIPT;
let held = {};                               // modifiers
const key = (type, k) => { let stopped = 0; p[type]({type: type.slice(2), key: k, repeat: false, ...held, preventDefault() { stopped = 1; }}); return stopped; };
const down = k => { if (k == 'Meta') held = {metaKey: true}; return key('onkeydown', k); };
const up = k => { if (k == 'Meta') held = {}; return key('onkeyup', k); };
const again = k => p.onkeydown({type: 'keydown', key: k, repeat: true, ...held, preventDefault() {}});
const press = () => p.onpointerdown({button: 0, pointerId: 1}), lift = () => { p.onpointerup(); p.onclick(); }, leave = () => p.onpointerleave();
const ON = 'on?confirm=yes';
let bad = 0;
const check = (name, on, want, f) => {
    S.p48[0] = on; sent = []; f(); wait(5000);
    if (sent.join() != want.join()) { bad++; console.log('WRONG ' + name + ': [' + sent + '], not [' + want + ']'); }
    // Whatever came before: a tap switches off, a press of 2 s on.
    for (const k of [' ', 'Enter']) up(k); up('Meta'); p.onblur();
    S.p48[0] = 1; sent = []; press(); wait(50); lift(); press(); wait(2100); lift();
    if (sent.join() != ['off', ON].join()) { bad++; console.log('WRONG after ' + name + ': [' + sent + ']'); }
};
for (const k of [' ', 'Enter']) {
    check(k + ' held', 0, [ON], () => { down(k); for (let i = 0; i < 60; i++) wait(50), again(k); up(k); });
    check(k + ' tapped, on', 1, ['off'], () => { down(k); wait(50); up(k); });
    check(k + ' tapped, off', 0, [], () => { down(k); wait(50); up(k); });
    check(k + ' let go early', 0, [], () => { down(k); wait(1900); up(k); });
    check(k + ' down, Cmd down, the release is lost', 0, [], () => { down(k); wait(500); down('Meta'); });
    check(k + ' down, Cmd tapped, the release is lost', 0, [], () => { down(k); wait(500); down('Meta'); up('Meta'); });
    check(k + ' down under Cmd, the release is lost', 0, [], () => { down('Meta'); down(k); });
    check(k + ' down under Cmd, on', 1, [], () => { down('Meta'); down(k); up('Meta'); });
    for (const other of ['Shift', 'Control', 'Alt', 'Tab', 'a', 'Escape'])
        check(k + ' down, then ' + other, 0, [], () => { down(k); wait(500); down(other); });
    check('focus goes', 0, [], () => { down(k); wait(500); p.onblur(); });
    // Key and pointer together: whichever comes second ends both, in every order of the releases.
    for (const on of [0, 1]) for (const keyFirst of [0, 1]) for (const keyLast of [0, 1]) for (const gap of [100, 1500])
        check(k + (keyFirst ? ' then' : ' after') + ' pointer, on ' + on + ', last up ' + (keyLast ? 'key' : 'pointer') + ', ' + gap, on, [], () => {
            keyFirst ? down(k) : press(); wait(gap); keyFirst ? press() : down(k); wait(3000); keyLast ? lift() : up(k); wait(50); keyLast ? up(k) : lift(); });
    // The press is over with the switching on: what comes while it is still down sends nothing.
    check('pointer held to the end, then ' + k, 0, [ON], () => { press(); wait(2500); down(k); wait(50); up(k); wait(50); lift(); });
    check(k + ' held to the end, then pointer', 0, [ON], () => { down(k); wait(2500); press(); wait(50); lift(); wait(50); up(k); });
}
check('pointer held', 0, [ON], () => { press(); wait(2500); lift(); });
check('pointer slides off', 0, [], () => { press(); wait(500); leave(); });
check('another key alone', 0, [], () => { down('a'); wait(3000); up('a'); });
if (!down(' ') || !up(' ') || down('Tab')) { bad++; console.log('WRONG: the click of the browser, or the way on with Tab'); }
process.exit(bad ? 1 : 0);
"""


def main():
    if not shutil.which('node'):
        print('test_hold: no node, nothing tested')
        return 0
    text = pack_page.page(sys.argv[1])
    begin, end = text.index("p=$('p');"), text.index('T=(c,')
    r = subprocess.run(['node', '--input-type=commonjs', '-'], input=BENCH.replace('SCRIPT;', text[begin:end], 1), text=True, capture_output=True)
    print((r.stdout + r.stderr).strip() or 'OK 48 V button: pointer, keys, and what is lost of them')
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
