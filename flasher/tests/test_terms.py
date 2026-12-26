# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The disclaimer: one source, accepted once per text, and nothing is written without it. SIMULATED stageboxes."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from PySide6.QtWidgets import QLabel  # noqa: E402

from firmware_files import make  # noqa: E402
from atsb import cli  # noqa: E402
from atsb.core.errors import ManagerError  # noqa: E402
from atsb.core.terms import Terms, load_terms  # noqa: E402
from atsb.operations.base import Job, Outcome  # noqa: E402
from atsb.operations.firmware import InstallFirmware, RestoreFactory  # noqa: E402
from atsb.operations.services import TERMS  # noqa: E402
from atsb.platform.paths import SOURCE, disclaimer  # noqa: E402
from atsb.ui.terms_window import TermsWindow  # noqa: E402

DATE = "2026-12-25"          # changes together with TEXT
ALL = {"audio-safe", "keep-power"}
TEXT = (
    "ATSB is a hobby project. Use is at your own risk.",
    "Writing firmware can damage a stagebox and void its warranty. The firmware can fail, lose audio or produce very loud noise. Do not "
    "use it at live events or wherever equipment or people depend on it.",
    "To the extent permitted by law, the authors are not liable for damaged equipment, hearing damage, cancelled events or any other loss.",
    "ATSB is not made or approved by the manufacturers.")


@pytest.fixture
def fresh(services):
    """As on the first start."""
    services._accepted_now = False
    services.state.set_setting(TERMS, None)
    assert not services.terms_accepted
    return services


def test_the_page_of_the_repository_is_the_source(fresh):
    assert disclaimer() == SOURCE / "DISCLAIMER.md" and (fresh.terms.paragraphs, fresh.terms.date) == (TEXT, DATE)


def test_another_word_is_another_version(tmp_path):
    page = tmp_path / "DISCLAIMER.md"
    text = disclaimer().read_text("utf-8")
    page.write_text(text.replace("\nuse it at live events", " use it at live events").replace("In more detail", "More"), "utf-8")
    assert load_terms(page).version == Terms(TEXT, DATE).version, "line breaks and the rest of the page do not count"
    page.write_text(text.replace("hearing damage, ", ""), "utf-8")
    assert load_terms(page).version != Terms(TEXT, DATE).version
    page.write_text(text.replace(DATE, "2027-01-01"), "utf-8")
    assert load_terms(page).version != Terms(TEXT, DATE).version
    for broken in ("", "# Disclaimer", text.replace("<!-- end of the terms -->", "")):
        page.write_text(broken, "utf-8")
        with pytest.raises(ManagerError):
            load_terms(page)


@pytest.mark.parametrize("make_op", [InstallFirmware, lambda s: RestoreFactory(s, s.updater)])
def test_no_operation_writes_without_it(fresh, unit, factory_file, make_op):
    fresh.updater = factory_file[0]
    op = make_op(fresh)
    assert op.prepare().ready
    with pytest.raises(ManagerError) as e:
        op.run(Job(), ALL)
    assert e.value.code == "TERMS_NOT_ACCEPTED" and not unit.reports
    with pytest.raises(ManagerError):
        fresh.accept_terms("00000000")
    assert not fresh.terms_accepted
    fresh.accept_terms(fresh.terms.version)
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED


def test_a_changed_text_is_asked_again(fresh):
    fresh.accept_terms(fresh.terms.version)
    fresh._accepted_now = False
    assert fresh.terms_accepted
    fresh.terms = Terms((*TEXT, "One more."), DATE)
    assert not fresh.terms_accepted


def window(gui):
    return gui.w.findChild(TermsWindow)


def test_the_window_of_the_first_start(fresh, unit, open_window):  # noqa: F811
    gui = open_window(fresh)
    w = window(gui)
    assert f"Text of {DATE}." in "\n".join(x.text() for x in w.findChildren(QLabel))
    assert w and w.isVisible() and not w.go.isEnabled() and w.tick.isVisible()
    w._done()
    assert not fresh.terms_accepted
    w.reject()
    gui.idle()
    gui.connect(unit)
    gui.write("SoundGrid for SD8")
    assert not unit.reports and window(gui).isVisible(), "the click shows the text instead"
    window(gui).tick.setChecked(True)
    window(gui).go.click()
    gui.idle()
    assert fresh.terms_accepted and not unit.reports, "to accept is not to write"
    gui.write("SoundGrid for SD8")
    assert unit.restarted


def test_also_before_the_checks_page(fresh, tmp_path, open_window, unit):  # noqa: F811
    make(fresh, tmp_path, "Second", "0.1.0", device="behringer-sd8")
    gui = open_window(fresh)
    window(gui).reject()
    gui.idle()
    gui.connect(unit)
    gui.check("Second")
    assert window(gui).isVisible() and gui.w.pages.currentWidget() is gui.w.home


def test_help_shows_the_same_text(services, open_window):  # noqa: F811
    gui = open_window(services)
    assert not window(gui), "accepted once"
    gui.w.action("Shortcuts and disclaimer...").trigger()
    gui.idle()
    shown = [x.text() for x in window(gui).findChildren(QLabel)]
    assert all(p in shown for p in (*TEXT, "Arrows", "Space", "Esc")) and not window(gui).tick.isVisible()
    window(gui).go.click()


def test_only_one_window_at_a_time(fresh, open_window):  # noqa: F811
    gui = open_window(fresh)
    gui.w.open_terms()
    gui.w.open_terms()
    windows = [w for w in gui.w.findChildren(TermsWindow) if w.isVisible()]
    assert len(windows) == 1
    windows[0].reject()
    gui.idle()
    gui.w.open_terms()
    assert len([w for w in gui.w.findChildren(TermsWindow) if w.isVisible()]) == 1, "it can be opened again"


def test_command_line(fresh, unit, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "Services", lambda paths: fresh)
    base = ["--data-dir", str(tmp_path / "data")]
    assert cli.main([*base, "install-firmware", "--check-only"]) == 0
    assert cli.main([*base, "install-firmware", "--yes"]) == 1 and not unit.reports
    out = capsys.readouterr()
    assert TEXT[2] in out.out and f"--accept-terms {fresh.terms.version}" in out.err
    assert cli.main([*base, "install-firmware", "--yes", "--accept-terms", "12345678"]) == 1 and not unit.reports
    assert cli.main([*base, "install-firmware", "--yes", "--accept-terms", fresh.terms.version]) == 0 and unit.restarted
    assert "[written]" in capsys.readouterr().out
    fresh._accepted_now = False
    assert not fresh.terms_accepted, "a script accepts for its own run"
    assert cli.main([*base, "terms"]) == 0 and "not accepted on this computer" in capsys.readouterr().out
