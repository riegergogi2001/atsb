"""Main window."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QMessageBox, QStackedWidget

from .. import APP_NAME, __version__
from ..core.errors import NOTHING_CHANGED, ManagerError
from ..diagnostics import log as logs
from ..operations.choices import Choice
from ..operations.services import Services
from ..platform import self_replace, system
from ..platform.paths import DataPaths, asset, licence
from . import theme
from .add_firmware import AddFirmwarePage
from .boxes_page import BoxesPage
from .details import DetailsPage
from .drop_area import dropped_file
from .focus_ring import FocusRing
from .guide_page import GuidePage
from .header import FIRMWARE, LIVE
from .home import HomePage
from .journal import Journal
from .mac_page import MacPage
from .move_window import move_offered
from .one_click import OneClick, State
from .operation import OperationPage
from .terms_window import TermsWindow
from .update_control import Doing, UpdateControl
from .updates_page import UpdatesPage
from .worker import Worker

log = logging.getLogger(__name__)
WIDTH, HEIGHT = 880, 528    # of the page in the first window, below the title
SIZE = "window_size"        # setting: how large the user left the window
DEVELOPER = "Rieger Gergő"
ABOUT = ("Firmware installation and monitoring for digital stageboxes.\n\nIndependent project, not affiliated with any manufacturer. "
         "For noncommercial use only, under the PolyForm Noncommercial License 1.0.0. Based on OpenStagebox. Uses Qt under the LGPL 3.0.")


def contributors(registry) -> str:
    """Everybody else named by a firmware of the program, each once. The only place of the window with names: a new firmware brings its own."""
    names = dict.fromkeys(name for p in registry.firmware for name in p.data.get("authors", ()))
    return "\n".join(name for name in names if name != DEVELOPER)


def notices() -> str:
    """The Required Notice lines. The licence asks that everybody who gets a copy gets them too."""
    return "\n".join(x for x in licence().read_text("utf-8").splitlines() if x.startswith("Required Notice:"))


class MainWindow(QMainWindow):
    def __init__(self, services: Services, log_file, poll=True):
        super().__init__()
        self.s = services
        self.worker = Worker()
        self.one_click = OneClick(services, self.worker)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setMinimumSize(720, 460)
        self.setWindowFlag(Qt.NoTitleBarBackgroundHint)     # on the Mac the title stands on the page itself, without a line
        self.setAcceptDrops(True)
        self._first_size = self._set_size()
        self.journal = Journal(services, self.worker, self.one_click)
        self.pages = QStackedWidget()
        self.pages.setFocusPolicy(Qt.ClickFocus)
        self.home = HomePage(services, self.one_click)
        self.live, self.details = self.home.live, DetailsPage(services, self.worker, log_file)
        self.operation = OperationPage(services, self.worker)
        self.boxes, self.add_firmware = BoxesPage(services), AddFirmwarePage(services)
        self.manual, self.mac = GuidePage("User guide", "user-guide.md"), MacPage(services.registry.root)
        self.way_back = GuidePage("Original firmware", "original-firmware.md",
                                  [("Open behringer.com", lambda: QDesktopServices.openUrl(QUrl("https://www.behringer.com/")))])
        self.updates = UpdateControl(services, self._writes)
        self.news = UpdatesPage(services, self.updates)
        for p in (self.home, self.operation, self.boxes, self.add_firmware, self.details, self.manual, self.way_back, self.news, self.mac):
            self.pages.addWidget(p)
        self.setCentralWidget(self.pages)
        self.ring = FocusRing(self)
        self._busy = self._menus()

        self.home.choices.review.connect(self.open_operation)
        self.home.choices.terms_needed.connect(self.open_terms)
        self.boxes.closed.connect(self.open_home)
        self.add_firmware.closed.connect(self.open_home)
        self.details.closed.connect(self.open_home)
        self.manual.closed.connect(self.open_home)
        self.way_back.closed.connect(self.open_home)
        self.news.closed.connect(self.open_home)
        self.mac.closed.connect(self.open_home)
        self.home.mac_wanted.connect(self.open_mac)
        self.home.notice.opened.connect(self.open_updates)
        self.updates.changed.connect(self._updates_changed)
        self.updates.prepared.connect(self._replace_program)
        self.home.choices.update_wanted.connect(self.open_updates)
        self._told_to_update = False                # the page opened by itself since the start
        self.updates.adopting.connect(self.home.stay)
        self.updates.adopted.connect(self._firmware_downloaded)
        self.add_firmware.added.connect(self._firmware_added)
        self.one_click.started.connect(self.operation_started)
        self.one_click.ended.connect(self.operation_ended)
        self.one_click.changed.connect(self._click_changed)
        self.pages.currentChanged.connect(self._page_changed)
        self.operation.finished.connect(self.open_home)
        self.operation.asked.connect(lambda c: self.journal.say(f"write requested after the checks: {c.label}"))
        self.operation.written.connect(self._written)
        self.details.message.connect(self.tell)
        self.journal.added.connect(lambda _: self.details.log_grew())
        QShortcut(QKeySequence("Esc"), self, self._escape)
        QApplication.instance().applicationStateChanged.connect(self._application_state)
        self._timer = QTimer(self, interval=2500)
        self._timer.timeout.connect(self._poll)
        if poll:
            self._timer.start()
        self.home.setFocus()                        # not on the first button
        self.refresh()
        self.updates.changed.emit()
        self.updates.check_quietly()
        if not services.terms_accepted:
            QTimer.singleShot(0, self.open_terms)

    def _set_size(self):
        """As the user left it, never larger than this screen."""
        screen, size = QApplication.primaryScreen(), self.s.state.setting(SIZE)
        if not (isinstance(size, list) and len(size) == 2 and all(type(x) is int and x > 0 for x in size)):
            size = [WIDTH, HEIGHT]
        room = screen.availableGeometry() if screen else None
        self.resize(*((min(size[0], room.width() - 80), min(size[1], room.height() - 60)) if room else size))
        return self.size()

    def _menus(self) -> list[QAction]:
        """Secondary commands. Returns those that must wait while an operation runs."""
        bar = self.menuBar()

        def add(menu, text, slot, keys=None):
            a = menu.addAction(text)
            if slot != self.refresh:                # a command that opens something else ends a waiting click first
                a.triggered.connect(lambda: self.one_click.disarm())
            a.triggered.connect(lambda: slot())
            a.setMenuRole(QAction.NoRole)          # macOS must not move them into its application menu
            if keys:
                a.setShortcut(QKeySequence(keys))
            return a
        file = bar.addMenu("&File")
        busy = [add(file, "Add firmware...", self.open_add_firmware, QKeySequence.Open),
                add(file, "Save diagnostic report...", lambda: self._in_details(self.details.export), "Ctrl+S"),
                add(file, "Open data folder", lambda: system.open_folder(self.s.paths.root))]
        file.addSeparator()
        quit_ = add(file, "Quit", self.close, QKeySequence.Quit)
        quit_.setMenuRole(QAction.QuitRole)
        device = bar.addMenu("&Device")
        busy += [add(device, "Scan again", self.refresh, "F5"),
                 add(device, "Firmware", self.open_firmware, "Ctrl+1"),
                 add(device, "Live", self.open_live, "Ctrl+2")]
        tools = bar.addMenu("&Tools")
        busy += [add(tools, "Details and log...", self.open_details, "Ctrl+D"),
                 add(tools, "Check embedded files", lambda: self._in_details(self.details.check_files))]
        help_ = bar.addMenu("&Help")
        busy += [add(help_, "User guide", self.open_manual, QKeySequence.HelpContents),
                 add(help_, "Original firmware", lambda: self.pages.setCurrentWidget(self.way_back)),
                 add(help_, "Supported stageboxes", self.open_boxes),
                 add(help_, "Shortcuts and disclaimer...", self.open_terms)]
        if self.updates.u.enabled:
            busy.append(add(help_, "Check for updates...", self.check_for_updates))
        about = add(help_, f"About {APP_NAME}", self._about)
        about.setMenuRole(QAction.AboutRole)
        return busy

    def action(self, text: str) -> QAction:
        return next(a for m in self.menuBar().findChildren(QMenu) for a in m.actions() if a.text() == text)

    def _about(self) -> None:
        QMessageBox.about(self, APP_NAME, f"{APP_NAME} {__version__}\n\nDeveloped by {DEVELOPER}\n\n{ABOUT}\n\n"
                          f"Includes work by\n{contributors(self.s.registry)}\n\n{notices()}")

    def operation_started(self) -> None:
        """Nothing else can start, and the window cannot be left, until the operation ends."""
        for a in self._busy:
            a.setEnabled(False)
        self.home.notice.setEnabled(False)
        self.updates.write_first()

    def operation_ended(self) -> None:
        for a in self._busy:
            a.setEnabled(True)
        self.home.notice.setEnabled(True)

    def _click_changed(self) -> None:
        if self.one_click.state is State.ENDED and self.one_click.wrote:
            self.details.map.ended(self.one_click.outcome[0] == "ok")
        self._updates_after_writes()

    def _written(self, choice: Choice, error: ManagerError | None) -> None:
        if not error or error.modified != NOTHING_CHANGED:      # else the map still shows the write before
            self.details.map.ended(error is None)
        self.journal.write_ended(choice, error)

    # -- state -----------------------------------------------------------------------------------

    def _poll(self) -> None:
        """Keeps the home page current. Never while an operation page is open or work is queued, nor while another program
        writes: whether a stagebox minds being listed during a write is not known."""
        if self.worker.idle and self.pages.currentWidget() is not self.operation and not self.s.written_elsewhere():
            self.refresh()

    @property
    def running(self) -> bool:
        """An operation is running, on its own page or after one click."""
        return self.operation.running or self.one_click.writing

    def _writes(self) -> bool:
        """A write runs, waits or is checked, here or in another program: updates have to wait."""
        return self.running or self.operation.busy or self.one_click.state in (State.CHECKING, State.ARMED) or self.s.written_elsewhere()

    def _updates_after_writes(self) -> None:
        self.updates.write_first() if self._writes() else self.updates.free_again()

    def refresh(self) -> None:
        if self.running:
            return
        self.worker.submit(self.s.scan, self._devices)

    def _devices(self, devices, error) -> None:
        if devices is not None and self.s.selected_key not in {d.key for d in devices}:
            self.s.selected_key = None              # unplugged: it is picked again when it comes back
        self.journal.boxes_seen(devices)
        self.one_click.devices_seen(devices)
        self.home.show_devices(devices, error)
        self.updates.free_again()

    # -- navigation ------------------------------------------------------------------------------

    def open_home(self) -> None:
        with self.home.focus_guard():
            self.pages.setCurrentWidget(self.home)
            self.home.setFocus()                    # not back to the button the page was closed from
        self.refresh()

    def open_manual(self) -> None:
        self.pages.setCurrentWidget(self.manual)

    def _page_changed(self, _) -> None:
        """A waiting click ends with the page. A result stays until it is read, or until another firmware is dealt with."""
        if self.one_click.state in (State.ARMED, State.CHECKING) or self.pages.currentWidget() is self.operation:
            self.one_click.leave()
        if self.pages.currentWidget() is not self.home:         # which takes the focus itself; not the first control of a page
            self.pages.setFocus()

    def open_firmware(self) -> None:
        self.open_home()
        self.home.open_side(FIRMWARE)

    def open_live(self) -> None:
        """The network is in use from the moment this side is visible until it is hidden."""
        self.open_home()
        self.home.open_side(LIVE)

    def open_details(self) -> None:
        self.details.show_device(self.home.device)
        self.pages.setCurrentWidget(self.details)

    def open_terms(self) -> None:
        """One window: the start, a write and the menu can all ask for it."""
        if any(w.isVisible() for w in self.findChildren(TermsWindow)):
            return
        window = TermsWindow(self, self.s)
        window.finished.connect(lambda _: self.home.setFocus())
        window.open()

    def open_operation(self, choice: Choice) -> None:
        self.pages.setCurrentWidget(self.operation)
        self.operation.open(choice)
        self.updates.write_first()

    def open_updates(self) -> None:
        self.news.open()
        self.pages.setCurrentWidget(self.news)

    def _updates_changed(self) -> None:
        """Show what is new. Once after the start the page opens by itself if this program has to be updated, never over another page."""
        required = bool(self.updates.u.required)
        self.home.notice.show_found(self.updates.found, required)
        if required and not self._told_to_update and self.updates.doing is Doing.NOTHING and self.updates.checked and not self._writes():
            self._told_to_update = True
            self.home.redraw()
            if self.pages.currentWidget() is self.home:
                self.open_updates()

    def _replace_program(self, prepared: self_replace.Prepared) -> None:
        """End this program, so that the new one takes its place and opens. Never while a stagebox is written."""
        if self._writes():
            return                                  # the button is still there
        self_replace.swap_after(os.getpid(), prepared)
        self.close()

    def check_for_updates(self) -> None:
        self.open_updates()
        self.updates.check()

    def _firmware_downloaded(self, count: int) -> None:
        self.journal.say(f"firmware versions downloaded: {count}")
        self.home.redraw()

    def open_mac(self) -> None:
        self.pages.setCurrentWidget(self.mac)

    def open_boxes(self) -> None:
        self.pages.setCurrentWidget(self.boxes)

    def open_add_firmware(self) -> None:
        self.add_firmware.open()
        self.pages.setCurrentWidget(self.add_firmware)

    def _firmware_added(self, device_id: str, text: str) -> None:
        if device_id:
            self.home.show_model(device_id)
        self.open_home()
        self.tell(text)

    def _escape(self) -> None:
        if self.pages.currentWidget() is self.operation:
            self.operation.leave()
        elif self.pages.currentWidget() is not self.home:
            self.open_home()
        elif self.home.header.switch.current != LIVE:
            self.one_click.leave()
        elif not self.live.back():
            self.home.open_side(FIRMWARE)

    def tell(self, text: str) -> None:
        """An answer of the page with the details, there and in the log."""
        self.details.bar.say(text)
        self.journal.say(text)

    def _in_details(self, command) -> None:
        """Its answer is on that page."""
        self.open_details()
        command()

    # -- a file dropped on the window --------------------------------------------------------------

    def _droppable(self, event) -> Path | None:
        """The file, on every page, but never while a write runs or a question is open."""
        return None if self.running or QApplication.activeModalWidget() else dropped_file(event.mimeData())

    def dragEnterEvent(self, event) -> None:
        if self._droppable(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.add_firmware.drop.set_hot(True)

    def dragLeaveEvent(self, event) -> None:
        self.add_firmware.drop.set_hot(False)

    def dropEvent(self, event) -> None:
        """Like File > Add firmware. Nothing is written to a box."""
        self.add_firmware.drop.set_hot(False)
        if file := self._droppable(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.one_click.disarm()
            self.open_add_firmware()
            self.add_firmware.take(file)

    def _application_state(self, state) -> None:
        if state in (Qt.ApplicationHidden, Qt.ApplicationSuspended):
            self.one_click.disarm()

    def event(self, event) -> bool:
        """A waiting click ends when its page is out of sight: a dialog in front, or the window hidden or minimised."""
        if event.type() in (QEvent.WindowBlocked, QEvent.Hide) or \
                event.type() == QEvent.WindowStateChange and self.isMinimized():
            self.one_click.disarm()
        return super().event(event)

    def closeEvent(self, event) -> None:
        if self.running:
            event.ignore()
            self.tell("The window cannot be closed while an operation is running. Closing now could leave the stagebox "
                      "without a working firmware.")
            return
        self._timer.stop()
        self.one_click.leave()
        self.live.stop()
        self.updates.close()
        self.worker.stop()
        event.accept()
        if self.size() != self._first_size and not (self.isMaximized() or self.isFullScreen()):
            try:
                self.s.state.set_setting(SIZE, [self.width(), self.height()])
            except OSError as e:
                log.warning("window size not kept: %s", e)


def create_app() -> QApplication:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    font = QFont(theme.FONT_FAMILY) if theme.FONT_FAMILY else QApplication.font()
    font.setPixelSize(theme.FONT)
    app.setFont(theme.tabular(font))
    app.setWindowIcon(QIcon(str(asset("icon.png"))))
    theme.follow_system(app)
    return app


def run_gui(data_dir: str | None) -> int:
    app = create_app()
    log_file = None
    try:
        paths = DataPaths.locate(data_dir)
        log_file = logs.start(paths.logs)
        services = Services(paths)
    except (ManagerError, OSError) as e:
        text = f"{e.what}\n\n{e.next_steps}" if isinstance(e, ManagerError) else \
            f"The data folder cannot be written.\n\n{e}"
        logging.exception("start-up failed")
        QMessageBox.critical(None, APP_NAME, text)
        return 1

    def crash(kind, value, trace):
        log.critical("unhandled error", exc_info=(kind, value, trace))
    sys.excepthook = crash
    if move_offered(services):
        return 0
    window = MainWindow(services, log_file)
    window.show()
    return app.exec()
