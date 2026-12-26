#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# Changes: Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Assemble the resources of ATSB Flasher into an isolated staging folder.

    prepare_resources.py --images FOLDER     stage the box definitions, the manifests, the icons and the firmware images
    prepare_resources.py --without-images    the same without any image: the user then selects the files
    prepare_resources.py --check             verify an existing staging folder only
    ... --mac-package FILE.pkg               also the installer of ATSB VSC, with FILE.json beside it (or ATSB_MAC_PACKAGE)

The images are never in the repository. They come from a folder of the person who builds (or ATSB_IMAGES), whatever their names there.
Only a file that a manifest in boxes/ pins by its SHA-256 and size is taken, and all of them must be there. The official update of a
manufacturer is never taken. This is the last gate before a build: only the files named here are staged, and anything else in the
staging folder stops the build.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from atsb.flashing.factory import holds_manufacturer_content  # noqa: E402
from atsb.core.fsutil import sha256_bytes, tree_hashes, write_json  # noqa: E402
from atsb.packages.package import Package  # noqa: E402
from atsb.packages.registry import INDEX, Registry  # noqa: E402
from atsb.platform import mac_software  # noqa: E402

STAGED = REPO / "build/staging/flasher/resources"


def sources() -> dict[str, Path]:
    """{path in the staging folder: file of the repository} of everything the program gets."""
    boxes = [p for pattern in ("*/box.json", "*/front.json", "*/*/*.json", "originals/*.json") for p in (REPO / "boxes").glob(pattern)]
    return {**{p.relative_to(REPO).as_posix(): p for p in boxes},
            **{f"assets/{n}": ROOT / "assets" / n for n in ("check.png", "check-dark.png", "icon.png")}}


def images() -> dict[str, Package]:
    """{path in the staging folder: manifest that pins it} of every image that a complete program holds, beside its manifest."""
    known = Registry(REPO).firmware
    if deep := [f"{p.id}: {p.data['path']}" for p in known if Path(p.data["path"]).name != p.data["path"]]:
        fail(f"an image lies beside its manifest, not in a sub-folder: {', '.join(deep)}")
    return {p.file.relative_to(REPO).as_posix(): p for p in known}


def fail(msg: str) -> None:
    sys.exit(f"ERROR: {msg}")


def find_images(folder: Path) -> dict[str, bytes]:
    """The content of every pinned image, looked up in `folder` by its hash. Stops if one is missing."""
    if not folder.is_dir():
        fail(f"{folder} is no folder")
    sizes = {p.size for p in images().values()}
    found = {}
    for file in sorted(folder.rglob("*")):
        if file.is_file() and file.stat().st_size in sizes:         # nothing else is even read
            data = file.read_bytes()
            found[len(data), sha256_bytes(data)] = data
    if missing := [f"{p.id} (SHA-256 {p.sha256})" for p in images().values() if (p.size, p.sha256) not in found]:
        fail(f"not in {folder}: {', '.join(missing)}. To build without images: --without-images")
    return {rel: found[p.size, p.sha256] for rel, p in images().items()}


def check_mac_package(file: Path) -> None:
    """Stop unless the installer is the file that the .json beside it describes, of the version that the sources here have."""
    try:
        package = mac_software.MacPackage.read(file)
    except (OSError, ValueError, KeyError) as e:
        fail(f"{file.with_suffix('.json')} does not describe the installer: {e!r}")
    if not package.intact():
        fail(f"{file} is not the installer that the file beside it describes")
    if package.version != (source := mac_software.plist_version(REPO / "mac-aoip/driver/Info.plist")):
        fail(f"{file} is version {package.version}, the sources are {source}")


def stage(res: Path, folder: Path | None, mac_package: Path | None = None) -> None:
    """Replace the staging folder by fresh copies and their index. `folder`: with the images; None for a program without them."""
    pinned = find_images(folder) if folder else {}
    if mac_package:
        check_mac_package(mac_package)
    if res in (REPO, *REPO.parents) or (REPO / "boxes") in (res, *res.parents):
        fail("the staging folder must be outside the sources")
    if res.exists():
        if any(res.iterdir()) and not (res / INDEX).is_file():
            fail(f"{res} is not a staging folder: refusing to replace it")
        shutil.rmtree(res)
    for rel, source in sources().items():
        (res / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, res / rel)
    for rel, data in pinned.items():
        (res / rel).write_bytes(data)
    if mac_package:
        (res / mac_software.PACKAGE).parent.mkdir()
        shutil.copyfile(mac_package, res / mac_software.PACKAGE)
        shutil.copyfile(mac_package.with_suffix(".json"), res / mac_software.FACTS)
    write_json(res / INDEX, {"files": tree_hashes(res), "images": bool(folder)})


def check(res: Path) -> None:
    """Everything a build depends on. Stops at the first problem."""
    wanted, pinned, mac = sources(), images(), (mac_software.PACKAGE, mac_software.FACTS)
    files = [p for p in sorted(res.rglob("*")) if p.is_symlink() or p.is_file()]
    for p in files:                     # first of all: nothing unknown is even read
        rel = p.relative_to(res).as_posix()
        if p.is_symlink():
            fail(f"{rel} is a link")
        if rel != INDEX and rel not in wanted and rel not in pinned and rel not in mac:
            fail(f"{rel} is not on the allowlist")
    registry = Registry(res)
    for p in files:
        rel, data = p.relative_to(res).as_posix(), p.read_bytes()
        if holds_manufacturer_content(data, registry.originals.values()):
            fail(f"{rel} must not be distributed")
        if rel in pinned and (len(data), sha256_bytes(data)) != (pinned[rel].size, pinned[rel].sha256):
            fail(f"{rel} is not the image that its manifest pins")
        if rel in wanted and data != wanted[rel].read_bytes():
            fail(f"{rel} differs from the repository: stage again")
    if with_mac := any((res / rel).exists() for rel in mac):
        check_mac_package(res / mac_software.PACKAGE)
    packed = json.loads((res / INDEX).read_text("utf-8")).get("images") is not False
    if missing := [r for r in sorted((*wanted, *(pinned if packed else ()))) if not (res / r).is_file()]:
        fail(f"missing: {missing}")
    if bad := registry.verify_index():
        fail(f"resource index out of date: {bad}")
    for p in registry.firmware:
        box = next((d for d in registry.devices if d.id == p.device), None)
        known = {r.id for r in box.supported_revisions} if box else set()
        if not known.issuperset(p.revisions):
            fail(f"{p.id}: {p.device} {p.revisions} is not a supported box and revision")
    print(f"ok  {len(registry.devices)} boxes, {len(registry.firmware)} firmware manifests, {len(pinned) if packed else 'no'} images, {'with' if with_mac else 'without'} ATSB VSC: {res}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", type=Path, default=Path(os.environ.get("ATSB_RESOURCES") or STAGED),
                    help="staging folder (replaced)")
    ap.add_argument("--images", type=Path, default=os.environ.get("ATSB_IMAGES"), help="folder with the firmware images")
    ap.add_argument("--without-images", action="store_true", help="build a program that contains no image")
    ap.add_argument("--mac-package", type=Path, default=os.environ.get("ATSB_MAC_PACKAGE") or None, help="installer of ATSB VSC to include")
    ap.add_argument("--check", action="store_true", help="verify the staging folder without changing it")
    a = ap.parse_args()
    res = a.stage.resolve()
    if not a.check:
        if not a.images and not a.without_images:
            fail("say where the firmware images are, --images FOLDER or ATSB_IMAGES, or that there are none: --without-images")
        stage(res, None if a.without_images else a.images, a.mac_package)
    check(res)


if __name__ == "__main__":
    main()
