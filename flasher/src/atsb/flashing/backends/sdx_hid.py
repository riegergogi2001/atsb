"""USB HID programming backend for the SD8/SD16 update mode.

The update mode is permanent in the stagebox and is never written by this backend, which is what
makes an interrupted programming recoverable. It has no read command: content cannot be backed up
nor read back, only acknowledged block by block.
"""
from __future__ import annotations

import struct

from ...core.errors import ManagerError
from ...devices.base import DetectedDevice
from ..base import Image, Progress, WriteReport
from . import sdx_protocol as p
from .hid_blocks import BlockHidBackend, HidApi

# The (vendor, product) ids of the boards whose memory sdx_protocol.py was measured on, revision A of the SD8 and SD16. Another
# board can need another page order or length: it takes a measurement and a line here, not only a box.json that says "supported".
MEASURED = frozenset({(0x1397, 0x00D5)})


class SdxHidBackend(BlockHidBackend):
    id = "sdx-usb-hid"
    image_format = "xilinx-bit"
    image_suffix = ".bit"
    needs_official = False

    def _open_usb(self):            # HidApi by its name in this module: the tests put a simulated box there
        return HidApi(self._ids)

    def payload(self, data: bytes) -> bytes:
        try:
            return p.strip_bit_header(data)
        except (IndexError, struct.error) as e:
            raise ValueError("truncated .bit file") from e

    def validate(self, device: DetectedDevice, image: Image) -> None:
        """Raise ManagerError unless the image is for this box and its FPGA, and not longer than what was proven on it."""
        self._require_board(device, image, MEASURED)
        revision = device.revision
        idcode = p.xilinx_idcode(image.fpga)
        if idcode is None or idcode != revision.fpga_idcode:
            raise ManagerError("WRONG_PACKAGE", f"IDCODE {idcode and hex(idcode)}, "
                                                f"expected {revision.fpga_idcode and hex(revision.fpga_idcode)}")
        n = len(p.fpga_pages(image.fpga))
        if n > (revision.max_pages or 0):
            raise ManagerError("WRONG_PACKAGE", f"{n} pages, at most {revision.max_pages} are proven")
        if image.controller is not None and len(image.controller) != p.CONTROLLER_SIZE:
            raise ManagerError("FACTORY_FILE_INVALID", "controller size")

    def program(self, device: DetectedDevice, image: Image, progress: Progress) -> WriteReport:
        """Write the image, then the controller if there is one, and restart the box. The order of the pages protects them from a
        fault of the board: sdx_protocol.py."""
        self.validate(device, image)
        jobs = [("Writing firmware", pg, d) for pg, d in p.send_order(p.fpga_pages(image.fpga))]
        if image.controller is not None:
            jobs += [("Writing controller firmware", pg, d) for pg, d in p.controller_pages(image.controller)]
        return self._write_blocks(device, jobs, progress, restart=True)
