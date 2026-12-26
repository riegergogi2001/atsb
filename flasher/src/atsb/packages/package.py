"""One package: a validated manifest and the image it pins. Hashes detect damage. They do not prove who made a file."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes


@dataclass(frozen=True)
class Package:
    """Manifest fields read as attributes; `data` is the manifest itself."""
    data: dict = field(repr=False)
    root: Path = field(repr=False)
    local: bool = False                    # added on this computer, not shipped with the program
    downloaded: bool = False               # from a signed feed (updates/): counts like one of the program, its file lies in the data folder

    def __getattr__(self, name):           # manifest fields read as attributes
        try:
            return self.__dict__["data"][name]
        except KeyError:
            raise AttributeError(name) from None

    @property
    def file(self) -> Path:
        return self.root / self.data["path"]

    @property
    def label(self) -> str:
        return f"{self.data['name']} {self.data['version']}"

    @property
    def shown_label(self) -> str:
        """Name for the user: a firmware added on this computer is always marked. The record keeps the plain label."""
        return f"{self.label} (local)" if self.local else self.label

    @property
    def targets(self) -> frozenset[tuple[str, str]]:
        """The (device id, revision id) pairs it was made for."""
        return frozenset((self.data["device"], r) for r in self.data["revisions"])

    def _damaged(self, detail: str) -> ManagerError:
        """A program made without images, as from the sources, has only the manifest: the image is missing until the user adds it, as
        a local package."""
        if self.downloaded:
            return ManagerError("DOWNLOAD_DAMAGED", detail)
        if not self.local and not self.file.exists():
            return ManagerError("IMAGE_MISSING", detail)
        if not self.local:
            return ManagerError("RESOURCE_CORRUPTED", detail)
        return ManagerError("LOCAL_PACKAGE_DAMAGED", detail, what=f"The file of {self.label} no longer matches its manifest.",
                            next_steps=f"Choose the file of {self.label} again, or make its package again.")

    def verify(self) -> None:
        """Integrity of the image. Called right before every use."""
        self.read()

    def read(self) -> bytes:
        """The verified image file. Read once, so what was checked is what is used."""
        try:
            data = self.file.read_bytes()
        except OSError as e:
            raise self._damaged(str(e)) from e
        if len(data) != self.data["size"] or sha256_bytes(data) != self.data["sha256"]:
            raise self._damaged(self.data["id"])
        return data
