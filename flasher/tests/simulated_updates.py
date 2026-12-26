# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""An update server on this computer, with a key that is made for the test. Nothing here reaches the internet."""
import http.server
import importlib.util
import json
import threading
from pathlib import Path

import pytest

from conftest import SD8_MANIFEST, placeholder_bit
from atsb.core.errors import ManagerError
from atsb.core.fsutil import sha256_bytes
from atsb.flashing.backends import sdx_protocol
from atsb.updates import config, updater

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/make_feed.py"
KEY = bytes(range(32))                  # of these tests only
OTHER_KEY = bytes(range(1, 33))


def load_script():
    spec = importlib.util.spec_from_file_location("make_feed", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


make_feed = load_script()
PUBLIC = make_feed.public_key(KEY)


def manifest(resources, version="2.0.0", pattern=b"\x21\x43" * 128, **changes):
    """(manifest, image) of a new version of the SD8 firmware."""
    image = placeholder_bit(pattern)
    d = json.loads((resources / SD8_MANIFEST).read_text("utf-8")) | {
        "id": f"update-sd8-{version}", "version": version, "path": f"update-sd8-{version}.bit", "level": "proven"} | changes
    return d | {"size": len(image), "sha256": sha256_bytes(image), "payload_sha256": sha256_bytes(sdx_protocol.strip_bit_header(image))} | changes, image


class Server:
    """Serves `files`. `answer`: replaces what a name gets, a function of the request handler."""

    def __init__(self):
        self.files, self.answer, self.asked, self.headers = {}, {}, [], []
        self.serial = 0
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.rpartition("/")[2]
                server.asked.append(self.path)
                server.headers.append(dict(self.headers))
                if name in server.answer:
                    return server.answer[name](self)
                data = server.files.get(name)
                self.send_response(200 if data is not None else 404)
                self.send_header("Content-Length", str(len(data or b"")))
                self.end_headers()
                self.wfile.write(data or b"")

            def log_message(self, *_):
                pass

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *_):         # a client that hangs up is what several tests do
                pass
        self._server = Quiet(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/atsb/"
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()

    def publish(self, *packages, flasher=None, serial=None, key=KEY, change=lambda d: d):
        """A signed feed with these (manifest, image) pairs. `change`: of the list before it is signed."""
        self.serial = serial or self.serial + 1
        feed = change({"format": 1, "serial": self.serial, "flasher": flasher,
                       "firmware": [{"file": m["path"], "size": m["size"], "manifest": m} for m, _ in packages]})
        self.files |= {m["path"]: image for m, image in packages}
        raw = json.dumps(feed).encode()
        self.files["feed.json"], self.files["feed.json.sig"] = raw, make_feed.sign(key, raw)

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def server(monkeypatch):
    s = Server()
    monkeypatch.setenv(config.VARIABLE, s.url)
    monkeypatch.setattr(config, "PUBLIC_KEY", PUBLIC.hex())
    yield s
    s.close()


@pytest.fixture
def new(resources):
    return manifest(resources)


def refused(work, code):
    with pytest.raises(ManagerError) as e:
        work()
    assert e.value.code == code, e.value
    return e.value


def files(services):
    return sorted(p.name for p in services.paths.updates.rglob("*") if p.is_file())


def ids(services):
    return [p.id for p in services.registry.firmware]


# -- what a server can answer ----------------------------------------------------------------------

def headers(h, length, status=200, **more):
    h.send_response(status)
    for k, v in ({"Content-Length": str(length)} | more).items():
        h.send_header(k.replace("_", "-"), v)
    h.end_headers()


def cut(h):
    headers(h, 60)
    h.wfile.write(b"x" * 10)


def endless(h):
    h.send_response(200)
    h.end_headers()
    while True:
        h.wfile.write(b" " * 65536)


def redirect(h):
    headers(h, 0, 302, Location="http://127.0.0.1:1/other")


def redirect_to(url):
    """An answer that sends to `url`."""
    return lambda h: headers(h, 0, 302, Location=url)


def program(server, version, data=b"program" * 50, platform=None):
    name = f"ATSB-Flasher-{version}.zip"
    server.files[name] = data
    return {"version": version, "notes": ["Two things are new."],
            "files": {platform or updater.platform_name(): {"file": name, "size": len(data), "sha256": sha256_bytes(data)}}}
