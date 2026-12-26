# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Updates without the window: the whole way, the program itself and the command. Against a server on this computer."""
import os
import re
import socket
from pathlib import Path

import pytest

from atsb import __version__, cli
from atsb.updates import config, ed25519, updater
from atsb.updates.fetch import Cancel
from simulated_updates import files, ids, new, program, refused, server  # noqa: F401 - two are fixtures

# -- the way that works ----------------------------------------------------------------------------

def test_from_the_server_to_the_box(server, services, new, make_services):  # noqa: F811
    server.publish(new)
    u = services.updates
    found = u.check(Cancel())
    assert [p.id for p in found.firmware] == [new[0]["id"]] and not found.program and found.size == new[0]["size"]
    assert new[0]["id"] not in ids(services), "a list alone adds nothing"
    seen = []
    assert u.download_firmware(Cancel(), lambda *x: seen.append(x)) == 1
    assert seen[0] == (0, found.size) and seen[-1] == (found.size, found.size)
    assert new[0]["id"] not in ids(services)
    assert [p.id for p in u.adopt()] == [new[0]["id"]] and not u.found()
    again = make_services()                     # the next start, from the stored copy
    p = next(p for p in again.registry.firmware if p.id == new[0]["id"])
    assert not p.local and again.registry.proven(p.payload_sha256, p.device)
    assert again.registry.firmware_for(again.device()).id == p.id


def test_nothing_is_said_about_who_asks(server, services, new):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    assert server.asked == ["/atsb/feed.json.sig", "/atsb/feed.json"]
    assert all(set(h) == {"Host", "Accept-Encoding"} for h in server.headers)


def test_the_address_of_the_released_program():
    """Read from the file, because the tests take both away: the release "updates" of the public repository, and a whole key."""
    text = Path(config.__file__).read_text("utf-8")
    assert 'ADDRESS = "https://github.com/riegergogi2001/atsb/releases/download/updates/"' in text
    key = bytes.fromhex(re.search(r'PUBLIC_KEY = "([0-9a-f]{64})"', text)[1])
    assert ed25519.decode(key) is not None


def test_without_an_address_nobody_is_contacted(services, monkeypatch, capsys):
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("contacted"))
    assert config.ADDRESS == "" and config.PUBLIC_KEY == "" and not services.updates.enabled
    refused(lambda: services.updates.check(Cancel()), "UPDATE_UNREACHABLE")
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    assert cli.main(["--data-dir", str(services.paths.root), "updates"]) == 0
    assert "no update address" in capsys.readouterr().out


# -- the program itself ----------------------------------------------------------------------------

def test_the_program_is_only_downloaded(server, services):  # noqa: F811
    server.publish(flasher=program(server, "98.0.0"))
    services.updates.check(Cancel())
    old = services.updates.download_program(Cancel())
    server.publish(flasher=program(server, "99.0.0"))
    found = services.updates.check(Cancel())
    path = services.updates.download_program(Cancel())
    assert found.program.version == "99.0.0" and services.updates.have_program(found.program_file)
    assert path.read_bytes() == server.files[path.name] and not path.stat().st_mode & 0o111 and not old.exists()


def test_an_older_program_that_cannot_be_removed(server, services):  # noqa: F811
    server.publish(flasher=program(server, "99.0.0"))
    services.updates.check(Cancel())
    (services.paths.updates / "program/a folder").mkdir(parents=True)
    assert services.updates.download_program(Cancel()).is_file()


def test_the_program_file_is_hashed_once(server, services, monkeypatch):  # noqa: F811
    server.publish(flasher=program(server, "99.0.0"))
    file = services.updates.check(Cancel()).program_file
    path = services.updates.download_program(Cancel())
    hashed, real = [], updater.sha256_file
    monkeypatch.setattr(updater, "sha256_file", lambda p: hashed.append(p) or real(p))
    assert all(services.updates.have_program(file) for _ in range(5)) and len(hashed) == 1
    path.write_bytes(b"x" * file.size)
    os.utime(path, (1, 1))
    assert not services.updates.have_program(file)


def test_the_same_or_an_older_program_is_no_news(server, services):  # noqa: F811
    for version in (__version__, "0.1.0"):
        server.publish(flasher=program(server, version))
        assert not services.updates.check(Cancel())


def test_no_program_for_this_computer(server, services):  # noqa: F811
    server.publish(flasher=program(server, "99.0.0", platform="amiga"))
    found = services.updates.check(Cancel())
    assert found.program and not found.program_file
    refused(lambda: services.updates.download_program(Cancel()), "UPDATE_UNREACHABLE")


# -- command line ----------------------------------------------------------------------------------

def test_the_command(server, services, new, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    base = ["--data-dir", str(services.paths.root), "updates"]
    server.publish(new, flasher=program(server, "99.0.0"))
    assert cli.main(base) == 0
    out = capsys.readouterr().out
    assert "ATSB Flasher 99.0.0" in out and new[0]["id"] in out and "Downloaded" not in out
    assert not services.updates.firmware_folder.exists()
    assert cli.main([*base, "--download"]) == 0 and "Downloaded: 1" in capsys.readouterr().out
    assert new[0]["id"] in ids(services)
    asked = len(server.asked)
    with services.lock():
        assert cli.main(base) == 1 and len(server.asked) == asked, "not while something is written"
