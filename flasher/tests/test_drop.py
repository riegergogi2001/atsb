# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""A firmware file dropped on the window: taken like one that was selected, and never while a write runs. SIMULATED stageboxes."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402

from conftest import placeholder_bit  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402


@pytest.fixture
def gui(services, open_window):  # noqa: F811
    return open_window(services)


@pytest.fixture
def image(tmp_path):
    file = tmp_path / "top.bit"
    file.write_bytes(placeholder_bit(b"\x42\x43" * 128))
    return file


def drop(gui, *files):
    """Whether the window took it. The words of the drag stay alive until the end."""
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(f)) for f in files])
    enter = QDragEnterEvent(QPoint(50, 50), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    enter.ignore()
    gui.w.dragEnterEvent(enter)
    event = QDropEvent(QPointF(50, 50), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    event.ignore()
    gui.w.dropEvent(event)
    gui.idle()
    assert enter.isAccepted() == event.isAccepted()
    return event.isAccepted()


def test_an_unknown_image_opens_the_form(gui, image):
    page = gui.w.add_firmware
    assert drop(gui, image) and gui.w.pages.currentWidget() is page and page.form.isVisible() and "top.bit" in gui.text()
    assert page.box.currentIndex() == -1 and not page.add.isEnabled() and page.drop.property("hot") is False


def test_what_is_no_single_file_is_not_taken(gui, image, tmp_path):
    for files in ((), (tmp_path,), (image, image), (tmp_path / "missing.bit",)):
        assert not drop(gui, *files) and gui.w.pages.currentWidget() is gui.w.home


def test_nothing_is_taken_while_a_write_runs(gui, image):
    gui.connect(box := SimulatedStagebox())
    click = gui.w.one_click
    click.choice = gui.rows()["SoundGrid for SD8"].choice
    click._set(State.WRITING)
    assert not drop(gui, image) and gui.w.pages.currentWidget() is gui.w.home and click.writing
    click._set(State.IDLE)
    assert not box.reports


def test_a_waiting_click_ends(gui, image, usb):
    usb.devices.clear()
    gui.connect()
    gui.arm("SoundGrid for SD8")
    assert gui.w.one_click.state is State.ARMED
    assert drop(gui, image) and gui.w.one_click.state is not State.ARMED
