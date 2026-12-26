"""Schema of the package manifests, the same for the packages of the program and local ones."""
from __future__ import annotations

import re

from ..core.fsutil import safe_relative
from .levels import PROVEN, SIMULATED


def version_key(v: str) -> tuple[int, ...]:
    """Order of versions, compared as numbers. Only one way to write a version is accepted: `int` alone also reads “01”, “+1”, “1_1”, spaces
    and digits of other scripts, so that one version could look like two. Raise ValueError for them."""
    if not re.fullmatch(r"(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*", v):
        raise ValueError(f"version {v[:30]!r}")
    return tuple(int(x) for x in v.split("."))


class ManifestError(ValueError):
    """The manifest cannot be trusted. The message names the field."""


_FIRMWARE = {"id": str, "name": str, "version": str, "path": str, "minimum_manager_version": str, "build": dict,
             "limitations": list, "redistribution": str, "validation": str, "device": str, "revisions": list, "format": str,
             "backend": str, "size": int, "sha256": str}

# `purpose`: one line on what the firmware is for, `note`: the one limit or warning to read before the click.
# `controller_versions`: the original controllers it works with, if not all those of the device. `payload_sha256`: of what is
# sent, without the header of the file, so that an identical build of somebody else counts as the same firmware. `level`:
# packages/levels.py; it counts only in the manifests of the program. `authors`, `licence`, `source`: who made it, under what,
# and where to get or build it. `short`: its name in the table, where the box is already named; only of a firmware of the program.
# `facts`: what the user asks first, for the (i): {"Sample rate": "up to 96 kHz"}. `fault`: a known fault that a newer version does not
# have, {"text": "Rare loud click", "fixed_in": "1.4.0"}: it stands beside the button that writes.
_OPTIONAL = {"purpose": str, "note": str, "controller_versions": list, "payload_sha256": str, "level": str, "authors": list,
             "licence": str, "source": str, "short": str, "facts": dict,
             "fault": dict}
MAX_FACTS, MAX_NAME, MAX_VALUE, MAX_FAULT = 6, 20, 40, 24


def validate_manifest(d: dict, origin: str = "manifest") -> None:
    """Raise ManifestError unless every field can be used as it is."""
    if d.get("kind") != "firmware":
        raise ManifestError(f"{origin}: unknown kind {d.get('kind')!r}")
    for key, kind in _FIRMWARE.items():
        if not isinstance(d.get(key), kind) or (kind is str and not d[key]):
            raise ManifestError(f"{origin}: field {key!r} missing or not a {kind.__name__}")
    for key, kind in _OPTIONAL.items():
        if key in d and not isinstance(d[key], kind):
            raise ManifestError(f"{origin}: field {key!r} is not a {kind.__name__}")
    for key in ("limitations", "revisions", "controller_versions", "authors"):
        if any(not isinstance(x, str) for x in d.get(key, [])):
            raise ManifestError(f"{origin}: field {key!r} must hold texts")
    facts = d.get("facts", {})
    if len(facts) > MAX_FACTS or any(not isinstance(v, str) or not 0 < len(k) <= MAX_NAME or not 0 < len(v) <= MAX_VALUE
                                     for k, v in facts.items()):
        raise ManifestError(f"{origin}: field 'facts' must hold up to {MAX_FACTS} short texts")
    if "fault" in d:
        fault = d["fault"]
        if fault.keys() != {"text", "fixed_in"} or not isinstance(fault["text"], str) or not 0 < len(fault["text"]) <= MAX_FAULT:
            raise ManifestError(f"{origin}: field 'fault' must hold a text of up to {MAX_FAULT} letters and the version it is fixed in")
        try:
            version_key(fault["fixed_in"])
        except (ValueError, TypeError, AttributeError) as e:
            raise ManifestError(f"{origin}: fixed_in {fault['fixed_in']!r} is not a version") from e
    for key in ("version", "minimum_manager_version"):
        try:
            version_key(d[key])
        except ValueError as e:
            raise ManifestError(f"{origin}: {key} {d[key]!r} is not a version") from e
    if not safe_relative(d["path"]):
        raise ManifestError(f"{origin}: unsafe path {d['path']!r}")
    if not re.fullmatch(r"[\w.-]+", d["id"]) or d["id"].startswith("."):
        raise ManifestError(f"{origin}: id {d['id']!r} is not a plain name")
    for key in ("sha256", "payload_sha256"):
        if key in d and not re.fullmatch(r"[0-9a-f]{64}", d[key]):
            raise ManifestError(f"{origin}: invalid SHA-256 in {key!r}")
    if d.get("level", SIMULATED) not in (PROVEN, SIMULATED):
        raise ManifestError(f"{origin}: unknown level {d['level']!r}")


def same_content(a: dict, b: dict) -> bool:
    """Two manifests pin the same firmware: the same file, or files that differ only in their header."""
    return a["sha256"] == b["sha256"] or a.get("payload_sha256", "") == b.get("payload_sha256")
