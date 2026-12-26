# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""USB HID programming backend for the update mode of the Behringer S32 with a Lattice FPGA.

The blocks travel as with the SD8 and SD16 (hid_blocks.py), but nothing of their page order or of their length limit applies: both
come from a fault of their Xilinx board. The update mode itself, blocks 0 to 3, is never written.

A write ends without the start command that the official updater sends. A real S32 obeyed it, and it also started without it, after USB
out and the power off and on. Without it, no firmware starts by itself with loudspeakers connected, and the box stays in its update
mode, ready for a repeat, until its owner has read what comes next.
"""
from __future__ import annotations

from ...core.errors import ManagerError
from ...devices.base import DetectedDevice
from ..base import Image, Progress, WriteReport
from . import s32_image
from . import sdx_protocol as p
from .hid_blocks import BlockHidBackend

# The one update mode this was seen with. The Midas DL32 gets the same FPGA image under another vendor, the S32 with a Xilinx FPGA has
# another product id: whatever a box.json says, neither is written from here.
SEEN = frozenset({(0x1397, 0x00F7)})


class S32HidBackend(BlockHidBackend):
    """`Image.fpga` is a whole S32 image file, or the bitstream of the official update with its `controller` program."""
    id = "s32-usb-hid"
    image_format = "atsb-s32-image"
    image_suffix = ".s32image"
    needs_official = True

    def payload(self, data: bytes) -> bytes:
        """The file itself: its list of parts decides where everything goes, so it belongs to what is pinned."""
        s32_image.read(data)
        return data

    def validate(self, device: DetectedDevice, image: Image) -> None:
        """Raise ManagerError unless this is the S32 that was seen, and all parts of the image fit it. A file may be looked at without the
        official update; `program` refuses it then."""
        self._require_board(device, image, SEEN)
        revision = device.revision
        if f"{device.definition.id}/{revision.id}" != s32_image.TARGET or revision.fpga_idcode != s32_image.IDCODE:
            raise ManagerError("WRONG_PACKAGE", f"images are for {s32_image.TARGET}")
        self._parts(image)

    def program(self, device: DetectedDevice, image: Image, progress: Progress) -> WriteReport:
        """Write all parts in the order of the image, and leave the box in its update mode."""
        self.validate(device, image)
        if image.controller is None and image.official is None:
            raise ManagerError("ORIGINAL_NEEDED")
        jobs = [("Writing firmware" if part.first >= p.FPGA_PAGE_BASE else "Writing controller firmware", number, data)
                for part in self._parts(image) for number, data in part.blocks()]
        return self._write_blocks(device, jobs, progress, restart=False)

    @staticmethod
    def _parts(image: Image) -> list[s32_image.Part]:
        """What goes where, in the form for sending if the image has what that takes. Raise ManagerError if anything of it is wrong."""
        try:
            if image.controller is None:
                parts = s32_image.read(image.fpga)
                if image.official is None:
                    return parts
                parts = s32_image.for_sending(parts, image.official)
                s32_image.check(parts, sending=True)
                return parts
            if len(image.controller) != p.CONTROLLER_SIZE:
                raise ValueError("controller size")
            parts = s32_image.single(image.fpga, image.controller)
            s32_image.check(parts, sending=True)
            return parts
        except ValueError as e:
            raise ManagerError("WRONG_PACKAGE", str(e)) from e
