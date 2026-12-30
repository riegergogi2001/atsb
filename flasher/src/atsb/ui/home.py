# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""First page: the header, and below it the firmware side of one box or the live side of all of them.

The connected stagebox is shown by itself. With several, or with none, the user picks one in the menu at the top. What the page says
about a model comes from its definition: nothing here knows a certain box."""
from __future__ import annotations

import sys
from contextlib import contextmanager

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.choices import versions_for
from ..packages.levels import KNOWN, PLANNED, PROVEN, SHORT, SIMULATED
from . import theme
from .firmware_panel import FirmwarePanel
from .front_view import FrontView
from .header import FIRMWARE, LIVE, Entry, Header, Heading
from .live_page import LivePage
from .one_click import OneClick, State
from .tiles import Face, TileGrid
from .update_notice import UpdateNotice
from .widgets import page_layout, scroll
from .write_lines import OTHER_BOX, Problem

TWINS = "duplicate serial number: disconnect one"


class HomePage(QWidget):
    mac_wanted = Signal()               # “This Mac” of the menu

    def __init__(self, services, one_click: OneClick):
        super().__init__()
        self.s, self.click = services, one_click
        self._scan = (None, None)           # last result of a scan: (devices, error)
        self._state = one_click.state       # shown on the page
        self._shown = None                  # what the page is about
        self._model: str | None = None      # id of the model to show while no stagebox is connected
        self._revisions: dict[str, str] = {}        # revision to look at, by model, while no stagebox is connected
        self._looked_at: str | None = None  # id of a model that was chosen although other stageboxes are connected
        self.device = None                  # the connected stagebox on the page, for the page with the details
        self.setFocusPolicy(Qt.ClickFocus)
        outer = page_layout(self)
        self.header = Header()
        outer.addWidget(self.header)
        self.notice = UpdateNotice()
        outer.addWidget(self.notice)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.front = FrontView()
        self.front.setMinimumHeight(66)             # less than elsewhere: in the smallest window the checks after a write and the table need the room
        held = QVBoxLayout()
        held.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4 + 2)
        held.addWidget(self.front)
        front = QWidget()
        front.setLayout(held)
        area, grid = scroll(spacing=0)
        self.connected = TileGrid()                 # several boxes, none of them chosen yet
        self.connected.opened.connect(self.pick)
        grid.addWidget(self.connected, 1)
        self.fronts = QStackedWidget()
        self.fronts.addWidget(front)
        self.fronts.addWidget(area)
        lay.addWidget(self.fronts, 1)
        self.choices = FirmwarePanel(services, one_click)
        lay.addWidget(self.choices)
        self.stack.addWidget(side)
        self.live = LivePage(services)
        self.stack.addWidget(self.live)
        self.header.switch.changed.connect(self._switched)
        self.live.changed.connect(self._live_heading)
        self.header.revisions.picked.connect(self._pick_revision)
        self.header.box.pressed.connect(self._live_heading)     # the list as it is now
        one_click.changed.connect(lambda: self.show_devices(*self._scan))
        self.show_devices(None, None)
        self.setFocus()

    def open_side(self, side: int) -> None:
        self.header.switch.open(side)

    def _switched(self, side: int) -> None:
        """A waiting click ends when its page is out of sight. A result stays until it is read."""
        if self.click.state in (State.ARMED, State.CHECKING):
            self.click.leave()
        self.stack.setCurrentIndex(side)
        self.show_devices(*self._scan)

    # -- which stagebox --------------------------------------------------------------------------

    def pick(self, key: str) -> None:
        """A connected stagebox of the menu."""
        self._leave_click()
        self._looked_at, self.s.selected_key = None, key
        self.show_devices(*self._scan)

    def pick_model(self, device_id: str) -> None:
        """A model of the menu: the connected unit of it, if there is exactly one, else the model itself."""
        self._leave_click()
        units = [d for d in self._scan[0] or () if d.definition and d.definition.id == device_id]
        if len(units) == 1:
            return self.pick(units[0].key)
        self.show_model(device_id)
        self._looked_at = device_id if self._scan[0] else None
        self.show_devices(*self._scan)

    def _pick_revision(self, revision_id: str) -> None:
        """Another revision of the model on the page, which is not connected."""
        self._leave_click()
        self._revisions[self.choices.model.id] = revision_id
        self.show_devices(*self._scan)

    def _revision(self, definition, device):
        """The revision that the page is about: that of the stagebox, also when it has just gone, else the one picked, else the first that can be written."""
        if device and device.revision and definition:
            self._revisions[definition.id] = device.revision.id
        if device or not definition:
            return device and device.revision
        wanted = self._revisions.get(definition.id)
        return next((r for r in definition.revisions if r.id == wanted), None) or next(iter((*definition.supported_revisions, *definition.revisions)), None)

    def _leave_click(self) -> None:
        if self.click.state is not State.IDLE:
            self.click.leave()

    def stay(self) -> None:
        """Files are about to be added: the page keeps its model, and every line its version."""
        self._model = self._model or (self.choices.model and self.choices.model.id)
        self.choices.hold_versions()

    def redraw(self) -> None:
        """The files changed, not the boxes."""
        self.show_devices(*self._scan)

    def show_model(self, device_id: str) -> None:
        """The model to show as long as no stagebox is connected."""
        self._model = device_id

    def _selected(self, devices):
        """The only connected stagebox, or the one the user picked. Never one of several by itself."""
        if not devices or len(devices) == 1:
            return devices[0] if devices else None
        chosen = [d for d in devices if d.key == self.s.selected_key]
        return chosen[0] if len(chosen) == 1 else None

    def _definition(self, one, devices):
        """Definition of the model on the page, or None. While a click is being dealt with, its own model stays, whatever is plugged
        in meanwhile. Several boxes: none before the user picks one."""
        boxes = self.s.registry.devices
        wanted = self.click.choice.device if self.click.state is not State.IDLE else self._looked_at
        if wanted:
            return next(d for d in boxes if d.id == wanted)
        if one:
            return one.definition
        if devices:
            return None
        enabled = [d for d in boxes if d.enabled]       # the first one of which a file is there: it can be written
        return next((d for d in boxes if d.id == self._model), None) or next((d for d in enabled if any(
            c.ready for versions in versions_for(self.s, d) for c in versions)), None) or min(        # else the best proven one
                enabled, key=lambda d: (PROVEN, SIMULATED, KNOWN).index(self.s.registry.level(d)), default=None)

    # -- state -----------------------------------------------------------------------------------

    @contextmanager
    def focus_guard(self):
        """While widgets are shown, hidden or switched, Qt may move the focus: never to the button that writes."""
        write = self.choices.bar.write
        write.reachable(False)
        try:
            yield
        finally:
            write.reachable(True)

    def showEvent(self, event) -> None:
        """The files may have changed while another page was open."""
        self.show_devices(*self._scan)
        super().showEvent(event)

    def show_devices(self, devices, error: ManagerError | None) -> None:
        """Result of a scan. `devices` is None before the first one."""
        with self.focus_guard():
            if self.click.state is not self._state:      # another button: the page itself takes the focus
                self._state = self.click.state
                self.setFocus()
            self._show(devices, error)

    def _show(self, devices, error: ManagerError | None) -> None:
        keys = {d.key for d in devices or ()}
        if keys != {d.key for d in self._scan[0] or ()}:
            self._looked_at = None                  # what was plugged in or out comes first
        self._scan = (devices, error)
        one = self._selected(devices)
        if one and not self._looked_at:
            self._model = one.definition.id if one.definition and one.definition.enabled else self._model   # stays when it is unplugged
        # What was written belongs to the box it was written to. Another one of the same model must not stand beside it.
        foreign = bool(one) and self.click.state is State.ENDED and self.click.wrote and one.key != self.click.box_key
        # Without a serial number nobody knows whether it is the same one again: the page says nothing about it, and it can be written.
        if foreign and (self.click.outcome.status == "ok" or not one.raw.serial):
            return self.click.leave()               # read or not: the user goes on with the next box. Draws the page again
        definition = self._definition(one, devices)
        self.device = device = one if one and one.definition is definition and not foreign else None
        page = device.key if device else definition and definition.id
        if self._shown != page:                     # the keyboard focus must not land on an action by itself
            self._shown = page
            self.setFocus()
        self.header.switch.buttons[LIVE].setEnabled(not self.click.writing)
        if definition or device:
            self.front.show_box(definition and self.s.registry.fronts.get(definition.id), definition.marketing_name if definition else device.name,
                                frozenset(("power",)) if device else frozenset())
        else:
            self.connected.show_faces(self._faces(devices or ()))
        self.fronts.setCurrentIndex(0 if definition or device else 1)
        # An unknown device has no definition: only the bar speaks, and nothing can be written.
        revision = self._revision(definition, device)
        self.choices.show_model(definition, device if definition else None, self._problem(devices, error, one, device, definition), revision)
        firmware_side = self.header.switch.current == FIRMWARE
        self.header.revisions.show_revisions(definition.revisions if definition and firmware_side and not self.click.writing else (), revision, bool(device))
        if firmware_side:
            self.header.show_heading(self._heading(devices, error, definition, device))
        else:
            self._live_heading()

    def _live_heading(self) -> None:
        if self.header.switch.current == LIVE:
            self.header.show_heading(self.live.heading())

    def _problem(self, devices, error, one, device, definition) -> Problem | None:
        """Why the box on the page cannot be written, if the page as a whole says it. What one firmware does not fit is said for
        that firmware."""
        if error:
            return Problem("", (error.what, error.next_steps), error.title)
        if device and device.problem and device.problem != "CONTROLLER_OUTDATED":
            e = ManagerError(device.problem)
            return Problem("", (e.what, e.next_steps), e.title)
        if definition and not definition.enabled:
            return None                             # whatever is connected: there is no firmware, and the bar says so
        if devices and not one:
            where = " at the top" if definition else ""         # else they stand on the page
            return Problem(f"Select a stagebox{where} first", tuple(f"{d.name}, serial {d.raw.serial or 'unknown'}" for d in devices[:4]))
        if devices and not device:
            return Problem(OTHER_BOX, (f"Connected: {one.name}. Select it at the top, or disconnect it.",))
        return None

    def _heading(self, devices, error, definition, device) -> Heading:
        if device:
            status = "warning" if device.problem else "ok"
            number = f", {self._number(device, devices)}" if len(devices) > 1 else ""       # which of them was chosen
            state = f"{'Writing' if self.click.writing else 'Connected'}{number}"
        elif error:
            status, state = "blocked", "USB error"
        elif definition and not definition.enabled:
            status, state = "neutral", SHORT[PLANNED]
        elif len(devices or ()) > 1:
            status, state = "warning", f"{len(devices)} connected"
        else:
            status, state = "neutral", "Not connected"
        title = device.name if device else definition.marketing_name if definition else "Select a stagebox"
        return Heading(title, status, state, self._entries(devices or (), definition, device))

    @staticmethod
    def _number(device, devices) -> str:
        """What tells two connected boxes apart. Empty if two have the same serial number: then neither can be picked."""
        return f"serial {device.raw.serial or 'unknown'}" if sum(d.key == device.key for d in devices) == 1 else ""

    def _faces(self, devices) -> list[Face]:
        numbers = [(d, self._number(d, devices)) for d in devices]
        return [Face(d.key, d.name, number or TWINS, "", "warning" if d.problem or not number else "ok",
                     d.definition and self.s.registry.fronts.get(d.definition.id), enabled=bool(number)) for d, number in numbers]

    def _entries(self, devices, definition, device) -> tuple[Entry, ...]:
        """The connected boxes, then every model, the ones without a firmware last, then the computer itself. A serial number that two boxes have picks neither."""
        if self.click.writing:
            return ()
        units = [Entry(d.name, self._number(d, devices) or TWINS, lambda k=d.key: self.pick(k), d is device, bool(self._number(d, devices)))
                 for d in devices]
        models = [Entry(d.marketing_name, "" if d.enabled else SHORT[PLANNED], lambda i=d.id: self.pick_model(i), d is definition and not device)
                  for d in sorted(self.s.registry.devices, key=lambda d: (not d.enabled, d.marketing_name)) if d not in [u.definition for u in devices]]
        mac = (Entry(), Entry("This Mac", "ATSB VSC", self.mac_wanted.emit)) if sys.platform == "darwin" else ()
        return (*units, *([Entry()] if units and models else []), *models, *mac)
