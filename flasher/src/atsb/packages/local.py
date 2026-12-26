# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Firmware packages added on this computer: a folder with one manifest and one image per package.

They have the schema and the checks of those of the program and are always marked as local. The folder is read again each
time, so a package that was added, changed or removed is seen at once. A bad manifest is set aside and reported: it must
not stop the program, which holds the way back to a working stagebox.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes, write_bytes, write_json
from .manifest import ManifestError, same_content, validate_manifest
from .package import Package

log = logging.getLogger(__name__)


class Owners:
    """Which box each known image belongs to. Models can share FPGA and USB identifiers: nothing else would notice that an image
    is declared for two of them."""

    def __init__(self, devices: dict[str, str] | None = None):
        self._devices = dict(devices or {})     # {SHA-256 of a file or of its payload: device id}

    def copy(self) -> "Owners":
        return Owners(self._devices)

    def other(self, package: Package) -> str | None:
        """Take the image of `package` for its device, or return the other device that has it already."""
        hashes = [package.data[k] for k in ("sha256", "payload_sha256") if k in package.data]
        for h in hashes:
            if self._devices.get(h, package.device) != package.device:
                return self._devices[h]
        self._devices.update(dict.fromkeys(hashes, package.device))
        return None


class LocalPackages:
    def __init__(self, folder: Path):
        self.folder = folder
        self._reported: dict[str, str] = {}

    def read(self, owners: Owners) -> tuple[list[Package], dict[str, str]]:
        """(packages, {manifest name: problem}). `owners` knows the images of the program: one image is never accepted for a
        second model."""
        owners, packages, problems = owners.copy(), [], {}
        for path, found in self._manifests():
            if isinstance(found, str):
                problems[path.name] = found
            elif owner := owners.other(found):
                problems[path.name] = f"this image is already pinned for {owner}"
            else:
                packages.append(found)
        if problems != self._reported:                  # read every few seconds: logged once
            self._reported = problems
            for name, problem in problems.items():
                log.warning("local package %s refused: %s", name, problem)
        return packages, problems

    def _manifests(self):
        """(path, package, or the reason why it is refused) of every manifest in the folder."""
        for path in sorted(self.folder.glob("*.json")):
            try:
                yield path, self.load(path)
            except (OSError, ValueError, AttributeError) as e:
                yield path, str(e)

    @staticmethod
    def load(manifest: Path) -> Package:
        """The package of a manifest anywhere on this computer. Raise ValueError, AttributeError or OSError if it is none."""
        d = json.loads(manifest.read_text("utf-8"))
        validate_manifest(d, manifest.name)
        return Package(d, manifest.parent, local=True)

    def save(self, manifest: dict, image: bytes, embedded: list[Package], replace=False) -> Package:
        """Store a package under its id. The image first: a manifest without its image is refused, not misread.

        One name and version is one content: other content is refused, against those of the program (`embedded`) always, against
        local ones unless `replace` is set. The id of a firmware of the program is only for the same content."""
        validate_manifest(manifest)
        suffix = Path(manifest["path"]).suffix.lower()
        if suffix in ("", ".json"):
            raise ManifestError(f"{manifest['id']}: {manifest['path']!r} is no image file")
        d = manifest | {"path": f"{manifest['id']}{suffix}"}
        if len(image) != d["size"] or sha256_bytes(image) != d["sha256"]:
            raise ManagerError("PACKAGE_INVALID", f"{d['id']}: size or SHA-256",
                               what="The firmware file does not match its manifest.")
        whole = {(p.device, p.data["short"]): p.name for p in embedded if "short" in p.data}

        def same_version(p):                # also under the short name of a firmware of the program: they share one row
            one, two = (whole.get((d["device"], name), name) for name in (p.name, d["name"]))
            return (one, p.device, p.version) == (two, d["device"], d["version"]) and not same_content(p.data, d)

        earlier = {path: p for path, p in self._manifests() if isinstance(p, Package) and same_version(p)}
        if any(map(same_version, embedded)) or earlier and not replace:
            raise ManagerError("PACKAGE_INVALID", f"{d['id']}: same version, other content",
                               what=f"{d['name']} {d['version']} exists already, with other content.",
                               next_steps="Give the new file another version." + (
                                   " To replace the earlier one on purpose, use make-package with --replace." if earlier
                                   else ""))
        package, manifest_file = Package(d, self.folder, local=True), self.folder / f"{d['id']}.json"
        same_id = [p for p in embedded if p.id == d["id"] and not same_content(p.data, d)]
        same_id += [p for path, p in self._manifests() if path == manifest_file and isinstance(p, Package)]
        for p in same_id:
            if (p.name, p.device, p.version) != (d["name"], d["device"], d["version"]):
                raise ManagerError("PACKAGE_INVALID", f"{d['id']}: id is taken",
                                   what=f"Another package, {p.label} for {p.device}, has the same id {d['id']}.",
                                   next_steps="Give the new package another id in its manifest.")
        write_bytes(package.file, image)
        write_json(manifest_file, d)
        for path, p in earlier.items():             # one that came from elsewhere, under another id
            for old in {path, p.file} - {manifest_file, package.file}:
                old.unlink(missing_ok=True)
        log.info("local package %s saved, SHA-256 %s", d["id"], d["sha256"])
        return package
