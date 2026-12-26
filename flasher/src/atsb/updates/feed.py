# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The feed: a signed list of the newest ATSB Flasher and of firmware packages. Format: docs/updates.md.

`open_feed` is the only way in, and it reads nothing before the signature is right. What follows the signature is still checked: a name
that leaves its folder must not work even if the feed was made wrong."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..core.errors import ManagerError
from ..packages.manifest import ManifestError, validate_manifest, version_key
from . import ed25519

FORMAT = 1
FEED, SIGNATURE = "feed.json", "feed.json.sig"
MAX_FEED = 1 << 20
MAX_IMAGE, MAX_PROGRAM = 64 << 20, 512 << 20
MAX_SERIAL = 2 ** 53
MAX_NOTES, MAX_NOTE = 6, 100
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")          # a device on Windows, whatever follows the point


@dataclass(frozen=True)
class RemoteFile:
    """One file beside the feed."""
    name: str
    size: int
    sha256: str


@dataclass(frozen=True)
class Program:
    """The newest ATSB Flasher. `files`: by platform, see platform_name in updater.py."""
    version: str
    notes: tuple[str, ...]
    files: dict[str, RemoteFile]


@dataclass(frozen=True)
class Feed:
    """`firmware`: (file, manifest) of every package, checked like a manifest of the program."""
    serial: int
    program: Program | None
    firmware: tuple[tuple[RemoteFile, dict], ...]


def refused(detail: str, what: str | None = None) -> ManagerError:
    """The error for a list that is not used. `what`: for the user, if the usual words do not say it."""
    return ManagerError("UPDATE_REFUSED", detail, what=what)


def plain_name(name) -> bool:
    """A file name that means the same file on every system, directly in its folder."""
    return isinstance(name, str) and bool(NAME.fullmatch(name)) and not name.endswith(".") and not RESERVED.fullmatch(name)


def open_feed(raw: bytes, signature: bytes, key: bytes) -> Feed:
    """The content of a feed that `key` signed. Raise ManagerError for any other."""
    if not key:
        raise refused("no public key", "This copy of ATSB Flasher has no key to check updates with.")
    if not ed25519.verify(key, signature, raw):
        raise refused("signature", "The signature of the update list is not valid.")
    try:
        return _parse(json.loads(raw))
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError) as e:
        raise refused(f"format: {e}") from e


def _parse(d: dict) -> Feed:
    if d["format"] != FORMAT:
        raise ManagerError("UPDATE_REFUSED", f"format {d['format']!r}", what="The update list is made for a newer ATSB Flasher.")
    serial = _number(d["serial"], MAX_SERIAL)
    program = _program(d["flasher"]) if d.get("flasher") else None
    firmware = tuple(_package(x) for x in d["firmware"])
    names = [f.name.lower() for f, _ in firmware] + [f.name.lower() for f in (program.files.values() if program else ())]
    if len(set(names)) != len(names) or {FEED, SIGNATURE} & set(names):
        raise ValueError("a file name is used twice")
    if len({m["id"] for _, m in firmware}) != len(firmware):
        raise ValueError("an id is used twice")
    return Feed(serial, program, firmware)


def _number(v, most: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 0 < v <= most:
        raise ValueError(f"number {str(v)[:30]!r}")
    return v


def _file(d: dict, most: int) -> RemoteFile:
    if not plain_name(d["file"]):
        raise ValueError(f"file name {str(d['file'])[:60]!r}")
    if not isinstance(d["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", d["sha256"]):
        raise ValueError(f"SHA-256 of {d['file']}")
    return RemoteFile(d["file"], _number(d["size"], most), d["sha256"])


def _program(d: dict) -> Program:
    version_key(d["version"])
    notes = d.get("notes", [])
    if not isinstance(notes, list) or len(notes) > MAX_NOTES or any(not isinstance(x, str) or not 0 < len(x) <= MAX_NOTE for x in notes):
        raise ValueError(f"notes: up to {MAX_NOTES} short texts")
    return Program(d["version"], tuple(notes), {str(k): _file(v, MAX_PROGRAM) for k, v in d["files"].items()})


def _package(d: dict) -> tuple[RemoteFile, dict]:
    """The manifest names its file, size and hash too: both must say the same."""
    manifest = d["manifest"]
    validate_manifest(manifest)
    file = _file({"file": d["file"], "size": d["size"], "sha256": manifest["sha256"]}, MAX_IMAGE)
    if (manifest["path"], manifest["size"]) != (file.name, file.size):
        raise ManifestError(f"{manifest['id']}: another file or size than its manifest")
    if "payload_sha256" not in manifest:
        raise ManifestError(f"{manifest['id']}: payload_sha256 is missing")
    return file, manifest
