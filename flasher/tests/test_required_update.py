# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""A newer ATSB Flasher has to be installed before the old one writes a firmware of ours again: in the window and on the command line. What
must stay possible: the original firmware, the end of a write that broke off, and everything without a network. SIMULATED stagebox and server."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from atsb.operations.firmware import InstallFirmware, RestoreFactory  # noqa: E402
from atsb.ui.update_control import Doing  # noqa: E402
from atsb.updates.fetch import Cancel  # noqa: E402
from simulated_updates import cut, new, program, server  # noqa: E402, F401 - two are fixtures

OURS, ORIGINAL = "SoundGrid for SD8", "Original Behringer"


@pytest.fixture
def gui(open_window, server, services):  # noqa: F811
    """The window after its check at the start, with a newer program on the server."""
    server.publish(flasher=program(server, "99.0.0"))
    d = open_window(services)
    d.connect(*d.usb.devices)
    assert d.wait(lambda: d.w.updates.checked and d.w.updates.doing is Doing.NOTHING)
    d.idle()
    return d


def blocked(services):
    plan = InstallFirmware(services).prepare()
    return plan.error.code if plan.error else ""


def test_the_page_opens_by_itself_once_and_the_line_stays(gui):
    assert gui.w.pages.currentWidget() is gui.w.news and "Update ATSB Flasher first" in gui.text() and "ATSB Flasher 99.0.0" in gui.text()
    gui.shot("update-first")
    gui.click("Back")
    gui.w.updates.changed.emit()
    assert gui.w.pages.currentWidget() is gui.w.home, "it does not come again and again"
    assert gui.w.home.notice.isVisible() and not gui.w.home.notice.later.isVisible()
    gui.shot("update-first-home")


def test_the_button_leads_to_the_update_and_writes_nothing(gui, usb):
    gui.click("Back")
    b = gui.button_for(OURS)
    assert b.accessibleName().startswith("Update ATSB Flasher before SoundGrid for SD8") and b.isEnabled() and "too old" in gui.seen()
    assert b.text() == "Update first…"
    b.click()
    gui.idle()
    assert gui.w.pages.currentWidget() is gui.w.news and not usb.devices[0].reports


def test_the_new_program_is_downloaded_and_shown(gui, monkeypatch):
    shown = []
    monkeypatch.setattr("atsb.ui.updates_page.system.reveal", shown.append)
    gui.click("Download: ATSB Flasher 99.0.0")
    assert gui.wait(lambda: gui.w.updates.doing is Doing.NOTHING)
    gui.idle()
    gui.w.news.program_button.click()
    assert [p.name for p in shown] == ["ATSB-Flasher-99.0.0.zip"] and shown[0].is_file()


def test_the_original_firmware_can_still_be_written(gui, services, factory_file):
    gui.click("Back")
    services.original.add(factory_file[0])
    gui.w.home.redraw()
    assert gui.button_for(ORIGINAL).accessibleName().startswith(("Write Original", "Check Original"))
    assert RestoreFactory(services, services.original.path(next(iter(services.registry.originals)))).prepare().error is None


def test_no_operation_writes_our_firmware(services, server):  # noqa: F811
    assert blocked(services) == ""
    server.publish(flasher=program(server, "99.0.0"))
    services.updates.check(Cancel())
    assert blocked(services) == "PROGRAM_OUTDATED"


def test_it_is_remembered_without_a_network(services, server, make_services):  # noqa: F811
    server.publish(flasher=program(server, "99.0.0"))
    services.updates.check(Cancel())
    server.answer["feed.json.sig"] = cut
    assert blocked(make_services()) == "PROGRAM_OUTDATED"


@pytest.mark.parametrize("status, free", [("interrupted", True), ("writing", True), ("written", False), ("confirmed", False)])
def test_a_write_that_broke_off_can_be_completed(services, server, status, free):  # noqa: F811
    server.publish(flasher=program(server, "99.0.0"))
    services.updates.check(Cancel())
    d = services.device()
    services.state.set_device(d.key, model=d.definition.id, firmware="X 1", version="1", status=status)
    assert (blocked(services) == "") == free


@pytest.mark.parametrize("version, platform", [("0.0.1", None), ("99.0.0", "amiga")])
def test_an_older_program_or_one_for_other_computers_blocks_nothing(services, server, version, platform):  # noqa: F811
    server.publish(flasher=program(server, version, platform=platform))
    services.updates.check(Cancel())
    assert services.updates.required is None and blocked(services) == ""


def test_without_an_answer_everything_works(open_window, server, services):  # noqa: F811
    server.answer["feed.json.sig"] = cut
    d = open_window(services)
    d.connect(*d.usb.devices)
    assert d.wait(lambda: server.asked and d.w.updates.doing is Doing.NOTHING)
    assert d.w.pages.currentWidget() is d.w.home and d.can(OURS)
