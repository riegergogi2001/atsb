# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Takes firmware files into the data folder: a package from elsewhere, an image that the program knows by its hash, or an
image that somebody built, for which the manifest is made here.

Every image goes through the checks of a write (model, image format, size), so a package that could never be written is
refused here. Nothing is written to a stagebox, and nothing of a package but its manifest and its image is read."""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

from .. import __version__
from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes
from ..devices.base import DetectedDevice, DeviceDefinition, HardwareRevision, RawDevice
from ..flashing.base import Image
from ..packages.local import LocalPackages
from ..packages.manifest import ManifestError
from ..packages.package import Package

MAX_FILE = 64 << 20


def make_package(services, bit: Path, *, name: str, version: str, device: str, revision: str, purpose: str,
                 controller: str = "", note: str = "", validation: str = "", replace: bool = False) -> Package:
    """Make the manifest of an image and store both as a local package. `controller`: only for this version of the original
    controller, else for all that the box accepts. `replace`: also over other content with the same version."""
    if not _slug(name) or not purpose.strip():
        raise _invalid("The name needs a letter or digit, and the purpose a text.")
    definition = next((d for d in services.registry.devices if d.id == device), None)
    data = _read(bit)
    manifest = {
        "kind": "firmware", "id": f"{_slug(f'{name}-{device}')}-{version}", "name": name, "version": version, "purpose": purpose,
        "device": device, "revisions": [revision], **({"controller_versions": [controller]} if controller else {}),
        "backend": definition.backend if definition else "", "minimum_manager_version": __version__,
        "build": {"name": bit.name, "commit": "local", "date": date.today().isoformat()},
        "redistribution": "Local package: not part of a release.",
        "validation": validation or "Not stated.", "limitations": [note] if note else [], "note": note}
    return _store(services, manifest, data, replace)


def recognise(services, file: Path, wanted=None) -> Package | None:
    """Store the package the user selected: a manifest (.json) with its image beside it, or only an image if its manifest lies
    beside it or the program knows it. None: an image without any manifest, for which make_package needs the words of the user.
    `wanted`: the card (Choice) it was selected for; a package for another one is refused."""
    if file.suffix.lower() != ".json":
        data = _read(file)
        if manifest := _known_manifest(services, data):
            _require_wanted(manifest, wanted)
            return _store(services, manifest, data)
        if not file.with_suffix(".json").is_file():
            return None
    try:
        source = LocalPackages.load(file.with_suffix(".json"))
    except (OSError, ValueError, AttributeError) as e:
        raise ManagerError("PACKAGE_INVALID", str(e)) from e
    if file.suffix.lower() != ".json" and source.file != file:
        raise _invalid(f"The manifest beside {file.name} belongs to another image.")
    _require_wanted(source.data, wanted)
    _require_size(source.file)
    return _store(services, source.data, source.read())


def _known_manifest(services, data: bytes) -> dict | None:
    """Manifest of an image that is known already: by its hash, or by that of its payload if somebody built the same again."""
    digest = sha256_bytes(data)
    packages = services.registry.firmware + services.registry.local_firmware()[0]
    if found := next((p for p in packages if p.sha256 == digest), None):
        return found.data
    for p in services.registry.firmware:
        try:
            same = sha256_bytes(services.backends[p.backend].payload(data)) == p.data.get("payload_sha256")
        except ValueError:
            continue
        if same:
            return p.data
    return None


def _require_wanted(manifest: dict, wanted) -> None:
    if wanted and (manifest["name"], manifest["device"]) != (wanted.name, wanted.device):
        raise ManagerError("PACKAGE_INVALID", f"{manifest['name']} for {manifest['device']}",
                           what=f"The selected package is “{manifest['name']}” for {manifest['device']}, not “{wanted.name}” "
                                f"for {wanted.device}.")


def _store(services, manifest: dict, data: bytes, replace=False) -> Package:
    """The one way into the data folder: the checks of a write for every revision it names, then the copy."""
    name = manifest["name"]
    if services.registry.reserved_name(name):
        raise _invalid(f"A package cannot have the name “{name}”.")
    payload_sha256 = check_image(services, manifest, data)
    backend = next(services.backends[d.backend] for d in services.registry.devices if d.id == manifest["device"])
    # What this computer found out replaces what a manifest from elsewhere claims.
    d = {k: v for k, v in manifest.items() if k != "level"} | {
        "format": backend.image_format, "path": f"{manifest['id']}{backend.image_suffix}", "size": len(data),
        "sha256": sha256_bytes(data), "payload_sha256": payload_sha256}
    if owner := services.registry.other_owner(Package(d, Path()), d["payload_sha256"]):
        raise _invalid(f"This image is known for {owner}. It is not accepted for another stagebox.")
    try:
        return services.registry.local.save(d, data, services.registry.firmware, replace)
    except ManifestError as e:
        raise _invalid(str(e)) from e


def check_image(services, manifest: dict, data: bytes) -> str:
    """The checks of a write for every revision that the manifest names, before the image is kept. Returns the SHA-256 of what would be
    sent. Raise ManagerError if it could never be written."""
    definition, revisions = _targets(services, manifest)
    backend = services.backends[definition.backend]
    try:
        payload = backend.payload(data)
    except ValueError as e:
        raise _invalid(f"The image cannot be read: {e}") from e
    image = Image(payload, frozenset((definition.id, r.id) for r in revisions))
    for r in revisions:
        version = next(iter(manifest.get("controller_versions") or definition.controller_versions or ()), None)
        unit = DetectedDevice(RawDevice(b"", definition.usb_vid, r.usb_pid, "", ""), definition, r, version)
        backend.validate(unit, image)
    return sha256_bytes(payload)


def _targets(services, manifest: dict) -> tuple[DeviceDefinition, tuple[HardwareRevision, ...]]:
    """The box and the revisions a manifest names. All of them must be supported by this program."""
    boxes = services.registry.devices
    definition = next((d for d in boxes if d.id == manifest["device"]), None)
    revisions = tuple(r for r in definition.supported_revisions if r.id in manifest["revisions"]) if definition else ()
    if not revisions or len(revisions) != len(set(manifest["revisions"])):
        known = ", ".join(f"{d.id} {r.id}" for d in boxes for r in d.supported_revisions)
        raise _invalid(f"Unknown or unsupported device and revision: {manifest['device']} {' '.join(manifest['revisions'])}. "
                       f"Supported: {known}.")
    accepted = definition.controller_versions
    if wrong := set(manifest.get("controller_versions", ())) - set(accepted or ()):
        raise _invalid(f"Controller {', '.join(sorted(wrong))} is not supported on this device: "
                       f"{', '.join(accepted or ()) or 'it does not report its version'}.")
    if manifest["backend"] != definition.backend:
        raise _invalid(f"The package is made for the USB protocol {manifest['backend']}, the stagebox has {definition.backend}.")
    return definition, revisions


def _require_size(file: Path) -> None:
    """Before it is read: a device or a pipe has no end."""
    if file.exists() and not file.is_file():
        raise _invalid("This is not a file.")
    if file.exists() and file.stat().st_size > MAX_FILE:
        raise _invalid("The file is too large for a firmware.")


def _read(file: Path) -> bytes:
    try:
        _require_size(file)
        return file.read_bytes()
    except OSError as e:
        raise _invalid(f"The file cannot be read: {e.strerror}.") from e


def _slug(text: str) -> str:
    """File name made of a name: accents dropped, everything else but letters and digits as a dash."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def _invalid(what: str) -> ManagerError:
    return ManagerError("PACKAGE_INVALID", what=what, next_steps="Correct the values or choose another file, then try again.")
