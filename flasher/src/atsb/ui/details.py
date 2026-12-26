# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Details of a box: the blocks of the last write, the whole log, the identification, the packages and the data folder. Read only:
no way around the checks."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QPlainTextEdit, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..diagnostics import report
from ..operations.firmware import describe_record
from ..platform import paths as paths_mod
from ..platform import system
from . import theme
from .memory_map import MemoryMap
from .switch import Switch
from .widgets import ActionBar, Facts, button, content, label, mono_font, page_head, page_layout, row, scroll


def _tab() -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(theme.S2)
    return w, lay


class DetailsPage(QWidget):
    message = Signal(str)
    closed = Signal()

    def __init__(self, services, worker, log_file: Path):
        super().__init__()
        self.s, self.worker, self.log_file = services, worker, log_file
        outer = page_layout(self)
        self.switch, self.stack = Switch("Log", "Stagebox", "Packages", "Data"), QStackedWidget()
        self.switch.changed.connect(self.stack.setCurrentIndex)
        outer.addWidget(page_head("Details", right=self.switch))
        body, lay = content()
        lay.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, theme.S3)
        outer.addWidget(body, 1)
        lay.addWidget(self.stack, 1)
        self.bar = ActionBar()
        self.bar.add(button("Back", self.closed.emit))
        outer.addWidget(self.bar)

        w, col = _tab()
        self.map = MemoryMap(worker)
        col.addWidget(self.map)
        self.log = QPlainTextEdit(readOnly=True, lineWrapMode=QPlainTextEdit.NoWrap)
        self.log.setFont(mono_font())
        self.log.setAccessibleName("Log of this session")
        col.addWidget(self.log, 1)
        col.addLayout(row(button("Save report…", self.export), button("Copy report", self.copy),
                          button("Open logs folder", lambda: system.open_folder(services.paths.logs)), None))
        self.stack.addWidget(w)

        area, col = scroll(spacing=0)
        self.facts = Facts(key_width=140)
        self.facts.setContentsMargins(0, theme.S2, 0, 0)
        col.addWidget(self.facts)
        col.addStretch(1)
        self.stack.addWidget(area)

        w, col = _tab()
        self.packages = QTreeWidget()
        self.packages.setHeaderLabels(("Package", "Version", "Build", "SHA-256"))
        self.packages.setRootIsDecorated(False)
        self.packages.setUniformRowHeights(True)
        for c, width in enumerate((195, 65, 75)):
            self.packages.setColumnWidth(c, width)
        col.addWidget(self.packages, 1)
        col.addWidget(button("Check embedded files", self.check_files), 0, Qt.AlignLeft)
        self.stack.addWidget(w)

        w, col = _tab()
        col.addWidget(label(f"Firmware files, records, settings and logs: {services.paths.root}", "secondary", selectable=True))
        self.portable = button("Keep data next to the application", self._portable,
                               explain="Copies firmware files, logs and settings to a folder beside the program, "
                                       "for example on a USB stick.")
        col.addLayout(row(button("Open data folder", lambda: system.open_folder(services.paths.root)), self.portable, None))
        col.addStretch(1)
        self.stack.addWidget(w)
        self.switch.changed.connect(lambda _: self.refresh())
        self.show_device(None)

    def showEvent(self, event) -> None:
        self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        """The log goes on and packages come and go while the application is open."""
        self._load_log()
        self._show_packages()
        self.portable.setVisible(not self.s.paths.portable)

    def log_grew(self) -> None:
        if self.log.isVisible():
            self._load_log()

    def _show_packages(self) -> None:
        tree, registry = self.packages, self.s.registry
        tree.clear()
        for p in registry.firmware + registry.local_firmware()[0]:
            name = f"{p.name} (local)" if p.local else p.name
            tree.addTopLevelItem(QTreeWidgetItem([name, p.version, p.build.get("commit", ""), p.sha256]))

    def show_device(self, d) -> None:
        """Identification of the connected stagebox on the page, or None."""
        if not d:
            return self.facts.set([("Connection", ("secondary", "No stagebox detected"))])
        r = d.revision
        self.facts.set([
            ("USB identifiers", ("mono", f"{d.raw.vid:04X}:{d.raw.pid:04X}")),
            ("Product string", ("mono", d.raw.product or "(empty)")),
            ("Manufacturer string", ("mono", d.raw.manufacturer or "(empty)")), ("Serial", ("mono", d.raw.serial or "(none)")),
            ("Interface", ("mono", d.raw.path.decode("utf-8", "replace"))), ("Model", d.name),
            ("Revision", r.name if r else "Not recognised"),
            *([("FPGA", ("mono", f"{r.fpga}, IDCODE {r.fpga_idcode:#010x}"))] if r and r.fpga and r.fpga_idcode else []),
            ("Controller firmware", ("mono", d.controller_version or "Not reported")),
            ("Firmware", describe_record(self.s.state.device(d.key, d.definition and d.definition.id))),
            ("Programming", f"{d.definition.backend}, confirmed block by block" if d.definition else "None"),
            ("Support", "Supported" if d.supported else ("blocked", d.problem))])

    def check_files(self) -> None:
        self.worker.submit(self.s.registry.verify_index, lambda bad, e: self.message.emit(
            e.title if e else f"Damaged: {', '.join(bad)}" if bad else "All embedded files are intact."))

    def _load_log(self) -> None:
        try:
            text = self.log_file.read_text("utf-8", errors="replace")
        except OSError as e:
            text = str(e)
        if text != self.log.toPlainText():
            self.log.setPlainText(text)
            bar = self.log.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _report(self, then) -> None:
        self.worker.submit(lambda: report.render(report.collect(self.s, self.log_file)),
                           lambda text, e: self.message.emit(e.title) if e else then(text))

    def copy(self) -> None:
        def done(text):
            QGuiApplication.clipboard().setText(text)
            self.message.emit("Diagnostics copied to your clipboard.")
        self._report(done)

    def export(self) -> None:
        def done(text):
            f, _ = QFileDialog.getSaveFileName(self.window(), "Export diagnostic report", "ATSB-diagnostics.txt",
                                               "Text (*.txt)")
            if f:
                self._write(lambda: Path(f).write_text(text, "utf-8"), f"Report saved to {f}")
        self._report(done)

    def _write(self, action, done: str) -> None:
        try:
            action()
            self.message.emit(done)
        except OSError as e:
            self.message.emit(f"The file could not be written: {e.strerror or e}")

    def _portable(self) -> None:
        """Creates the portable folder. Existing data is copied, the original stays where it is."""
        import shutil
        target = paths_mod.executable_dir() / paths_mod.PORTABLE_DIR
        self._write(lambda: shutil.copytree(self.s.paths.root, target, dirs_exist_ok=False),
                    f"Data copied to {target}. It will be used after the next start.")
