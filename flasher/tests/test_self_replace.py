# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The program in the place of the old one: made-up programs, real unpacking, signatures and changes of names. Only on a Mac."""
import os
import plistlib
import subprocess
import sys
import time

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from atsb.core.errors import ManagerError
from atsb.platform import self_replace
from atsb.platform.self_replace import IDENTIFIER, PREFIX, possible, prepare, swap_after, sweep
from atsb.ui.update_control import Doing
from simulated_updates import program, server  # noqa: F401 - one is a fixture

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
WORKS = 'for a; do last="$a"; done\necho "{}" > "$last"\n'


def app(folder, version, script=WORKS, identifier=IDENTIFIER, name="ATSB-Flasher.app"):
    """A made-up program, signed for this computer only, as ours is."""
    at = folder / name
    (at / "Contents/MacOS").mkdir(parents=True)
    (at / "Contents/Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": identifier, "CFBundleShortVersionString": version, "CFBundleExecutable": "run", "CFBundlePackageType": "APPL"}))
    (at / "Contents/MacOS/run").write_text(f"#!/bin/sh\n{script}")
    (at / "Contents/MacOS/run").chmod(0o755)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(at)], check=True, capture_output=True)
    return at


def archive(tmp_path, *a, **k):
    made = tmp_path / "made"
    made.mkdir()
    new = app(made, *a, **k)
    out = tmp_path / "new.zip"
    subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", str(new), str(out)], check=True)
    return out


def version(at):
    return plistlib.loads((at / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]


@pytest.fixture
def old(tmp_path):
    """The program that runs now, in a folder with a space and an accent and under a name that the user gave it."""
    folder = tmp_path / "Saját appok"
    folder.mkdir()
    return app(folder, "1.0.0", name="ATSB Flasher.app")


def only(old):
    return [p.name for p in old.parent.iterdir()] == [old.name]


def ended(process):
    return process.wait(20)


def gone():
    """The number of a process that has ended."""
    p = subprocess.Popen(["/usr/bin/true"])
    p.wait()
    return p.pid


def test_the_new_one_takes_the_place_and_is_opened(tmp_path, old):
    p = prepare(archive(tmp_path, "2.0.0"), "2.0.0", old)
    assert version(old) == "1.0.0", "nothing is changed before this program has ended"
    opened = tmp_path / "opened"
    opener = tmp_path / "opener"
    opener.write_text(f'#!/bin/sh\necho "$1" > "{opened}"\n')
    opener.chmod(0o755)
    assert ended(swap_after(gone(), p, str(opener))) == 0
    assert version(old) == "2.0.0" and only(old) and opened.read_text().strip() == str(old)


def test_it_waits_until_the_old_one_has_ended(tmp_path, old):
    p = prepare(archive(tmp_path, "2.0.0"), "2.0.0", old)
    running = subprocess.Popen(["/bin/sleep", "30"])
    swap = swap_after(running.pid, p, "/usr/bin/true")
    time.sleep(.5)
    assert swap.poll() is None and version(old) == "1.0.0"
    running.kill()
    running.wait()
    assert ended(swap) == 0 and version(old) == "2.0.0"


def test_one_that_does_not_open_is_taken_back(tmp_path, old):
    p = prepare(archive(tmp_path, "2.0.0"), "2.0.0", old)
    assert ended(swap_after(gone(), p, "/usr/bin/false")) == 6 and version(old) == "1.0.0"


def test_a_new_one_that_has_gone_changes_nothing(tmp_path, old):
    p = prepare(archive(tmp_path, "2.0.0"), "2.0.0", old)
    p.new.rename(tmp_path / "elsewhere.app")
    assert ended(swap_after(gone(), p, "/usr/bin/true")) == 5 and version(old) == "1.0.0"


@pytest.mark.parametrize("made, words", [
    (dict(version="1.9.0"), "not version"), (dict(identifier="org.example.other"), "not version"), (dict(script="exit 1\n"), "code 1")])
def test_a_wrong_or_broken_one_is_refused(tmp_path, old, made, words):
    made = {"version": "2.0.0"} | made
    with pytest.raises(ManagerError, match=words) as e:
        prepare(archive(tmp_path, **made), "2.0.0", old)
    assert e.value.code == "UPDATE_NOT_INSTALLED" and only(old) and version(old) == "1.0.0"


def test_one_that_was_changed_after_it_was_signed(tmp_path, old):
    made = tmp_path / "made"
    made.mkdir()
    new = app(made, "2.0.0")
    with (new / "Contents/MacOS/run").open("a") as f:
        f.write("true\n")
    subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", str(new), str(tmp_path / "new.zip")], check=True)
    with pytest.raises(ManagerError, match="codesign"):
        prepare(tmp_path / "new.zip", "2.0.0", old)
    assert only(old)


def test_no_archive(tmp_path, old):
    (tmp_path / "new.zip").write_bytes(b"no archive")
    with pytest.raises(ManagerError):
        prepare(tmp_path / "new.zip", "2.0.0", old)
    assert only(old)


def test_where_it_may_not_be_replaced(tmp_path, old):
    assert possible(old) and not possible(None)
    hidden = tmp_path / "AppTranslocation/x"
    hidden.mkdir(parents=True)
    assert not possible(app(hidden, "1.0.0"))
    old.parent.chmod(0o555)
    try:
        assert not possible(old)
    finally:
        old.parent.chmod(0o755)


def test_only_old_leftovers_are_removed(old):
    a, b, other = (old.parent / n for n in (f"{PREFIX}a", f"{PREFIX}b", "mine"))
    for d in (a, b, other):
        d.mkdir()
        (d / "x").write_text("x")
    for d in (a, other):
        os.utime(d, (1, 1))
    sweep(old.parent)
    assert not a.exists() and b.exists() and other.exists()


# -- in the window ---------------------------------------------------------------------------------

@pytest.fixture
def gui(open_window, server, services, tmp_path, old, monkeypatch):  # noqa: F811
    """The window of the old program, with 99.0.0 on the server."""
    monkeypatch.setattr(self_replace, "running_app", lambda: old)
    data = archive(tmp_path, "99.0.0").read_bytes()
    server.publish(flasher=program(server, "99.0.0", data))
    d = open_window(services)
    d.connect(*d.usb.devices)
    assert d.wait(lambda: d.w.updates.checked and d.w.updates.doing is Doing.NOTHING)
    d.idle()
    return d


def test_one_click_replaces_it(gui, old, monkeypatch):
    swaps = []
    monkeypatch.setattr(self_replace, "swap_after", lambda process, p: swaps.append((process, p)))
    gui.shot("update-and-restart")
    gui.click("Update and restart: ATSB Flasher 99.0.0")
    assert gui.wait(lambda: swaps and not gui.w.isVisible()), "the window has closed"
    (process, p), = swaps
    assert process == os.getpid() and p.app == old and version(p.new) == "99.0.0"


def test_a_failure_leaves_the_file_to_the_user(gui, old, monkeypatch):
    def broken(*_):
        raise ManagerError("UPDATE_NOT_INSTALLED", "invented")
    monkeypatch.setattr(self_replace, "prepare", broken)
    gui.click("Update and restart: ATSB Flasher 99.0.0")
    assert gui.wait(lambda: gui.w.updates.doing is Doing.NOTHING)
    gui.idle()
    assert gui.w.isVisible() and "could not be installed" in gui.text() and gui.w.news.program_button.text() == "Show in Finder"
    assert version(old) == "1.0.0"


def test_never_while_a_stagebox_is_written(gui, monkeypatch):
    swaps = []
    monkeypatch.setattr(self_replace, "swap_after", lambda *a: swaps.append(a))
    monkeypatch.setattr(gui.w, "_writes", lambda: True)
    gui.w._replace_program(object())
    assert not swaps and gui.w.isVisible()
