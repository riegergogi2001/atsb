# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""ATSB VSC on the page “This Mac”, and its installer in a build. Nothing is installed and no other program is started."""
import plistlib

import pytest
from PySide6.QtWidgets import QApplication

from atsb.core.fsutil import sha256_bytes, write_json
from atsb.platform import mac_software
from atsb.ui.mac_page import MacPage
from test_prepare_resources import staging  # noqa: F401 - a fixture

DATA = b"xar!" + b"\x05" * 900


def put_package(folder, version="0.2.0", data=DATA):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ATSB-VSC.pkg").write_bytes(data)
    write_json(folder / "ATSB-VSC.json", {"version": version, "size": len(DATA), "sha256": sha256_bytes(DATA)})
    return folder / "ATSB-VSC.pkg"


def put_plist(file, version):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(plistlib.dumps({"CFBundleShortVersionString": version}))


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A Mac without ATSB VSC; what would be started is only noted."""
    monkeypatch.setattr(mac_software, "INSTALLED", tmp_path / "driver/Info.plist")
    monkeypatch.setattr(mac_software.subprocess, "Popen", (started := []).append)
    return started


@pytest.mark.parametrize("installed, action", [(None, "Install…"), ("0.1.0", "Update…"), ("0.2.0", "Install again…"), ("0.10.0", "Install again…"),
                                               ("beta", "Install again…")])
def test_the_button_says_what_it_does(qapp, mac, tmp_path, installed, action):
    put_package(tmp_path / "res/mac")
    if installed:
        put_plist(mac_software.INSTALLED, installed)
    page = MacPage(tmp_path / "res")
    assert page.install.text() == action and page.install.isEnabled()
    assert not mac, "nothing is opened before the click"


def test_a_click_opens_the_package_in_apples_installer_once(qapp, mac, tmp_path):
    file = put_package(tmp_path / "res/mac")
    page = MacPage(tmp_path / "res")
    page.install.click()
    page.install.click()
    assert mac == [["/usr/bin/open", "-b", "com.apple.installer", str(file)]] and not page.install.isEnabled()
    put_plist(mac_software.INSTALLED, "0.2.0")
    page._opening.stop()
    page.look()
    assert page.install.text() == "Install again…" and page.install.isEnabled()


def test_a_changed_package_is_not_opened(qapp, mac, tmp_path):
    put_package(tmp_path / "res/mac", data=DATA[:-1] + b"x")
    page = MacPage(tmp_path / "res")
    page.install.click()
    assert not mac and page.install.isEnabled() and "damaged" in page._problem


def test_a_build_without_the_package_cannot_install(qapp, mac, tmp_path):
    page = MacPage(tmp_path)
    page.install.click()
    assert not page.install.isEnabled() and not mac


def version_of_the_sources(staging):  # noqa: F811
    return mac_software.plist_version(staging.REPO / "mac-aoip/driver/Info.plist")


def test_the_package_is_staged_with_its_facts(staging, tmp_path, capsys):  # noqa: F811
    file = put_package(tmp_path / "in", version_of_the_sources(staging))
    staging.stage(res := tmp_path / "resources", None, file)
    staging.check(res)
    assert mac_software.packed(res).intact() and "with ATSB VSC" in capsys.readouterr().out


@pytest.mark.parametrize("damage", ["other version", "other content", "no facts"])
def test_a_wrong_package_stops_the_build(staging, tmp_path, damage):  # noqa: F811
    version = version_of_the_sources(staging)
    file = put_package(tmp_path / "in", "9.9" if damage == "other version" else version, DATA[::-1] if damage == "other content" else DATA)
    if damage == "no facts":
        file.with_suffix(".json").unlink()
    with pytest.raises(SystemExit):
        staging.stage(tmp_path / "resources", None, file)
    assert not (tmp_path / "resources").exists(), "nothing half finished"
    staging.stage(res := tmp_path / "resources", None, put_package(tmp_path / "good", version))
    (res / mac_software.FACTS).unlink() if damage == "no facts" else (res / mac_software.PACKAGE).write_bytes(b"later")
    with pytest.raises(SystemExit):
        staging.check(res)
