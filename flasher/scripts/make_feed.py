#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Make and sign the folder that ATSB Flasher takes its updates from. Format: docs/updates.md.

    make_feed.py --key FILE --public                          print the public key, for src/atsb/updates/config.py
    make_feed.py --key FILE --images FOLDER --out FOLDER \\
        [--program macos-arm64=ATSB-Flasher-macos.zip --version 0.13.0 --note "What is new"] [--serial 7]

Every manifest of boxes/ goes into the feed, with its image from the folder (found by content, as in prepare_resources.py). The private key
is a file with 64 hexadecimal digits that only its owner can read, outside of this repository. The finished folder is opened again with
the code of the program, and every file is checked: a feed that the program would refuse is not left behind. Nothing is uploaded."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from hashlib import sha512
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from prepare_resources import find_images, images  # noqa: E402

from atsb import __version__  # noqa: E402
from atsb.core.errors import ManagerError  # noqa: E402
from atsb.core.fsutil import sha256_file, write_bytes  # noqa: E402
from atsb.flashing.factory import holds_manufacturer_content  # noqa: E402
from atsb.flashing.backends import BACKENDS  # noqa: E402
from atsb.packages.package import Package  # noqa: E402
from atsb.packages.registry import Registry  # noqa: E402
from atsb.updates import ed25519  # noqa: E402
from atsb.updates.feed import FEED, FORMAT, SIGNATURE, Feed, open_feed  # noqa: E402
from atsb.updates.updater import check_package  # noqa: E402

PLATFORMS = ("macos-arm64", "macos-x64", "windows-x64")


def fail(msg: str) -> None:
    """Stop the script."""
    sys.exit(f"ERROR: {msg}")


# -- the private key -------------------------------------------------------------------------------

def read_key(path: Path) -> bytes:
    """The 32 secret bytes. Refuses a file that others can read, and one inside the repository."""
    path = path.resolve()
    if path.is_relative_to(REPO):
        fail("the private key must not lie in the repository")
    if sys.platform != "win32" and path.stat().st_mode & 0o077:
        fail(f"others can read {path}: chmod 600")
    text = path.read_text("ascii").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", text):
        fail(f"{path} does not hold 64 hexadecimal digits")
    return bytes.fromhex(text)


def _secret(key: bytes) -> tuple[int, bytes]:
    h = sha512(key).digest()
    return int.from_bytes(h[:32], "little") & (1 << 254) - 8 | 1 << 254, h[32:]


def public_key(key: bytes) -> bytes:
    """What the program needs to know of the private key."""
    return ed25519.encode(ed25519.times(_secret(key)[0], ed25519.BASE))


def sign(key: bytes, message: bytes) -> bytes:
    """RFC 8032. Its time tells something about the key: only for the computer of the owner, never for a server."""
    (a, prefix), public = _secret(key), public_key(key)
    r = int.from_bytes(sha512(prefix + message).digest(), "little") % ed25519.L
    point = ed25519.encode(ed25519.times(r, ed25519.BASE))
    s = (r + ed25519.challenge(point, public, message) * a) % ed25519.L
    return point + s.to_bytes(32, "little")


# -- the feed --------------------------------------------------------------------------------------

def describe(path: Path) -> dict:
    """The entry of a release file."""
    return {"file": path.name, "size": path.stat().st_size, "sha256": sha256_file(path)}


def program(files: list[str], version: str, notes: list[str], out: Path) -> dict | None:
    """The entry of ATSB Flasher, its files copied to `out`. `files`: platform=path."""
    if not files:
        return None
    entries = {}
    for text in files:
        name, _, path = text.partition("=")
        if name not in PLATFORMS or not Path(path).is_file():
            fail(f"--program {text}: one of {', '.join(PLATFORMS)}, then = and a file")
        entries[name] = describe(Path(shutil.copyfile(path, out / Path(path).name)))
    return {"version": version, "notes": notes, "files": entries}


def firmware(folder: Path, out: Path) -> list[dict]:
    """Every manifest of the repository, its image copied to `out`. Stops if one is missing."""
    pinned, found, entries = images(), find_images(folder), []
    for rel, package in pinned.items():
        (out / package.path).write_bytes(found[rel])
        entries.append({"file": package.path, "size": package.size, "manifest": package.data})
    return entries


def last_serial(out: Path) -> int:
    """Of the feed that is replaced, 0 if there is none. Stops if the folder holds anything else: files of an old feed are deleted."""
    there = {p.name for p in out.iterdir()} if out.exists() else set()
    if not there:
        return 0
    if FEED not in there:
        fail(f"{out} holds other files: refusing to replace it")
    old = json.loads((out / FEED).read_text("utf-8"))
    named = {x["file"] for x in (*old["firmware"], *((old["flasher"] or {}).get("files", {})).values())}
    if other := there - named - {FEED, SIGNATURE}:
        fail(f"{out} holds other files too: {', '.join(sorted(other))}")
    return old["serial"]


def check(folder: Path, public: bytes) -> Feed:
    """Open the finished folder as the program does. Stops at the first thing that it would refuse."""
    try:
        feed = open_feed((folder / FEED).read_bytes(), (folder / SIGNATURE).read_bytes(), public)
    except ManagerError as e:
        fail(f"the program refuses this feed: {e}")
    files = [f for f, _ in feed.firmware] + list(feed.program.files.values() if feed.program else ())
    registry = Registry(REPO)
    services = SimpleNamespace(registry=registry, backends={b.id: b(frozenset()) for b in BACKENDS})      # no USB is opened
    for f in files:
        path = folder / f.name
        if not path.is_file() or path.stat().st_size != f.size or sha256_file(path) != f.sha256:
            fail(f"{f.name} is not the file that the feed names")
        if holds_manufacturer_content(path.read_bytes(), registry.originals.values()):
            fail(f"{f.name} must not be distributed")
    for f, manifest in feed.firmware:
        try:
            check_package(services, Package(manifest, folder), (folder / f.name).read_bytes())
        except ManagerError as e:
            fail(f"the program refuses {f.name}: {e}")
    if extra := {p.name for p in folder.iterdir()} - {f.name for f in files} - {FEED, SIGNATURE}:
        fail(f"not in the feed: {', '.join(sorted(extra))}")
    return feed


def publish(new: Path, out: Path) -> None:
    """Put the finished files of `new` into `out`, the list last. There is no moment without a feed; only between the list and its signature
    they do not fit, and the program then keeps its last one. Files that the new list does not name go at the end."""
    out.mkdir(parents=True, exist_ok=True)
    out.chmod(0o755)
    names, before = {p.name for p in new.iterdir()}, {p.name for p in out.iterdir()}
    files = sorted(names - {FEED, SIGNATURE})
    if changed := [n for n in files if n in before and sha256_file(new / n) != sha256_file(out / n)]:
        fail(f"{', '.join(changed)}: published before with other content. Give the new file another name")
    for name in (*files, FEED, SIGNATURE):
        (new / name).chmod(0o644)               # a web server under another account must be able to read all of them
        os.replace(new / name, out / name)
    for name in before - names:
        (out / name).unlink()


def make(key: bytes, out: Path, serial: int | None, programs: list[str], version: str, notes: list[str], folder: Path) -> Feed:
    """Build the feed beside `out` and put it there only when it is right."""
    last = last_serial(out)
    serial = last + 1 if serial is None else serial
    if serial <= last:
        fail(f"the serial must be higher than {last}, that of the feed in {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".feed-") as tmp:
        new = Path(tmp) / "feed"
        new.mkdir()
        content = {"format": FORMAT, "serial": serial, "flasher": program(programs, version, notes, new), "firmware": firmware(folder, new)}
        raw = (json.dumps(content, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        write_bytes(new / FEED, raw)
        write_bytes(new / SIGNATURE, sign(key, raw))
        feed = check(new, public_key(key))
        publish(new, out)
    return feed


def main() -> None:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--key", type=Path, required=True, help="file with the private key, outside of the repository")
    ap.add_argument("--public", action="store_true", help="only print the public key")
    ap.add_argument("--images", type=Path, help="folder with the firmware images")
    ap.add_argument("--out", type=Path, help="folder of the feed (replaced)")
    ap.add_argument("--serial", type=int, help="number of this feed, higher than every one before. Default: one more than in --out")
    ap.add_argument("--program", action="append", default=[], metavar="PLATFORM=FILE", help=f"release file for {', '.join(PLATFORMS)}")
    ap.add_argument("--version", default=__version__, help="version of these release files. Default: that of the sources")
    ap.add_argument("--note", action="append", default=[], help="one line on what is new, up to six")
    a = ap.parse_args()
    key = read_key(a.key)
    if a.public:
        return print(public_key(key).hex())
    if not a.images or not a.out:
        fail("--images and --out are needed")
    feed = make(key, a.out.resolve(), a.serial, a.program, a.version, a.note, a.images)
    print(f"ok  update list {feed.serial}: {len(feed.firmware)} firmware packages, "
          + (f"ATSB Flasher {feed.program.version}" if feed.program else "no program") + f": {a.out}")


if __name__ == "__main__":
    main()
