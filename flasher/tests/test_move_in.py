# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The move into Applications: made-up programs and folders, real copies and signatures. Only on a Mac."""
import subprocess
import sys
from pathlib import Path

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform

from atsb import __version__
from atsb.core.errors import ManagerError
from atsb.platform import move_in, self_replace
from atsb.platform.move_in import NAMES, wanted
from atsb.platform.paths import PORTABLE_DIR
from atsb.ui import move_window
from test_self_replace import app, ended, gone, version

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
MARK = "com.apple.quarantine"


@pytest.fixture
def downloaded(tmp_path):
    """The program as it comes out of a download, with the mark of macOS on it."""
    folder = tmp_path / "Downloads"
    folder.mkdir()
    at = app(folder, "2.0.0")
    subprocess.run(["/usr/bin/xattr", "-w", MARK, "0081;00000000;Browser;", str(at)], check=True)
    return at


@pytest.fixture
def applications(tmp_path):
    at = tmp_path / "Applications"
    at.mkdir()
    return at


def marks(at):
    return subprocess.run(["/usr/bin/xattr", "-lr", str(at)], capture_output=True, text=True, check=True).stdout


def move(downloaded, applications):
    return ended(self_replace.swap_after(gone(), move_in.prepare(downloaded, applications), "/usr/bin/true"))


def test_into_an_empty_folder(downloaded, applications):
    assert move(downloaded, applications) == 0
    assert [p.name for p in applications.iterdir()] == [NAMES[0]] and version(applications / NAMES[0]) == "2.0.0"
    assert MARK not in marks(applications / NAMES[0])
    assert downloaded.exists() and MARK in marks(downloaded), "the download belongs to the user"


def test_the_folder_is_made(downloaded, tmp_path):
    assert move(downloaded, tmp_path / "home") == 0 and version(tmp_path / "home" / NAMES[0]) == "2.0.0"


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("there", ["1.9.0", "2.0.0"])
def test_an_older_or_the_same_one_is_replaced_under_its_name(downloaded, applications, name, there):
    app(applications, there, name=name)
    assert move(downloaded, applications) == 0
    assert [p.name for p in applications.iterdir()] == [name] and version(applications / name) == "2.0.0"


def test_a_newer_one_stays(downloaded, applications):
    app(applications, "2.0.10", name=NAMES[0])
    with pytest.raises(ManagerError, match="newer version 2.0.10") as e:
        move_in.prepare(downloaded, applications)
    assert "Open that one" in e.value.next_steps and version(applications / NAMES[0]) == "2.0.10"


@pytest.mark.parametrize("facts", [dict(version="1.0.0", identifier="org.example.other"), dict(version="one")])
def test_what_is_not_ours_stays(downloaded, applications, facts):
    app(applications, name=NAMES[0], **facts)
    with pytest.raises(ManagerError) as e:
        move_in.prepare(downloaded, applications)
    assert e.value.code == "NOT_MOVED" and version(applications / NAMES[0]) == facts["version"]
    assert len(list(applications.iterdir())) == 1


def test_a_folder_that_cannot_be_written(downloaded, applications):
    applications.chmod(0o555)
    try:
        with pytest.raises(ManagerError) as e:
            move_in.prepare(downloaded, applications)
    finally:
        applications.chmod(0o755)
    assert e.value.code == "NOT_MOVED" and not list(applications.iterdir())


def test_one_that_does_not_open_leaves_the_folder_as_it_was(downloaded, applications):
    p = move_in.prepare(downloaded, applications)
    assert ended(self_replace.swap_after(gone(), p, "/usr/bin/false")) == 6 and not (applications / NAMES[0]).exists()


def test_when_it_is_offered(downloaded):
    assert wanted(downloaded) and not wanted(None)
    assert not wanted(Path("/Applications/ATSB Flasher.app")) and not wanted(Path.home() / "Applications/Tools/ATSB Flasher.app")
    (downloaded.parent / PORTABLE_DIR).mkdir()
    assert not wanted(downloaded), "its data lies beside it"


# -- the question ----------------------------------------------------------------------------------

@pytest.fixture
def question(services, downloaded, applications, monkeypatch):
    """The answers that the user will give, and what was asked and done."""
    done = {"answers": [], "asked": 0, "swaps": [], "warnings": []}

    def ask():
        done["asked"] += 1
        return done["answers"].pop(0)
    monkeypatch.setattr(self_replace, "running_app", lambda: downloaded)
    monkeypatch.setattr(move_in, "applications", lambda: applications)
    monkeypatch.setattr(move_window, "ask", ask)
    monkeypatch.setattr(self_replace, "swap_after", lambda *a: done["swaps"].append(a))
    monkeypatch.setattr(move_window.QMessageBox, "warning", lambda *a: done["warnings"].append(a[2]))
    return done


def test_yes(services, question):
    question["answers"] = [True]
    assert move_window.move_offered(services) and len(question["swaps"]) == 1


def test_no_is_kept_for_this_version(services, question):
    question["answers"] = [False]
    assert not move_window.move_offered(services) and not move_window.move_offered(services)
    assert question["asked"] == 1 and not question["swaps"]
    services.state.set_setting(move_window.SAID_NO, "0.0.1")
    question["answers"] = [False]
    assert not move_window.move_offered(services) and question["asked"] == 2
    assert services.state.setting(move_window.SAID_NO) == __version__


def test_a_failure_is_said_and_the_program_goes_on(services, question, applications):
    app(applications, "9.0.0", name=NAMES[0])
    question["answers"] = [True]
    assert not move_window.move_offered(services) and not question["swaps"]
    assert "newer version 9.0.0" in question["warnings"][0]


def test_nobody_is_asked_from_the_sources(services, question, monkeypatch):
    monkeypatch.setattr(self_replace, "running_app", lambda: None)
    assert not move_window.move_offered(services) and not question["asked"]
