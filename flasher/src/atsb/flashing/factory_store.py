# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The user's own copies of the official updates, so that each is selected only once.

They stay on this computer and are never part of the program. A copy is recognised by the payload hashes each time it is used,
like a file that was just selected."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.fsutil import write_bytes
from . import factory

log = logging.getLogger(__name__)


class OriginalFiles:
    def __init__(self, folder: Path, known: dict[str, factory.OfficialUpdate]):
        """`known`: the official updates of the registry, by id."""
        self._folder, self._known = folder, known

    def path(self, update_id: str) -> Path:
        """Where the copy is or will be."""
        return self._folder / f"{update_id}.official-update"        # .exe, .zip or an image: recognised by content

    def load(self, update_id: str) -> factory.FactoryFirmware:
        """Raise ManagerError if the copy is missing, damaged or changed."""
        return factory.load(self.path(update_id), [self._known[update_id]])

    def add(self, source: Path, update_id: str | None = None) -> factory.FactoryFirmware:
        """Check the selected file, keep a copy, and check the copy. A refused file leaves an earlier copy as it was.
        `update_id`: only this update is accepted. Without it, any that is known."""
        found = factory.load(source, [self._known[update_id]] if update_id else self._known.values())
        write_bytes(self.path(found.update.id), source.read_bytes())
        copy = self.load(found.update.id)
        log.info("official update %s %s copied", copy.update.id, copy.version)
        return copy
