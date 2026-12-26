# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The first page of an SD16 with three firmwares on SIMULATED hardware: fixtures and readers for the one-click tests.

One click is only for proven firmware, so the registry of these tests calls every payload proven. The rule itself:
test_levels.py and test_home.py."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from firmware_files import make  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

KEY = "SIM0000000000001"
WRITE = 291 * 36 + 1            # reports of one complete write: blocks of 36 reports, and the restart


@pytest.fixture
def box():
    return SimulatedStagebox("SD16 03.00")


@pytest.fixture
def gui(services, tmp_path, factory_file, open_window, usb, monkeypatch):  # noqa: F811
    """ATSB for SoundGrid, a second firmware and the original one, all with their files. Nothing connected."""
    usb.devices.clear()
    monkeypatch.setattr(services.registry, "proven", lambda *_: True)
    make(services, tmp_path, "ATSB for SoundGrid")
    make(services, tmp_path, "Second", "0.1.0")
    services.original.add(factory_file[0])
    g = open_window(services)
    g.connect()
    g.click_state = g.w.one_click
    return g


def cards(gui):
    """The visible rows: their columns stand one below the other."""
    found = [c for c in gui.w.home.choices.rows if c.isVisible()]
    assert len({(c.width(), c.x(), c.height(), c.versions.parent().x(), c.mark.parent().x(), c.info.x()) for c in found}) == 1
    return {c.choice.name: c for c in found}


def marked(gui):
    """The firmwares whose (i) says that this computer wrote them last."""
    return [name for name, c in cards(gui).items() if "Last written from this computer" in c.info._info().text()]
