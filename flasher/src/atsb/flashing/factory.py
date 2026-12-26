"""Original firmware of a box, read from the official update the user selects.

Nothing from a manufacturer is embedded: only the SHA-256 of the official payloads is known (boxes/originals/<id>.json). A file
is accepted when every payload matches, so a modified or unknown update is refused.
"""
from __future__ import annotations

import io
import lzma
import struct
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes
from .backends.s32_image import contents
from .base import Image

MAX_FILE = 64 << 20


@dataclass(frozen=True)
class OfficialUpdate:
    """One official update as boxes/originals/<id>.json describes it. One update may serve several boxes."""
    id: str
    name: str                   # on the card
    purpose: str
    manufacturer: str
    title: str                  # what the user looks for on the website of the manufacturer
    files: tuple[str, ...]      # suffixes of the files to select
    # {"fpga", and "controller" if there is one: {size, symbol}}. `symbol`: where it starts, by the symbol table of a Windows
    # updater. Without one, the file itself is the payload.
    payloads: dict
    releases: tuple[dict, ...]  # {version, sha256 of each payload, controller_version if there is a controller}
    targets: frozenset[tuple[str, str]]     # the (device id, revision id) pairs whose definitions name this update

    @property
    def version(self) -> str:
        return self.releases[-1]["version"]

    @property
    def hashes(self) -> set[str]:
        """SHA-256 of everything that belongs to the manufacturer."""
        return {h for r in self.releases for h in r["sha256"].values()}

    @property
    def how_to_get(self) -> str:
        return (f"Download “{self.title}” from the website of {self.manufacturer}, then select it "
                f"({' or '.join(self.files)}).")

    def label(self, version: str) -> str:
        """Name of the original firmware in the local record."""
        return f"{self.manufacturer} {version} (factory)"

    def cut(self, data: bytes) -> dict[str, bytes]:
        """The payloads of an update file. Raise LookupError, ValueError or struct.error if it is built in another way."""
        symbols = _coff_symbols(data) if any("symbol" in x for x in self.payloads.values()) else {}
        parts = {}
        for part, spec in self.payloads.items():
            start = symbols[spec["symbol"]] if "symbol" in spec else None
            parts[part] = data if start is None else data[start:start + spec["size"]]
        return parts

    @classmethod
    def from_dict(cls, id: str, d: dict, targets: frozenset[tuple[str, str]]) -> "OfficialUpdate":
        if "fpga" not in d["payloads"] or not d["releases"] or any(r["sha256"].keys() != d["payloads"].keys()
                                                                  for r in d["releases"]):
            raise ValueError(f"{id}: every release needs the SHA-256 of every payload")
        return cls(id, d["name"], d["purpose"], d["manufacturer"], d["title"], tuple(d["files"]), d["payloads"],
                   tuple(d["releases"]), targets)


@dataclass(frozen=True)
class FactoryFirmware:
    update: OfficialUpdate
    version: str
    controller_version: str     # empty: the update has no controller part
    image: Image                # exactly as sent by the official updater


def _coff_symbols(pe: bytes) -> dict[str, int]:
    """{symbol: file offset} from the COFF symbol table left in the official updater."""
    off = struct.unpack_from("<I", pe, 0x3C)[0]
    if pe[off:off + 4] != b"PE\0\0":
        raise ValueError("not a Windows program")
    nsec = struct.unpack_from("<H", pe, off + 6)[0]
    symptr, nsym = struct.unpack_from("<II", pe, off + 12)
    sec = off + 24 + struct.unpack_from("<H", pe, off + 20)[0]
    raw_ptr = [struct.unpack_from("<I", pe, sec + 40 * i + 20)[0] for i in range(nsec)]
    if not symptr:
        raise ValueError("no symbol table")
    strtab, out, i = symptr + 18 * nsym, {}, 0
    while i < nsym:
        e = symptr + 18 * i
        raw = pe[e:e + 8]
        if raw[:4] == b"\0\0\0\0":
            so = strtab + struct.unpack_from("<I", raw, 4)[0]
            raw = pe[so:pe.index(b"\0", so)]
        value, secnum, _t, _c, naux = struct.unpack_from("<IhHBB", pe, e + 8)
        if 1 <= secnum <= nsec:
            out[raw.rstrip(b"\0").decode("latin1")] = raw_ptr[secnum - 1] + value
        i += 1 + naux
    return out


def _read(path: Path) -> bytes:
    if path.stat().st_size > MAX_FILE:
        raise ValueError("file too large")
    return path.read_bytes()


def _candidates(data: bytes):
    """The file itself, or the files inside if it is an archive."""
    if data[:2] != b"PK":
        yield data
        return
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for i in z.infolist():
            if not i.is_dir() and not i.filename.startswith("__MACOSX") and i.file_size <= MAX_FILE:
                try:
                    inner = z.read(i)
                except (zlib.error, lzma.LZMAError, EOFError) as e:         # damaged in a way that zipfile does not name itself
                    raise zipfile.BadZipFile(f"damaged archive: {type(e).__name__}") from e
                yield inner


def holds_manufacturer_content(data: bytes, updates: Iterable[OfficialUpdate]) -> bool:
    """A file is an official update, a part of one, or an archive with one: opened as `load` opens what the user selects. One known part
    is enough. For the build, which must never pack any of it."""
    updates = tuple(updates)
    known = {h for u in updates for h in u.hashes}
    if sha256_bytes(data) in known:
        return True
    try:
        for inner in (x for file in _candidates(data) for x in (file, *contents(file))):       # also what an S32 image holds
            for update in updates:
                try:
                    if any(sha256_bytes(x) in known for x in (inner, *update.cut(inner).values())):
                        return True
                except (LookupError, ValueError, struct.error):     # built in another way: only the file itself counts
                    if sha256_bytes(inner) in known:
                        return True
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):         # no archive after all
        pass
    return False


def load(path: Path, updates: Iterable[OfficialUpdate]) -> FactoryFirmware:
    """Read an official update and find out which of `updates` it is. Raise ManagerError if it is none of them."""
    updates, reason = tuple(updates), "no update in this file"
    try:
        for data in _candidates(_read(path)):
            for update in updates:
                try:
                    parts = update.cut(data)
                except (LookupError, ValueError, struct.error) as e:
                    reason = f"unknown layout: {e!r}"
                    continue
                got = {k: sha256_bytes(v) for k, v in parts.items()}
                for release in update.releases:
                    if got == release["sha256"]:
                        return FactoryFirmware(update, release["version"], release.get("controller_version", ""),
                                               Image(parts["fpga"], update.targets, parts.get("controller")))
                reason = f"unknown content: {got}"
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as e:
        # No file name: the reason goes into the log, and the log into the diagnostic report.
        reason = f"{type(e).__name__}: {e.strerror if isinstance(e, OSError) else e}"
    raise ManagerError("FACTORY_FILE_INVALID", reason,
                       next_steps=updates[0].how_to_get if len(updates) == 1 else None)
