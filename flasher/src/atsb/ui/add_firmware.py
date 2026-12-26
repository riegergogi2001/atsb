# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Page that takes a firmware file into the data folder. Nothing is written to a stagebox here.

A package, an image that the program knows and an official update are recognised by themselves. An image without a manifest
needs the words of the user, above all which stagebox it was made for: nothing in the image says so, so the page never
suggests one.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QGridLayout, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from ..core.errors import ManagerError
from ..operations.package_maker import make_package, recognise
from . import theme
from .drop_area import DropArea
from .info_button import Info, InfoButton
from .widgets import ActionBar, ListBox, Mark, button, content, label, page_head, page_layout, row, scroll

KINDS = ("A package: the .json file with its image in the same folder.", "An image recognised by ATSB Flasher, or one you built yourself.",
         "An official manufacturer update, unmodified.", "The file is checked and copied. Nothing is written to a stagebox.")
ASKED = "Select the stagebox this image was built for. An incorrect selection cannot be detected and can damage the stagebox."
WHICH_BOX = ("ATSB Flasher does not know this image. Say which stagebox it was made for. Two models can have the same FPGA, so a "
             "wrong answer is not noticed and can damage the stagebox.")
FIELDS = (("name", "Name", "Shown in the list, for example My firmware"), ("version", "Version", "Numbers and dots, for example 1.2.0"),
          ("purpose", "Purpose", "One line, for example: For Waves LV1"),
          ("note", "Limit", "Optional: an important note, shown before writing"))


class AddFirmwarePage(QWidget):
    closed = Signal()
    added = Signal(str, str)            # device id, empty for an official update; what was added

    def __init__(self, services):
        super().__init__()
        self.s = services
        self.file: Path | None = None
        outer = page_layout(self)
        outer.addWidget(page_head("Add firmware", InfoButton("which files are taken", lambda: Info(lines=KINDS))))
        body, lay = content()
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S4 + 2)
        outer.addWidget(body, 1)
        area, inner = scroll(spacing=theme.S4)
        lay.addWidget(area, 1)
        self.drop = DropArea(self._select)
        inner.addWidget(self.drop, 1)
        self.problem = label("", "blocked", selectable=True)
        self.problem.hide()
        inner.addWidget(self.problem)
        self.form = self._form()
        inner.addWidget(self.form)
        self._rest = QWidget()                      # keeps the form at the top
        self._rest.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        inner.addWidget(self._rest)
        self.bar = ActionBar()
        self.add = button("Add", self._make, "next")
        self.bar.add(button("Back", self.closed.emit), self.add)
        outer.addWidget(self.bar)

    def _form(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.S3)
        lay.addLayout(row(Mark("warning"), label(ASKED, wrap=False), InfoButton("this question", lambda: Info(lines=(WHICH_BOX,))), None))
        grid = QGridLayout()
        grid.setHorizontalSpacing(theme.S4)
        grid.setVerticalSpacing(theme.S2)
        grid.setColumnStretch(1, 1)
        self.box = ListBox()
        self.box.setPlaceholderText("Select the stagebox")
        for d in self.s.registry.devices:
            for r in d.supported_revisions:
                self.box.addItem(f"{d.marketing_name}, {r.name}", (d.id, r.id))
        self.box.currentIndexChanged.connect(self._update)
        rows = [("Stagebox", self.box)]
        self.fields = {}
        for key, name, example in FIELDS:
            self.fields[key] = QLineEdit(placeholderText=example)
            self.fields[key].setAcceptDrops(False)          # a dropped file is for the window
            self.fields[key].textChanged.connect(self._update)
            rows.append((name, self.fields[key]))
        for i, (name, field) in enumerate(rows):
            field.setAccessibleName(name)
            grid.addWidget(label(name, "key", wrap=False), i, 0, Qt.AlignVCenter)
            grid.addWidget(field, i, 1)
        lay.addLayout(grid)
        return w

    def open(self) -> None:
        """Start again: nothing of an earlier file stays."""
        self.file = None
        self._show_file("")
        self.box.setCurrentIndex(-1)
        for f in self.fields.values():
            f.clear()
        self.form.hide()
        self._say_problem(None)
        self._update()

    # -- file ------------------------------------------------------------------------------------

    def _select(self) -> None:
        images = {b.image_suffix for b in self.s.backends.values()}
        updates = {x for u in self.s.registry.originals.values() for x in u.files}
        every = " ".join(f"*{x}" for x in (".json", *sorted(images), *sorted(updates - images)))
        file, _ = QFileDialog.getOpenFileName(self, "Add firmware", "", f"Firmware ({every})")
        if file:
            self.take(Path(file))

    def take(self, file: Path) -> None:
        """A file that was selected or dropped. It is recognised here, or the form asks what it is."""
        self.open()
        self._show_file(file.name)
        self._guarded(lambda: self._take(file, {".json", *(b.image_suffix for b in self.s.backends.values())}))

    def _show_file(self, name: str) -> None:
        """`name`: empty while none is selected."""
        self.drop.show_file(name)
        self._rest.setVisible(bool(name))

    def _take(self, file: Path, packages: set[str]) -> None:
        """`packages`: the suffixes of manifests and images. A maker may use one of them for the official update too."""
        is_package = file.suffix.lower() in packages
        if is_package and (p := recognise(self.s, file)):
            return self.added.emit(p.device, f"Added: {p.shown_label}, SHA-256 {p.sha256[:8]}…")
        try:
            found = self.s.original.add(file)
        except ManagerError:
            if not is_package:
                raise
            self.file = file
            self.form.show()
            self.box.setFocus()
            return self._update()
        self.added.emit("", f"Added: {found.update.name} {found.version}")

    def _make(self) -> None:
        device, revision = self.box.currentData()
        words = {key: f.text().strip() for key, f in self.fields.items()}

        def make():
            p = make_package(self.s, self.file, device=device, revision=revision, **words)
            self.added.emit(p.device, f"Added: {p.shown_label}, SHA-256 {p.sha256[:8]}…")
        self._guarded(make)

    def _guarded(self, action) -> None:
        self._say_problem(None)
        try:
            action()
        except ManagerError as e:
            self._say_problem(e)
        except OSError as e:
            self._say_problem(ManagerError("PACKAGE_INVALID", what=f"The file could not be copied: {e.strerror}."))

    # -- state -----------------------------------------------------------------------------------

    def _say_problem(self, error: ManagerError | None) -> None:
        self.problem.setText(f"{error.what} {error.next_steps}" if error else "")
        self.problem.setVisible(bool(error))
        if error:
            self.bar.say(f"{error.title}. Nothing was added.", "blocked")

    def _update(self) -> None:
        complete = bool(self.file) and self.box.currentIndex() >= 0 and all(
            self.fields[k].text().strip() for k in ("name", "version", "purpose"))
        self.add.setVisible(bool(self.file))
        self.add.setEnabled(complete)
        self.bar.say("Select a file." if not self.file else "Ready." if complete else "Fill in stagebox, name, version and purpose.")
