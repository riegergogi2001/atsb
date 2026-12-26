"""Programming backend interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

from ..core.errors import ManagerError
from ..devices.base import DetectedDevice, RawDevice

Progress = Callable[[int, int, str], None]   # done, total, current operation


@dataclass(frozen=True)
class WriteReport:
    blocks: int              # blocks acknowledged by the stagebox
    retries: int
    read_back: bool          # the memory was read again and is equal. False: this box has no way to read it, never "it differs"
    detail: str


@dataclass(frozen=True)
class Image:
    """Data ready for a backend. `controller` is only ever an unmodified manufacturer file. `official` is one too, but it is never sent: a
    backend with `needs_official` reads from it in which form the box takes a program.

    `made_for` has no default on purpose: models share USB identifiers and FPGA, so an image that does not
    say which (device id, revision id) it is for must not exist."""
    fpga: bytes = field(repr=False)         # what FlashBackend.payload returned, or the FPGA part of an official update
    made_for: frozenset[tuple[str, str]]
    controller: bytes | None = field(default=None, repr=False)          # contents never get into a log or an error text
    official: bytes | None = field(default=None, repr=False)

    def require_target(self, device: DetectedDevice) -> None:
        """Raise ManagerError unless this image was made for exactly this model and revision."""
        found = device.definition and device.revision and (device.definition.id, device.revision.id)
        if found not in self.made_for:
            raise ManagerError("WRONG_PACKAGE", f"image for {sorted(self.made_for)}, connected: {found}")


class FlashBackend(Protocol):
    """One USB protocol. Listed in backends/__init__.py; everything else about a box is in its definition."""
    id: str                  # `backend` of the box definitions and manifests
    image_format: str        # `format` of the manifests
    image_suffix: str        # of the image files the user selects, for example ".bit"
    needs_official: bool     # our firmware can be written only with the official update on this computer: `Image.official`

    def __init__(self, usb_ids: frozenset[tuple[int, int]]):
        """`usb_ids`: the (vendor, product) pairs of the boxes that name this backend. No other device is looked at."""

    def scan(self) -> list[RawDevice]: ...

    def payload(self, data: bytes) -> bytes:
        """What is sent of an image file, without a header that only describes it. Raise ValueError if it is no image."""

    def validate(self, device: DetectedDevice, image: Image) -> None:
        """Raise ManagerError if the image must not be sent to this device. Touches nothing."""

    def program(self, device: DetectedDevice, image: Image, progress: Progress) -> WriteReport:
        """Write the image. To return means that everything is written. Raise ManagerError for anything else: a block that is
        not acknowledged, a lost box, and VERIFY_FAILED if the memory is read again and differs. Its `modified` text is
        NOTHING_CHANGED only if nothing was sent."""
