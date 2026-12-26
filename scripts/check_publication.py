#!/usr/bin/env python3
"""Refuse content that must not be in this repository.

    check_publication.py               files known to Git, plus the new ones it does not ignore
    check_publication.py --tree DIR    every file of a folder (release contents)
    check_publication.py --history     every file ever committed

Rules: only known text formats and listed pictures, no compiled or captured file, no link, no private
address, account, key or workstation path, no manufacturer firmware. A private list of additional
forbidden words (one regular expression per line) can be given in ATSB_DENYLIST.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".md", ".py", ".rs", ".swift", ".plist", ".c", ".h", ".v", ".ucf", ".S", ".ld", ".prj", ".xst", ".bat", ".sh", ".ps1", ".json", ".txt",
        ".yml", ".yaml", ".toml", ".spec", ".example", ".svg", ".cfg"}
NAMES = {"Makefile", "Cargo.lock", "LICENSE", ".gitignore", ".gitattributes", "NOTICE"}
PICTURES = {f"flasher/assets/{n}" for n in ("check.png", "check-dark.png", "icon.icns", "icon.ico", "icon.png")}       # drawn by make_icons.py
# The window with simulated boxes: flasher/tests/test_pictures.py.
PICTURES |= {f"docs/images/{n}.png" for n in ("not-connected", "sd16", "sd8", "confirm", "several", "writing", "done", "all-boxes",
                                              "add-firmware", "info", "live", "live-all")}
PICTURES |= {"docs/images/sd16-web-page.png"}       # the page of a real unit, its address and MAC covered
OUTPUTS = {".git", "build", "dist", "__pycache__", ".venv", ".venv-build", ".pytest_cache"}
MAX = 300_000
PATTERNS = {
    "private IPv4 address": r"\d*192\.168(\.\d+){2,}|\b(10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "workstation path": r"/Users/(?!<)\w|/home/(?!<)\w|/Volumes/\w|C:\\+Users\\+\w|/private/(tmp|var)/",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "credential": r"(?i)\b(password|passwd|secret|api[_-]?key|token)\b\s*[=:]\s*['\"][^'\"]{6,}",
    "access token": r"\b(gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16})\b",
    "e-mail address": r"\b[\w.+-]+@(?!example\.)[\w-]+(\.[\w-]+)*\.[a-z]{2,}\b",
    "private session": r"claude\.ai/|\bsession_\w{16,}",
    "vendor licence line": r"(?i)^\s*(INCREMENT|FEATURE)\s+\w+\s+(xilinxd|ISE)",
}
# Fixed addresses of the product, the second one of the AoIP firmware by the owner's decision of 2026-12-24. These two values and no other, in any file
# (test_check_publication.py).
PRODUCT_ADDRESSES = {"192.168.10.100", "192.168.11.99"}
# The one it was before: only this file named it, and its earlier versions still do (--history).
FORMER = ("scripts/check_publication.py", "192.168.11.100")
# Exact, justified exceptions: (file, rule)
ALLOWED = {("flasher/licenses/hidapi-BSD.txt", "e-mail address"), ("flasher/licenses/PyInstaller.txt", "e-mail address"),
           ("flasher/licenses/Python-PSF.txt", "e-mail address"), ("scripts/check_publication.py", "private key")}


def git(*a) -> bytes:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True).stdout


def tracked():
    if not (ROOT / ".git").exists() or not shutil.which("git"):      # source archive: same files, without Git
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if (p.is_symlink() or p.is_file()) and not OUTPUTS & set(rel.parts):
                yield rel.as_posix(), None if p.is_symlink() else p.read_bytes()
        return
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    for n in sorted(set(filter(None, names))):
        p = ROOT / n
        if p.is_symlink():
            yield n, None
        elif p.is_file():
            yield n, p.read_bytes()


def history():
    for line in git("rev-list", "--all", "--objects").decode().splitlines():
        oid, _, name = line.partition(" ")
        if name and git("cat-file", "-t", oid) == b"blob\n":
            yield name, git("cat-file", "blob", oid)


def tree(d: Path):
    for p in sorted(d.rglob("*")):
        if p.is_symlink() or p.is_file():
            yield p.relative_to(d).as_posix(), None if p.is_symlink() else p.read_bytes()


def problems(name: str, data: bytes | None, factory: set, extra: list, strict: bool):
    if data is None:
        yield "symbolic link"
        return
    if hashlib.sha256(data).hexdigest() in factory:
        yield "manufacturer firmware"
    path = Path(name)
    if strict and name not in PICTURES:
        if path.suffix not in TEXT and path.name not in NAMES:
            yield "file type not on the allowlist"
            return
        if len(data) > MAX:
            yield f"too large for a source file ({len(data)} bytes)"
        if b"\0" in data:
            yield "binary content"
            return
    if name in PICTURES or b"\0" in data[:8000]:
        return
    text = data.decode("utf-8", "replace")
    for rule, rx in [*PATTERNS.items(), *(("denylist", w) for w in extra)]:
        found = next((m[0] for m in re.finditer(rx, text, re.M) if m[0] not in PRODUCT_ADDRESSES and (name, m[0]) != FORMER), None)
        if (name, rule) not in ALLOWED and found is not None:
            yield f"{rule}: {found[:60]!r}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tree", type=Path)
    ap.add_argument("--history", action="store_true")
    a = ap.parse_args()
    factory = {h for p in (ROOT / "boxes/originals").glob("*.json")
               for r in json.loads(p.read_text("utf-8"))["releases"] for h in r["sha256"].values()}
    deny = os.environ.get("ATSB_DENYLIST")
    extra = [w for w in Path(deny).read_text("utf-8").splitlines() if w and not w.startswith("#")] if deny else []
    source = tree(a.tree) if a.tree else history() if a.history else tracked()
    n, bad = 0, []
    for name, data in source:
        n += 1
        bad += [f"{name}: {p}" for p in problems(name, data, factory, extra, not a.tree)]
    print("\n".join(bad) or f"ok  publication rules: {n} files" + (f", {len(extra)} private words" if extra else ""))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
