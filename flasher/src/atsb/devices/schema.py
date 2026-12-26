# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Schema of the box definitions, boxes/<id>/box.json.

A box is written to on the word of this file, so nothing in it is ignored: an unknown or misspelt field is an error.
"""
from __future__ import annotations

import re

from ..packages.levels import PROVEN, SIMULATED

MAX_STEPS = 4            # of a list that is read before a write
MAX_LINE = 48            # letters of the one line beside the button

_TEXT_OR_NULL = (str, type(None))
_BOX = {"id": str, "manufacturer": str, "model": str, "enabled": bool, "backend": _TEXT_OR_NULL, "usb_vid": _TEXT_OR_NULL,
        "product_pattern": _TEXT_OR_NULL, "revisions": list, "controller_versions": (list, type(None)), "limitations": list}
_BOX_OPTIONAL = {"firmware_choices": list, "update_mode": list, "after_write": list, "startup_checks": list, "recovery": str, "interrupted": str,
                 "connect_line": str, "done_line": str,
                 "live_status": bool}
_REVISION = {"id": str, "name": str, "supported": bool, "usb_pid": str}
_REVISION_OPTIONAL = {"fpga": str, "fpga_idcode": str, "max_pages": int, "original": dict, "note": str}
_ORIGINAL = {"update": str, "level": str, "validation": str}
_ORIGINAL_OPTIONAL = {"caution": str, "note": str, "startup_checks": list, "after_atsb": bool}
_CHOICE = {"name": str, "purpose": str}


class BoxError(ValueError):
    """The definition cannot be used. The message names the box and the field."""


def validate_box(d: dict, folder: str) -> None:
    """Raise BoxError unless every field can be used as it is. `folder`: name of the folder the file is in."""
    _fields(d, _BOX, _BOX_OPTIONAL, folder)
    if d["id"] != folder:
        raise BoxError(f"{folder}: id is {d['id']!r}")
    for key in ("limitations", "startup_checks", "update_mode", "after_write"):
        _texts(d.get(key, []), f"{folder}: {key}")
    _texts(d["controller_versions"] or [], f"{folder}: controller_versions")
    for c in d.get("firmware_choices", []):
        _fields(c, _CHOICE, {}, f"{folder}: firmware_choices")
    _hexadecimal(d["usb_vid"], f"{folder}: usb_vid")
    try:
        groups = set(re.compile(d["product_pattern"] or "").groupindex)
    except re.error as e:
        raise BoxError(f"{folder}: product_pattern: {e}") from e
    if groups not in (set(), {"major", "minor"}):
        raise BoxError(f"{folder}: product_pattern: the groups are major and minor, or none")
    if d["controller_versions"] is not None and d["enabled"] and not groups:
        raise BoxError(f"{folder}: controller_versions must be null when product_pattern names no version")
    if len({r.get("id") for r in d["revisions"] if isinstance(r, dict)}) != len(d["revisions"]):
        raise BoxError(f"{folder}: two revisions have the same id")
    for r in d["revisions"]:
        _revision(r, folder)
    for key in ("connect_line", "done_line"):
        if len(d.get(key, "")) > MAX_LINE:
            raise BoxError(f"{folder}: {key} is longer than {MAX_LINE} letters")
    if d["enabled"]:
        for key in ("backend", "usb_vid", "revisions", "update_mode", "after_write"):
            if not d.get(key):
                raise BoxError(f"{folder}: an enabled box needs {key}")
        if len(d["update_mode"]) > MAX_STEPS:
            raise BoxError(f"{folder}: update_mode has more than {MAX_STEPS} steps")


def _revision(r: dict, folder: str) -> None:
    where = f"{folder}: revision {r.get('id') if isinstance(r, dict) else r!r}"
    _fields(r, _REVISION, _REVISION_OPTIONAL, where)
    _hexadecimal(r["usb_pid"], f"{where}: usb_pid")
    _hexadecimal(r.get("fpga_idcode"), f"{where}: fpga_idcode")
    if "original" in r:
        _fields(r["original"], _ORIGINAL, _ORIGINAL_OPTIONAL, f"{where}: original")
        _texts(r["original"].get("startup_checks", []), f"{where}: original: startup_checks")
        if r["original"]["level"] not in (PROVEN, SIMULATED):
            raise BoxError(f"{where}: original: unknown level {r['original']['level']!r}")


def _fields(d, required: dict, optional: dict, where: str) -> None:
    if not isinstance(d, dict):
        raise BoxError(f"{where}: not an object")
    if unknown := d.keys() - required.keys() - optional.keys():
        raise BoxError(f"{where}: unknown field {sorted(unknown)[0]!r}")
    for key, kind in {**required, **optional}.items():
        if key not in d and key in optional:
            continue
        # bool is an int in Python: a size of `true` is a mistake
        if key not in d or not isinstance(d[key], kind) or kind is int and isinstance(d[key], bool) or d[key] == "":
            raise BoxError(f"{where}: field {key!r} missing or wrong")


def _texts(values, where: str) -> None:
    if any(not isinstance(x, str) or not x for x in values):
        raise BoxError(f"{where} must hold texts")


def _hexadecimal(value: str | None, where: str) -> None:
    if value is not None and not re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", value):
        raise BoxError(f"{where}: {value!r} is not a hexadecimal number")
