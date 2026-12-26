#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Make the one file of an S32 firmware that ATSB Flasher writes, and a draft of the manifest that pins it.

    pack_s32.py boxes/behringer-s32/s32flex-plus/build/combined --version 0.3.1 --commit 1a2b3c4 --out FOLDER

The folder is what `make images` leaves there: soundgrid, aoip or combined, as its BUILD says. `make pack` and a key are not needed: the image
holds the programs as they were built, and ATSB Flasher brings them into the form of the update mode on the computer of the user.
Checked: the files are those that one `make images` left behind, made from --commit without other changes; and the loader of the combined
version names both bitstreams, by length and check sum. A build without port B gets an id and a name of its own.
The same input gives the same image file.
Format and next steps: boxes/behringer-s32/docs/usb-image.md. Nothing is written to a box, and the image never goes into the repository.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from atsb.core.fsutil import sha256_bytes, write_bytes, write_json  # noqa: E402
from atsb.flashing.backends import s32_image, s32_packing  # noqa: E402
from atsb.flashing.backends.s32_hid import S32HidBackend  # noqa: E402
from atsb.flashing.factory import holds_manufacturer_content  # noqa: E402
from atsb.packages.manifest import ManifestError, validate_manifest  # noqa: E402
from atsb.packages.registry import Registry  # noqa: E402

SG_AUTHORS = ["xiaoyu and the S32Flex+ contributors", "SoundFlex (S32flex)", "shaneyake (WavesProtocol)"]
AOIP_AUTHORS = ["S32 AoIP port contributors", "Rieger Gergő", "Norman Alié and the OpenStagebox contributors", "Nick (Inferno-FPGA)",
                "The RadioFoundry Authors"]
SG_TERMS = "SoundGrid program, gateware and loader: GPL-3.0-only. Whoever passes the image on adds the text of that licence, the complete " \
           "source of exactly this build and the MIT text of WavesProtocol. The README of the sources also names work of SoundFlex under " \
           "MPL-2.0; no file there is marked with that licence, so the licence field does not list it."
AOIP_TERMS = "AoIP program and gateware: PolyForm Noncommercial 1.0.0, not for commercial use. Whoever passes the image on adds that licence " \
             "with its Required Notice lines, the Apache 2.0 licence, the notice for Inferno-FPGA and the MIT text of RadioFoundry."
SAFETY = ["ATSB Flasher has never written a real S32.",
          "First write the official update once with ATSB Flasher and check that the S32 works. It shows that the program can write this unit, not yet the return from this firmware.",
          "Unplug every source before the write, then check that 48 V is off at every input. Outputs disconnected at the first start.",
          "Not for live use. Without a password: whoever is on the network can switch on 48 V."]

# What a manifest says of each version. `files`: the layout, in the names of the build.
VERSIONS = {
    "soundgrid": {
        "files": ("soundgrid.bit", "soundgrid-program.bin"),
        "words": {"name": "ATSB for SoundGrid", "short": "SoundGrid", "purpose": "For Waves LV1",
                  "facts": {"Sample rate": "48 and 96 kHz", "Redundancy": "port A + B", "Live use": "not recommended yet"}},
        "authors": SG_AUTHORS, "licence": "GPL-3.0-only AND MIT", "terms": SG_TERMS, "limits": []},
    "aoip": {
        "files": ("aoip.bit", "aoip-program.bin"),
        "words": {"name": "ATSB for AoIP", "short": "AoIP", "purpose": "Dante compatible",
                  "facts": {"Sample rate": "up to 96 kHz", "Redundancy": "yes, ports A and B", "Live use": "not recommended yet"}},
        "authors": AOIP_AUTHORS, "licence": "PolyForm-Noncommercial-1.0.0 AND Apache-2.0 AND MIT", "terms": AOIP_TERMS, "limits": []},
    "combined": {
        "files": ("loader.bin", "soundgrid-program.bin", "aoip-program.bin", "soundgrid.bit", "aoip.bit"),
        "words": {"name": "SoundGrid and AoIP", "purpose": "LV1 or Dante compatible",
                  # Behind the (i) of its row: how to change the mode is what everybody asks first.
                  "facts": {"Power on": "SoundGrid", "Power on + MUTE ALL": "Dante (AoIP)", "Port A green / red": "SoundGrid / Dante",
                            "While it changes": "keep the power on", "Live use": "not recommended yet"}},
        "authors": [*SG_AUTHORS, *AOIP_AUTHORS], "licence": "GPL-3.0-only AND PolyForm-Noncommercial-1.0.0 AND Apache-2.0 AND MIT",
        "terms": f"Separate programs, only stored side by side in one file; each keeps its own licence. {SG_TERMS} {AOIP_TERMS}",
        "limits": ["Hold MUTE ALL at power-on for AoIP. Without it, SoundGrid starts.",
                   "Do not switch off while it changes from one to the other. If that happens, write it again."]},
}


def fail(msg: str) -> None:
    """Stop the script."""
    sys.exit(f"ERROR: {msg}")


def read_build(folder: Path) -> tuple[dict[str, str], dict[str, bytes]]:
    """({commit, version, port-b} of the build, its files). Stops if one is not the file that `make images` left."""
    try:
        lines = [x.split() for x in (folder / "BUILD").read_text("ascii").splitlines()]
        facts = {x[0]: x[1] for x in lines if len(x[0]) != 64}
        sums = {x[1]: x[0] for x in lines if len(x[0]) == 64}
        names = VERSIONS[facts["version"]]["files"]
        files = {n: (folder / n).read_bytes() for n in names}
        facts["commit"], facts["changes"], facts["port-b"]
    except (OSError, ValueError, LookupError) as e:
        fail(f"{folder} is no complete build output: {e!r}. Run `make images`")
    if wrong := [n for n, data in files.items() if sums.get(n) != sha256_bytes(data)]:
        fail(f"not the files of one build: {', '.join(wrong)}. Run `make images` again")
    return facts, files


def check_sum(bit: bytes) -> int:
    """That of the loader over a stored bitstream: CRC-32 with the polynomial 04C11DB7, highest bit first, of whole words read with the
    lowest byte first. The record is its length and itself, filled with FF."""
    record = struct.pack(">I", len(bit)) + bit
    return s32_packing.check_sum(record + b"\xff" * (-len(record) % 4))


def check_loader(loader: bytes, bits: tuple[bytes, bytes]) -> None:
    """Stop unless this loader starts exactly these bitstreams, SoundGrid and AoIP. It names them behind a mark."""
    at = loader.find(b"S32bits:")
    named = struct.unpack_from("<4I", loader, at + 8) if 0 <= at <= len(loader) - 24 else ()
    if named != tuple(x for bit in bits for x in (len(bit), check_sum(bit))):
        fail("the loader was built for other bitstreams and would refuse these")


def pack(folder: Path) -> tuple[dict[str, str], bytes]:
    """(facts of the build, image file) of a build output. Stops for anything that the program would refuse to write."""
    facts, files = read_build(folder)
    parts = [s32_packing.finish(files[n]) if n.endswith(".bin") else files[n] for n in VERSIONS[facts["version"]]["files"]]
    if facts["version"] == "combined":
        check_loader(files["loader.bin"], (parts[3], parts[4]))
    try:
        image = s32_image.build(s32_image.combined(parts[0], (parts[1], parts[2]), (parts[3], parts[4]))
                                if facts["version"] == "combined" else s32_image.single(*parts))
    except ValueError as e:
        fail(str(e))
    if holds_manufacturer_content(image, Registry(REPO).originals.values()):
        fail("this holds a part of an official update and must not be distributed")
    return facts, image


def manifest(facts: dict[str, str], image: bytes, number: str, day: str) -> dict:
    """The draft: right in everything that the program checks, honest in what it says of tests."""
    version, commit, one_port = facts["version"], facts["commit"], facts["port-b"] == "0" and facts["version"] != "soundgrid"
    v, name = VERSIONS[version], f"behringer-s32-{version}{'-port-a' if one_port else ''}-{number}"
    words = v["words"] | ({k: f"{v['words'][k]}, port A" for k in ("name", "short") if k in v["words"]} if one_port else {})
    d = {"kind": "firmware", "id": name, **words, "version": number, "note": "First write the original once and check that the box works",
         "level": "simulated", "device": "behringer-s32", "revisions": ["B"], "format": S32HidBackend.image_format,
         "backend": S32HidBackend.id, "path": f"{name}{S32HidBackend.image_suffix}", "size": len(image), "sha256": sha256_bytes(image),
         "payload_sha256": sha256_bytes(image), "minimum_manager_version": "0.13.0",
         "build": {"name": f"{version}{'-port-a' if one_port else ''}", "commit": commit, "date": day}, "authors": v["authors"], "licence": v["licence"],
         "source": f"boxes/behringer-s32/s32flex-plus of https://github.com/riegergogi2001/atsb at commit {commit}.",
         "redistribution": f"The image is not in this repository. {v['terms']}",
         "validation": "Not written to any S32 with ATSB Flasher, also not to a simulated one.", "limitations": [*v["limits"], *(["AoIP on port A only: this gateware has no port B."] if one_port else []), *SAFETY]}
    try:
        validate_manifest(d)
    except ManifestError as e:
        fail(str(e))
    return d


def main() -> None:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="build output")
    ap.add_argument("--version", required=True, help="number of this firmware, such as 0.3.1")
    ap.add_argument("--commit", required=True, help="commit that the build was made from: compared with its BUILD")
    ap.add_argument("--date", default=date.today().isoformat(), help="day of the build. Default: today")
    ap.add_argument("--out", type=Path, required=True, help="folder for the image and the draft, outside of the repository")
    a = ap.parse_args()
    if not re.fullmatch(r"[0-9a-f]{7,40}", a.commit):
        fail(f"{a.commit!r} is no commit")
    if a.out.resolve().is_relative_to(REPO):
        fail("an image never goes into the repository")
    facts, image = pack(a.folder)
    if not facts["commit"].startswith(a.commit):
        fail(f"this was built from {facts['commit']}, not from {a.commit}")
    if facts["changes"] != "no":
        fail("this was built with changes that are in no commit: nobody could build it again")
    d = manifest(facts, image, a.version, a.date)
    write_bytes(a.out / d["path"], image)
    write_json(a.out / f"{d['id']}.json", d)
    print(f"ok  {d['path']}: {len(image)} bytes, SHA-256 {d['sha256']}")
    for part in s32_image.read(image):
        print(f"    blocks {part.first:#06x} to {part.end - 1:#06x}, {part.end - part.first} blocks")


if __name__ == "__main__":
    main()
