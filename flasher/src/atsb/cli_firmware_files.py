# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Commands that prepare the firmware files of this computer for the one-click choices. They never touch a stagebox."""
from __future__ import annotations

from pathlib import Path

from .core.errors import ManagerError
from .operations.package_maker import make_package, recognise


def add_parsers(sub) -> None:
    p = sub.add_parser("add-firmware", help="take a firmware that is known, or a package: a manifest with its image")
    p.add_argument("file", type=Path, help="image file, or the manifest (.json) beside it")
    p.set_defaults(files=_add)
    p = sub.add_parser("make-package", help="make a local firmware package from an image that has no manifest")
    p.add_argument("image", type=Path, help="image file, for example a .bit")
    p.add_argument("--name", required=True, help="name on the button, for example “My firmware”")
    p.add_argument("--version", required=True, dest="package_version", help="numbers and dots, for example 1.2.0")
    p.add_argument("--device", required=True, dest="package_device", help="device id, for example behringer-sd16")
    p.add_argument("--revision", required=True, help="hardware revision, for example A")
    p.add_argument("--purpose", required=True, help="one line on what it is for")
    p.add_argument("--controller", default="", help="only for this version of the original controller, for example 03.00")
    p.add_argument("--note", default="", help="one short limit or warning, shown before the click")
    p.add_argument("--validation", default="", help="what was really tried with exactly this file")
    p.add_argument("--replace", action="store_true", help="replace a package that has the same version and other content")
    p.set_defaults(files=_make)
    p = sub.add_parser("add-original", help="keep a copy of an official update of the manufacturer, for the original firmware")
    p.add_argument("file", type=Path, help="official update, as downloaded")
    p.set_defaults(files=_add_original)


def _print(p) -> int:
    print(f"Package: {p.label} [{p.id}], {p.device} revision {', '.join(p.revisions)}\nFile: {p.file}\nSHA-256: {p.sha256}")
    return 0


def _add(services, a) -> int:
    if not (p := recognise(services, a.file)):
        raise ManagerError("PACKAGE_INVALID", what="ATSB Flasher does not know this image, and no manifest lies beside it.",
                           next_steps="If you built it yourself, use make-package.")
    return _print(p)


def _make(services, a) -> int:
    p = make_package(services, a.image, name=a.name, version=a.package_version, device=a.package_device,
                     revision=a.revision, purpose=a.purpose, controller=a.controller, note=a.note,
                     validation=a.validation, replace=a.replace)
    return _print(p)


def _add_original(services, a) -> int:
    fw = services.original.add(a.file)
    print(f"{fw.update.name} {fw.version}, checked and copied\nFile: {services.original.path(fw.update.id)}")
    return 0
