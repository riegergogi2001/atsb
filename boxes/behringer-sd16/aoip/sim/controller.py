# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What a controller and a browser do with the simulated unit in the tests of the whole system: requests on ports 4440 and 8700 with their
answers, a subscription, a request of the web page. Every wait is one in the time of the simulation, with a limit."""
import json
import struct

from box import OUTPUTS
from cosim import nb
from peers import HOST_PORT, MDNS_GROUP, STAGE, dns_name, group_mac

MS = 1_000_000
PATCH = {1: 1, 8: 2, 9: 2, 12: 1} if OUTPUTS == 12 else {1: 1, 4: 2, 5: 2, 8: 1}     # output: channel of STAGE-A


def wait(sim, what, done, limit):
    """Runs until `done()` says so, `limit` ns at most."""
    end = sim.now + limit
    while not done():
        assert sim.now < end, 'the unit does not: %s (%d ms)' % (what, sim.now // MS)
        sim.step()
    return sim.now


def ask(sim, net, code, content=b'', port=4440, version=0x2809):
    """A request of the controller. Returns result and answer."""
    request = struct.pack('>5H', version, 10 + len(content), 0x1234, code, 0) + content
    seen = len(net.answers)
    sim.send(nb.udp(HOST_PORT, port, request))
    wait(sim, 'answer the request %#x' % code, lambda: any(s == port and d[6:8] == request[6:8] for s, d in net.answers[seen:]), 30 * MS)
    d = next(d for s, d in net.answers[seen:] if s == port and d[6:8] == request[6:8])
    return struct.unpack('>H', d[8:10])[0], d


def tell(sim, kind, content=b''):
    """A question or an order of type `kind` on port 8700."""
    head = struct.pack('>4H', 0xffff, 32 + len(content), 1, 0) + bytes(8) + b'Audinate' + struct.pack('>HHI', 0x073e, kind, 0x64)
    sim.send(nb.udp(HOST_PORT, 8700, head + content))


def look_for(sim, *names):
    """One question of a receiver in discovery for the texts (TXT) of all `names`."""
    questions = b''.join(dns_name(n) + struct.pack('>HH', 16, 1) for n in names)
    sim.send(nb.udp(5353, 5353, struct.pack('>6H', 0, 0, len(names), 0, 0, 0) + questions, dst=MDNS_GROUP, mac=group_mac(MDNS_GROUP)))


def record(sim, net, kind, content=b'', answer=None):
    """The content of the record that comes for `kind`; `answer` is its type if that is not the even number below."""
    seen = len(net.records)
    tell(sim, kind, content)
    found = lambda: [d[32:] for port, d in net.records[seen:] if port == 8702 and d[26:28] == struct.pack('>H', answer or kind & ~1)]
    wait(sim, 'send the record %#x' % kind, found, 30 * MS)
    return found()[0]


def set_rate(sim, net, hz):
    """The order for another sample rate. Returns when it was given; its answer is the record, which comes after the change."""
    seen, at = len(net.records), sim.now
    tell(sim, 0x81, struct.pack('>II', 1, hz))
    wait(sim, 'answer the order for %d Hz' % hz, lambda: any(p == 8702 and d[26:28] == b'\0\x80' and d[36:40] == struct.pack('>I', hz) for p, d in net.records[seen:]), 60 * MS)
    return at


def play(sim, net):
    """Waits until the controller sees all of PATCH play. Returns when."""
    wait(sim, 'ask STAGE-A for a flow', lambda: net.fed and net.rate == net.says, 250 * MS)
    limit = sim.now + 100 * MS
    while True:
        result, a = ask(sim, net, 0x3000, bytes((0, 1, 0, 1, 0, 0)))
        if result == 1 and all(a[4 + 20 * out:8 + 20 * out] == bytes.fromhex('01010009') for out in PATCH):
            return sim.now
        assert sim.now < limit, 'the outputs do not play: %s' % a[10:].hex()
        sim.until(sim.now + 2 * MS)


def subscription(pairs):
    """The order of a controller: (output, channel, unit) for each."""
    texts, items = b'', b''
    for out, channel, unit in pairs:
        at = 12 + 6 * len(pairs) + len(texts)
        items += struct.pack('>3H', out, at, at + len(channel) + 1)
        texts += channel.encode() + b'\0' + unit.encode() + b'\0'
    return bytes([len(pairs), len(pairs)]) + items + texts


def put(web, line, port):
    """A request that changes something. Returns the code and the state that comes back."""
    c = nb.Client(web, port, isn=port * 77777)
    code, _, body = nb.answer(c.run(line + b' HTTP/1.1\r\nHost: 198.18.2.3\r\n\r\n'))
    c.close()
    return code, json.loads(body) if body[:1] == b'{' else body
