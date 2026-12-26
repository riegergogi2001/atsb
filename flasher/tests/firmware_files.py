# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Placeholder firmware files for the tests of the one-click choices. No real image and no manufacturer content."""
from hashlib import sha256

from conftest import placeholder_bit
from atsb.operations.choices import versions_for
from atsb.operations.package_maker import make_package

SD16 = {"device": "behringer-sd16", "revision": "A", "controller": "03.00"}
IMAGES = {"ATSB for SoundGrid": bytes(range(255, -1, -1)), "Second": bytes(range(1, 256)) + b"\0", "Third": b"\x55\xaa" * 128}


def choices_for(services, definition):
    """What the cards show at first: the newest version of every firmware."""
    return [versions[0] for versions in versions_for(services, definition)]


def make(services, folder, name="ATSB for SoundGrid", version="1.2.0", **changes):
    """Add a local package made of a placeholder image, an own one for every name. Returns it."""
    digest = sha256(name.encode())
    bit = folder / f"{name if name in IMAGES else digest.hexdigest()[:12]}-{version}.bit"
    bit.write_bytes(placeholder_bit(IMAGES.get(name) or digest.digest() * 8))
    return make_package(services, bit, **({"name": name, "version": version, "purpose": f"For {name}",
                                           "note": f"Note of {name}"} | SD16 | changes))
