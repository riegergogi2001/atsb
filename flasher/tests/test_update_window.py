# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Updates in the window: when it asks, what it says, and that a write always comes first. SIMULATED stagebox and server."""
import socket
import threading

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from atsb.operations.services import TERMS  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402
from atsb.ui.update_control import QUIET, Doing  # noqa: E402
from atsb.updates.fetch import Cancel  # noqa: E402
from simulated_updates import cut, headers, manifest, new, program, server  # noqa: E402, F401 - two are fixtures

NAME = "SoundGrid"


def settled(gui):
    assert gui.wait(lambda: gui.w.updates.doing is Doing.NOTHING)
    gui.idle()


@pytest.fixture
def gui(open_window, server, services, new):  # noqa: F811
    """The window after its quiet check, with one new version of the SD8 firmware on the server."""
    server.publish(new, flasher=program(server, "99.0.0"))
    d = open_window(services)
    settled(d)
    return d


@pytest.fixture
def held(server):  # noqa: F811
    """Lets the server answer a name only later: held(name) returns two events, reached and release."""
    releases = []

    def hold(name, status=404):
        reached, release = threading.Event(), threading.Event()
        releases.append(release)

        def answer(h):
            reached.set()
            release.wait(20)
            headers(h, 0, status)
        server.answer[name] = answer
        return reached, release
    yield hold
    for r in releases:
        r.set()


def menu(gui):
    return {a.text(): a for m in gui.w.menuBar().actions() for a in m.menu().actions()}


def row(gui):
    return next(r for name, r in gui.rows().items() if name.startswith(NAME))


def test_without_an_address_there_is_nothing_to_see(open_window, services, monkeypatch):  # noqa: F811
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("contacted"))
    d = open_window(services)
    assert not [t for t in menu(d) if "update" in t.lower()] and not d.w.home.notice.isVisible()
    assert d.w.updates.doing is Doing.NOTHING


def test_a_calm_notice_and_the_page(gui):
    assert "Updates available: ATSB Flasher 99.0.0" in gui.text() and gui.w.pages.currentWidget() is gui.w.home
    gui.shot("updates-notice")
    gui.click("Show the updates")
    assert gui.w.news.isVisible() and "2.0.0" in gui.text() and "Two things are new." in gui.behind()
    gui.shot("updates-page")


def test_later_hides_it_until_the_next_start(gui):
    gui.click("Hide this notice until the next start")
    gui.w.updates.changed.emit()
    assert not gui.w.home.notice.isVisible() and gui.w.updates.found


def test_new_firmware_moves_nothing(gui, new):  # noqa: F811
    r = row(gui)
    before = r.choice.label, gui.bar.write.accessibleName(), gui.w.home.choices._chosen.copy()
    gui.w.open_updates()
    gui.click("Download firmware")
    settled(gui)
    assert "1 firmware version added" in gui.text()
    gui.click("Back")
    assert before == (row(gui).choice.label, gui.bar.write.accessibleName(), gui.w.home.choices._chosen)
    versions = row(gui).open_versions()
    assert [a.text().split()[0] for a in versions.actions()][:2] == ["2.0.0", "1.1.1"]
    versions.actions()[0].trigger()
    versions.close()
    gui.idle()
    assert "2.0.0" in gui.bar.write.accessibleName()


def test_a_new_version_without_a_box(gui, usb):
    gui.connect()
    shown = row(gui).choice.version
    gui.w.updates.download_firmware()
    settled(gui)
    gui.connect(*usb.devices)
    assert row(gui).choice.version == shown


def test_the_program_is_downloaded_and_shown(gui, monkeypatch):
    shown = []
    monkeypatch.setattr("atsb.ui.updates_page.system.reveal", shown.append)
    gui.w.open_updates()
    gui.click("Download: ATSB Flasher 99.0.0")
    settled(gui)
    gui.w.news.program_button.click()
    assert [p.name for p in shown] == ["ATSB-Flasher-99.0.0.zip"] and shown[0].is_file()


def test_a_quiet_failure_says_nothing(open_window, server, services):  # noqa: F811
    server.answer["feed.json.sig"] = cut
    d = open_window(services)
    settled(d)
    assert server.asked and not d.w.home.notice.isVisible() and "update" not in d.text().lower()
    menu(d)["Check for updates..."].trigger()
    settled(d)
    assert "The update server cannot be reached" in d.text() and "Check the internet connection" in d.text()


def test_nobody_is_asked_before_the_disclaimer_was_accepted(open_window, server, services, new):  # noqa: F811
    server.publish(new)
    services._accepted_now = False
    services.state.set_setting(TERMS, None)
    d = open_window(services)
    d.connect(*d.usb.devices)
    assert not server.asked
    services.accept_terms(services.terms.version)
    d.connect(*d.usb.devices)                           # the next scan
    settled(d)
    assert server.asked and d.w.updates.found.firmware


def test_nothing_new(open_window, server, services):  # noqa: F811
    server.publish()
    services.state.set_setting(QUIET, False)
    d = open_window(services)
    assert not server.asked, "switched off"
    menu(d)["Check for updates..."].trigger()
    settled(d)
    assert "No updates available" in d.text() and server.asked


def test_the_switch(gui):
    gui.w.open_updates()
    assert gui.w.news.quiet.isChecked()
    gui.w.news.quiet.click()
    assert gui.w.s.state.setting(QUIET) is False


def test_cancel(gui, held, new):  # noqa: F811
    reached, _ = held(new[0]["path"])
    gui.w.open_updates()
    gui.click("Download firmware")
    assert reached.wait(5)
    gui.shot("updates-download")
    gui.click("Cancel")
    assert gui.w.updates.doing is Doing.NOTHING and "cannot" not in gui.text() and gui.w.updates.found.firmware


# -- a write comes first ---------------------------------------------------------------------------

def test_no_check_while_a_click_waits_or_a_write_is_checked(gui, server, monkeypatch, usb):  # noqa: F811
    units = list(usb.devices)
    gui.wait(ms=30)
    usb.devices.clear()
    gui.arm(row(gui).choice.name)
    assert gui.w.one_click.state is State.ARMED
    asked = len(server.asked)
    gui.w.updates.check()
    gui.w.updates.download_firmware()
    assert gui.w.updates.doing is Doing.NOTHING and len(server.asked) == asked
    assert gui.w.updates.error.code == "OPERATION_IN_PROGRESS"
    gui.w.one_click.leave()
    usb.devices[:] = units
    gui.idle()


def test_a_write_stops_the_download_and_the_list_stays(gui, held, new, monkeypatch):  # noqa: F811
    reached, release = held(new[0]["path"])
    gui.w.updates.download_firmware()
    assert reached.wait(5)
    busy, before = [True], list(gui.w.s.registry.firmware)
    monkeypatch.setattr(gui.w.updates, "_busy", lambda: busy[0])
    gui.w.operation_started()
    assert gui.w.updates.doing is Doing.NOTHING and not gui.w.home.notice.isEnabled()
    assert not menu(gui)["Check for updates..."].isEnabled()
    release.set()
    gui.wait(ms=60)
    assert gui.w.s.registry.firmware == before
    gui.w.operation_ended()
    busy[0] = False
    gui.w.updates.free_again()
    assert gui.w.updates.found.firmware and gui.w.home.notice.isEnabled()


def test_a_download_that_ends_during_a_write_joins_after_it(gui, monkeypatch):
    before = list(gui.w.s.registry.firmware)
    busy = [False]
    monkeypatch.setattr(gui.w.updates, "_busy", lambda: busy[0])
    gui.w.updates.u.download_firmware(Cancel())
    gui.w.updates.doing, gui.w.updates._cancel = Doing.FIRMWARE, (ticket := Cancel())
    busy[0] = True
    gui.w.updates._finished(ticket, 1, None)
    assert gui.w.s.registry.firmware == before
    busy[0] = False
    gui.connect(*gui.usb.devices)                       # the next scan
    assert len(gui.w.s.registry.firmware) == len(before) + 1


def test_a_quiet_check_that_a_write_stopped_is_made_later(open_window, server, services, new, held, monkeypatch):  # noqa: F811
    server.publish(new)
    reached, _ = held("feed.json.sig")
    d = open_window(services)
    assert reached.wait(5)
    d.w.updates.write_first()
    assert d.w.updates.doing is Doing.NOTHING and not d.w.updates.error
    server.answer.clear()
    d.connect(*d.usb.devices)
    settled(d)
    assert d.w.updates.found.firmware


def test_a_whole_write_with_updates_waiting(gui, unit):
    """The real way: click, write, end. Nothing is asked and nothing is added meanwhile."""
    name = row(gui).choice.name
    version, asked = row(gui).choice.version, len(gui.w.updates.u._packages())
    gui.write(name)
    assert gui.w.one_click.state is State.ENDED and unit.restarted and asked == 1
    assert row(gui).choice.version == version


def test_closing_does_not_wait_for_the_server(open_window, server, services, held):  # noqa: F811
    reached, _ = held("feed.json.sig")
    d = open_window(services)
    assert reached.wait(5) and d.w.close()
    assert not d.w.updates._cancel


def test_one_new_firmware_in_words(open_window, server, services, resources):  # noqa: F811
    server.publish(manifest(resources), manifest(resources, "2.1.0", b"\x99\x11" * 128), manifest(resources, "2.2.0", b"\x98\x12" * 128))
    d = open_window(services)
    settled(d)
    assert "2.0.0" in d.text() and "and 1 more" in d.text()
