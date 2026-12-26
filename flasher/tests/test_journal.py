# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""How a write from the checks page is told in the log. SIMULATED stageboxes."""
import pytest

from one_click_page import box, gui, open_window  # noqa: F401 - first: the Qt platform

from atsb.operations.base import Component, Outcome, Result  # noqa: E402


@pytest.fixture
def checked(gui, box, services, monkeypatch):  # noqa: F811
    """On the checks page, with every statement ticked."""
    monkeypatch.setattr(services.registry, "proven", lambda *_: False)
    gui.connect(box)
    gui.check("Second")
    gui.read_all()
    return gui


def last(gui):  # noqa: F811
    return gui.w.journal.lines[-1].split("  ", 1)[1]


def test_a_write_that_never_started(checked, box, usb):  # noqa: F811
    usb.busy = True
    checked.start()
    usb.busy = False
    assert not box.reports and last(checked).startswith("not written: Second 0.1.0"), last(checked)
    assert not checked.w.details.map.cells.failed


def test_a_write_that_broke_off(checked, box):  # noqa: F811
    box.unplug_after = 36 * 100 + 5
    checked.start()
    assert last(checked).startswith("incomplete: Second 0.1.0") and checked.w.details.map.cells.failed


def test_a_complete_write(checked, box):  # noqa: F811
    checked.start()
    assert last(checked).startswith("done: Second 0.1.0 was written, SHA-256 ")


@pytest.mark.parametrize("outcome", [Outcome.FAILED, Outcome.CANCELLED])
def test_a_result_that_says_nothing_is_never_done(checked, box, outcome, monkeypatch):  # noqa: F811
    """Neither an error nor a written outcome: no operation of today returns it, and it must not read as a success."""
    empty = Result("install-firmware", outcome, "?", [Component("Stagebox firmware", outcome, "?")])
    monkeypatch.setattr("atsb.operations.firmware.InstallFirmware._run", lambda *_: empty)
    checked.start()
    assert last(checked).startswith("incomplete: Second 0.1.0")
    checked.w.open_home()
    monkeypatch.setattr(checked.w.s.registry, "proven", lambda *_: True)
    checked.idle()
    checked.connect(box)
    checked.write("Second")
    status, title, *_ = checked.w.one_click.outcome
    assert status == "blocked" and title == "It is not known whether Second 0.1.0 is complete"
    assert not [x for x in checked.w.journal.lines if "done:" in x]
