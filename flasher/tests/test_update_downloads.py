# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What a server can answer, and what is left on the disk. Against a server on this computer."""
import os
import shutil
import threading
import time

import pytest

from atsb.core.errors import ManagerError
from atsb.updates import fetch, updater
from atsb.updates.fetch import Address, Cancel
from simulated_updates import cut, endless, files, headers, manifest, new, redirect, redirect_to, refused, server  # noqa: F401 - two are fixtures

# -- downloads -------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer, code", [
    (cut, "UPDATE_UNREACHABLE"), (endless, "UPDATE_DAMAGED"), (redirect, "UPDATE_UNREACHABLE"), (lambda h: headers(h, 1 << 40), "UPDATE_DAMAGED"),
    (lambda h: headers(h, 0, 404), "UPDATE_UNREACHABLE"), (lambda h: h.wfile.write(b"hello\r\n"), "UPDATE_UNREACHABLE"), (lambda h: None, "UPDATE_UNREACHABLE")])
@pytest.mark.parametrize("name", ["feed.json", "feed.json.sig", "image"])
def test_answers_that_are_none(server, services, new, answer, code, name):  # noqa: F811
    server.publish(new)
    if name != "image":
        server.answer[name] = answer
        refused(lambda: services.updates.check(Cancel()), code)
        return
    services.updates.check(Cancel())
    server.answer[new[0]["path"]] = answer
    refused(lambda: services.updates.download_firmware(Cancel()), code)
    assert files(services) == [updater.STORED], "nothing of it is left"
    server.answer.clear()
    assert services.updates.download_firmware(Cancel()) == 1


def test_a_changed_byte_in_the_image(server, services, new):  # noqa: F811
    server.publish(new)
    server.files[new[0]["path"]] = new[1][:-1] + b"!"
    services.updates.check(Cancel())
    refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_DAMAGED")
    assert files(services) == [updater.STORED]


def test_what_came_before_an_error_stays(server, services, new, resources):  # noqa: F811
    second = manifest(resources, "2.1.0", b"\x99\x11" * 128)
    server.publish(new, second)
    server.answer[second[0]["path"]] = cut
    services.updates.check(Cancel())
    refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_UNREACHABLE")
    assert [p.version for p in services.updates.found().firmware] == ["2.1.0"]


def test_cancel_while_the_server_is_silent(server, services, new):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    reached, release, cancel = threading.Event(), threading.Event(), Cancel()

    def silent(h):
        headers(h, new[0]["size"])
        h.wfile.write(b"x" * 1000)
        reached.set()
        release.wait(20)
    server.answer[new[0]["path"]] = silent
    errors = []

    def work():
        try:
            services.updates.download_firmware(cancel)
        except ManagerError as e:
            errors.append(e.code)
    t = threading.Thread(target=work)
    t.start()
    assert reached.wait(5)
    cancel.now()
    t.join(5)
    alive = t.is_alive()
    release.set()
    assert not alive and errors == ["CANCELLED"] and files(services) == [updater.STORED]


def test_a_silent_server_ends_by_itself(server, services, new, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fetch, "SILENCE", .1)
    release = threading.Event()
    server.answer["feed.json.sig"] = lambda h: release.wait(20)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_UNREACHABLE")
    release.set()


def test_no_space_and_no_permission(server, services, new, monkeypatch):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    with monkeypatch.context() as m:
        m.setattr(fetch.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(1, 1, 0))
        assert "free space" in refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_NOT_SAVED").what
    with monkeypatch.context() as m:
        def full(*a, **k):
            raise PermissionError(13, "Permission denied")
        m.setattr(fetch.tempfile, "mkstemp", full)
        refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_NOT_SAVED")
        m.setattr(updater, "write_bytes", full)
        refused(lambda: services.updates.check(Cancel()), "UPDATE_NOT_SAVED")
    assert files(services) == [updater.STORED] and services.updates.found().firmware


@pytest.mark.parametrize("url", ["http://example.org/x/", "http://localhost/", "ftp://127.0.0.1/", "file:///etc/", "https://", "https://u:p@example.org/", "x",
                                 "https://example.org/?a=1", "http://127.0.0.1.example.org/", "https://example.org:99999/", "http://[::1/"])
def test_addresses_that_may_not_be_used(url):
    refused(lambda: Address(url), "UPDATE_UNREACHABLE")


@pytest.mark.parametrize("name", ["feed.json.sig", "image"])
def test_headers_that_come_too_slowly(server, services, new, monkeypatch, name):  # noqa: F811
    """Each byte comes in time, their end never does."""
    server.publish(new)
    services.updates.check(Cancel())
    monkeypatch.setattr(fetch, "PATIENCE", .3)
    stop = threading.Event()

    def trickle(h):
        h.wfile.write(b"HTTP/1.1 200 OK\r\nX: ")
        while not stop.wait(.02):
            h.wfile.write(b"x")
    server.answer[new[0]["path"] if name == "image" else name] = trickle
    errors = []

    def work():
        try:
            services.updates.check(Cancel()) if name != "image" else services.updates.download_firmware(Cancel())
        except ManagerError as e:
            errors.append((e.code, "too slow" in e.detail))
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(5)
    alive = t.is_alive()
    stop.set()
    assert not alive and errors == [("UPDATE_UNREACHABLE", True)]


def test_a_large_file_may_take_longer_than_its_beginning(server, services, new, monkeypatch):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    monkeypatch.setattr(fetch, "PATIENCE", .3)

    def slow(h):
        headers(h, len(new[1]))
        for i in range(0, len(new[1]), 100_000):
            h.wfile.write(new[1][i:i + 100_000])
            time.sleep(.1)
    server.answer[new[0]["path"]] = slow
    assert services.updates.download_firmware(Cancel()) == 1


def test_what_a_killed_download_left_goes_at_the_start(server, services, make_services):  # noqa: F811
    folder = services.updates.firmware_folder
    folder.mkdir(parents=True)
    for name in (".download-old.part", ".download-new.part", "other.part"):
        (folder / name).write_bytes(b"x")
    old = time.time() - 2 * fetch.LEFT_BEHIND
    os.utime(folder / ".download-old.part", (old, old))
    os.utime(folder / "other.part", (old, old))
    make_services()
    assert sorted(p.name for p in folder.iterdir()) == [".download-new.part", "other.part"], "a second window may be downloading"


# -- the one redirect ------------------------------------------------------------------------------

@pytest.fixture
def moved(server, monkeypatch):  # noqa: F811
    """This computer stands for GitHub and for its download host: what `answer` sends away may come back here."""
    monkeypatch.setattr(fetch, "MOVES", {"127.0.0.1": ("127.0.0.1",)})
    return server.url


def test_files_that_lie_on_the_download_host(server, services, new, moved):  # noqa: F811
    server.publish(new)
    for name in list(server.files):
        server.files["real-" + name] = server.files[name]
        server.answer[name] = redirect_to(f"{moved}real-{name}")
    services.updates.check(Cancel())
    assert services.updates.download_firmware(Cancel()) == 1
    assert all(set(h) == {"Host", "Accept-Encoding"} for h in server.headers), "nothing is told to the other host either"


def test_the_query_of_the_new_place_is_kept(server, moved):  # noqa: F811
    server.answer["a.bit"] = redirect_to(f"{moved}b.bit?sig=1%2F2&x=y")
    server.answer["b.bit?sig=1%2F2&x=y"] = lambda h: (headers(h, 2), h.wfile.write(b"ok"))
    assert Address(server.url).read("a.bit", 10, Cancel()) == b"ok"


@pytest.mark.parametrize("url", ["", "//", "/atsb/b.bit", "https://127.0.0.1/b.bit", "http://example.org/b.bit", "http://127.0.0.1.example.org/b.bit",
                                 "http://me:word@127.0.0.1/b.bit", "ftp://127.0.0.1/b.bit", "http://[/b.bit"])
def test_places_where_no_file_may_come_from(server, moved, url):  # noqa: F811
    server.answer["a.bit"] = redirect_to(url)
    refused(lambda: Address(server.url).read("a.bit", 10, Cancel()), "UPDATE_UNREACHABLE")
    assert len(server.asked) == 1


def test_only_one_redirect(server, moved):  # noqa: F811
    server.answer["a.bit"] = redirect_to(f"{moved}b.bit")
    server.answer["b.bit"] = redirect_to(f"{moved}c.bit")
    server.files["c.bit"] = b"ok"
    refused(lambda: Address(server.url).read("a.bit", 10, Cancel()), "UPDATE_UNREACHABLE")


def test_a_changed_file_from_the_download_host(server, services, new, moved):  # noqa: F811
    server.publish(new)
    name = new[0]["path"]
    server.files["real"] = new[1][:-1] + b"!"
    server.answer[name] = redirect_to(f"{moved}real")
    services.updates.check(Cancel())
    refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_DAMAGED")


def test_who_may_send_where():
    assert fetch.MOVES == {"github.com": ("release-assets.githubusercontent.com", "objects.githubusercontent.com")}
