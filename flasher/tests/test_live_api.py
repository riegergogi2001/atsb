# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The only way of the live side to the network: two requests, and answers that nobody trusts. Servers of the test on this computer."""
import copy
import inspect
import json
import re
import socket
import threading
import time
from ipaddress import IPv4Address
from pathlib import Path

import pytest

from atsb.live import web_api
from atsb.live.web_api import LIMIT, NoStagebox, Page, get
from simulated_web import AOIP_DETAILS, AOIP_STATE, DETAILS, STATE

HERE = IPv4Address("127.0.0.1")


@pytest.fixture
def server():
    """Starts a server that gives one answer to each connection. Returns its port and what it was asked."""
    open_ = []

    def start(answer):
        s, asked = socket.create_server(("127.0.0.1", 0)), []
        open_.append(s)

        def run():
            while True:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                with c:
                    try:
                        asked.append(c.recv(4096))
                        for part in answer() if callable(answer) else [answer]:
                            c.sendall(part)
                    except OSError:
                        pass
        threading.Thread(target=run, daemon=True).start()
        return s.getsockname()[1], asked
    yield start
    for s in open_:
        s.close()


def ok(content) -> bytes:
    return b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n" + (content if isinstance(content, bytes) else json.dumps(content).encode())


def test_the_whole_list_of_requests(server):
    port, asked = server(ok(STATE))
    assert [p.value for p in Page] == ["/s", "/d"]
    for page in Page:
        get(HERE, page, port)
    assert asked == [f"GET {x} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode() for x in ("/s", "/d")]
    for other in ("/s", "/48v/1/on?confirm=yes", None):
        with pytest.raises(PermissionError):
            get(HERE, other, port)
    assert len(asked) == 2


def test_no_other_way_to_a_box_in_the_whole_program():
    """The interface that is read here also changes gain and 48 V. Nothing of the program may ever do that."""
    source = Path(web_api.__file__).parents[1]
    texts = {p.relative_to(source).as_posix(): p.read_text("utf-8") for p in source.rglob("*.py")}
    assert sorted(n for n, t in texts.items() if re.search(r"create_connection|import (socket|http|urllib|requests)|from (socket|http|urllib|requests)|QTcp|QUdp|QNetworkAccess", t)) == [
        "live/web_api.py", "updates/fetch.py"]
    # The second one takes files from the update address: a stagebox has no HTTPS, and plain HTTP is refused but to this computer itself.
    assert texts["updates/fetch.py"].count(".request(") == texts["updates/fetch.py"].count('.request("GET", ') == 1
    assert not [n for n, t in texts.items() if re.search(r"\b(PUT|PATCH|POST|DELETE)\b", t)]
    assert inspect.getsource(web_api).count("sendall(") == 1


@pytest.mark.parametrize("answer", [b"", b"hello", b"HTTP/1.1 404 Not Found\r\n\r\n{}", b"HTTP/1.1 200 OK\r\n\r\n<html>", ok([1]), ok(b"[" * 9000),
                                    ok(b'{"in": 1e999}x'), b"\xff" * 100, b"SSH-2.0-OpenSSH_9.9\r\n"])
def test_a_strangers_server(server, answer):
    with pytest.raises(NoStagebox):
        get(HERE, Page.STATE, server(answer)[0])


def test_a_huge_answer_is_not_read_to_its_end(server):
    sent = []

    def endless():
        yield ok(b"")
        while True:
            sent.append(1)
            yield b" " * 4096
    with pytest.raises(NoStagebox, match="too long"):
        get(HERE, Page.STATE, server(endless)[0])
    time.sleep(.2)
    assert len(sent) * 4096 < 200 * LIMIT


def test_a_slow_answer_ends_in_time(server):
    def drops():
        for byte in ok(STATE):
            time.sleep(.05)
            yield bytes([byte])
    began = time.monotonic()
    with pytest.raises(NoStagebox):
        get(HERE, Page.STATE, server(drops)[0])
    assert time.monotonic() - began < 2


@pytest.mark.parametrize("name", [b"Content-Length", b"content-length"])
def test_an_answer_on_a_connection_that_stays_open(server, name):
    """Complete as soon as the announced length is there. What comes after it does not count."""
    body = json.dumps(STATE).encode()

    def answer():
        yield b"HTTP/1.1 200 OK\r\n" + name + b": %d\r\nConnection: keep-alive\r\n\r\n" % len(body)
        yield body[:100]
        time.sleep(.05)
        yield body[100:]
        time.sleep(5)
    began = time.monotonic()
    assert get(HERE, Page.STATE, server(answer)[0]) == STATE and time.monotonic() - began < 1


def test_nobody_there(server):
    port = server(b"")[0] + 0
    s = socket.create_server(("127.0.0.1", 0))
    free = s.getsockname()[1]
    s.close()
    assert free != port
    with pytest.raises(NoStagebox):
        get(HERE, Page.STATE, free)


def test_both_firmwares_are_understood():
    s, d = web_api.state(STATE), web_api.details(DETAILS)
    assert (s.label, s.lv1, s.playing, s.rate, len(s.gain), len(s.outputs)) == (None, True, None, 96000, 16, 8)
    assert (d.mac, d.name, d.version, d.link, d.port) == ("02:53:3a:01:02:03", "", "", (True, True), 0)
    s, d = web_api.state(AOIP_STATE), web_api.details(AOIP_DETAILS)
    assert (s.label, s.lv1, s.playing) == ("Dante mode", None, (2, 12)) and (d.name, d.version, d.lost) == ("SD16-010203", "0.2.0", 3)
    first = {k: v for k, v in AOIP_STATE.items() if k != "aes"} | {"state": [3] * 8}
    assert web_api.state(first).playing == (8, 8), "0.1.0 has shorter lists"


@pytest.mark.parametrize("change", [
    {"in": None}, {"in": []}, {"in": [0] * 15}, {"in": ["0"] * 16}, {"in": [True] * 16}, {"in": [0.5] * 16}, {"in": [10 ** 400] * 16}, {"in": [0] * 5000},
    {"out": {}}, {"gain": [999] * 16}, {"p48": [2] * 16}, {"p48": [0] * 8}, {"clock": 9}, {"clock": "3"}, {"rate": -1}, {"rate": None}, {"lv1": 2},
    {"firmware": 1}, {"label": 5}, {"state": "33"}, {"damaged": -1}])
def test_a_state_with_a_wrong_value(change):
    with pytest.raises(NoStagebox):
        web_api.state(copy.deepcopy(STATE) | change)


@pytest.mark.parametrize("change", [{"mac": [0] * 6}, {"mac": [1] * 5}, {"mac": [256] * 6}, {"mac": "02533a"}, {"link": [1]}, {"port": 2}, {"lost": -1},
                                    {"name": 7}, {"link": [1, 7]}])
def test_details_with_a_wrong_value(change):
    with pytest.raises(NoStagebox):
        web_api.details(copy.deepcopy(DETAILS) | change)


def test_words_from_a_box_are_short_and_plain():
    d = web_api.details(AOIP_DETAILS | {"name": "a\n\u202eb\0" + "x" * 500})
    assert d.name.startswith("abx") and len(d.name) == web_api.MAX_TEXT
