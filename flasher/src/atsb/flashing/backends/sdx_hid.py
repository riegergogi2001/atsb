"""USB HID programming backend for the SD8/SD16 update mode.

The update mode is permanent in the stagebox and is never written by this backend, which is what
makes an interrupted programming recoverable. It has no read command: content cannot be backed up
nor read back, only acknowledged block by block.
"""
from __future__ import annotations

import logging
import struct
import time
from typing import Protocol

from ...core.errors import ManagerError
from ...devices.base import DetectedDevice, RawDevice
from ..base import Image, Progress, WriteReport
from . import sdx_protocol as p

log = logging.getLogger(__name__)

ATTEMPTS = 4
# The (vendor, product) ids of the boards whose memory sdx_protocol.py was measured on, revision A of the SD8 and SD16. Another
# board can need another page order or length: it takes a measurement and a line here, not only a box.json that says "supported".
MEASURED = {(0x1397, 0x00D5)}


class HidHandle(Protocol):
    def write(self, data) -> int: ...
    def read(self, size: int, timeout_ms: int = 0): ...
    def get_product_string(self) -> str: ...
    def get_serial_number_string(self) -> str: ...
    def close(self) -> None: ...


class HidApi:
    """Thin wrapper over the hidapi module, replaced by a simulated stagebox in tests."""

    def __init__(self, usb_ids: frozenset[tuple[int, int]]):
        try:
            import hid
        except ImportError as e:
            raise ManagerError("USB_SUPPORT_MISSING", str(e)) from e
        self._hid, self._ids = hid, sorted(usb_ids)

    def enumerate(self) -> list[dict]:
        return [i for vid, pid in self._ids for i in self._hid.enumerate(vid, pid)]

    def open(self, path: bytes) -> HidHandle:
        h = self._hid.device()
        h.open_path(path)
        return h


class SdxHidBackend:
    id = "sdx-usb-hid"
    image_format = "xilinx-bit"
    image_suffix = ".bit"

    def __init__(self, usb_ids: frozenset[tuple[int, int]], api=None, sleep=time.sleep):
        self._ids, self._api = usb_ids, api
        self._sleep = sleep
        self._sent = False         # the current write has sent at least one report

    @property
    def api(self):
        if self._api is None:
            self._api = HidApi(self._ids)
        return self._api

    def scan(self) -> list[RawDevice]:
        seen: dict[bytes, RawDevice] = {}
        for i in self.api.enumerate():
            seen[i["path"]] = RawDevice(i["path"], i["vendor_id"], i["product_id"], i.get("product_string") or "",
                                        i.get("serial_number") or "", i.get("manufacturer_string") or "")
        return list(seen.values())

    def payload(self, data: bytes) -> bytes:
        try:
            return p.strip_bit_header(data)
        except (IndexError, struct.error) as e:
            raise ValueError("truncated .bit file") from e

    def validate(self, device: DetectedDevice, image: Image) -> None:
        revision = device.revision
        if not revision or not revision.supported or device.raw.pid != revision.usb_pid or \
                (device.raw.vid, device.raw.pid) not in MEASURED:
            raise ManagerError("UNSUPPORTED_DEVICE", f"pid {device.raw.pid:04x}")
        image.require_target(device)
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
        self.validate(device, image)
        h = self._open(device)
        jobs = [("Writing firmware", pg, d) for pg, d in p.send_order(p.fpga_pages(image.fpga))]
        if image.controller is not None:
            jobs += [("Writing controller firmware", pg, d) for pg, d in p.controller_pages(image.controller)]
        retries = 0
        self._sent = False
        try:
            for i, (label, number, data) in enumerate(jobs):
                progress(i, len(jobs), label)
                retries += self._write_page(h, number, data)
            progress(len(jobs), len(jobs), "Restarting the stagebox")
            try:
                self._send(h, p.FINISH)
            except ManagerError as e:     # everything is written; the unit may drop off the bus early
                log.warning("restart command not confirmed: %s", e)
        except ManagerError as e:
            # One report counts as a change: that the stagebox waits for a whole block before it erases is not proven.
            if self._sent:
                raise
            raise ManagerError("NO_DEVICE", e.detail, what="The USB connection was lost before anything was sent.") from e
        finally:
            h.close()
        log.info("%d blocks confirmed, %d retries", len(jobs), retries)
        return WriteReport(len(jobs), retries, False,
                           f"{len(jobs)} blocks confirmed, {retries} retries; the memory cannot be read")

    # -- internals ---------------------------------------------------------------------------

    def _open(self, device: DetectedDevice) -> HidHandle:
        """Open the unit that was identified, and check it is still the same one."""
        matches = [r for r in self.scan() if (r.vid, r.pid, r.serial, r.product) == (
            device.raw.vid, device.raw.pid, device.raw.serial, device.raw.product)]
        if not matches:
            raise ManagerError("NO_DEVICE", "the identified unit is gone")
        if len(matches) > 1:
            raise ManagerError("MULTIPLE_DEVICES", "several units share the same identification")
        try:
            h = self.api.open(matches[0].path)
        except OSError as e:
            raise ManagerError("DEVICE_BUSY", str(e)) from e
        try:
            product, serial = h.get_product_string() or "", h.get_serial_number_string() or ""
        except (OSError, ValueError) as e:
            h.close()
            raise ManagerError("NO_DEVICE", f"no identification: {e}") from e
        if product != device.raw.product or serial != device.raw.serial:
            h.close()
            raise ManagerError("NO_DEVICE", f"opened {product!r}, expected {device.raw.product!r}")
        return h

    def _send(self, h: HidHandle, report: bytes) -> None:
        for _ in range(3):
            try:
                written = h.write(list(report))
                self._sent = self._sent or written > 0
                if written == len(report):
                    return
            except (OSError, ValueError) as e:
                raise ManagerError("DEVICE_LOST", str(e)) from e
            self._sleep(0.2)
        raise ManagerError("DEVICE_LOST", "USB write refused")

    def _acknowledged(self, h: HidHandle, number: int) -> bool:
        for _ in range(3):
            try:
                r = h.read(64, 2000)
            except (OSError, ValueError) as e:
                raise ManagerError("DEVICE_LOST", str(e)) from e
            if r and p.is_ack(bytes(r), number):
                return True
        return False

    def _write_page(self, h: HidHandle, number: int, data: bytes) -> int:
        """Write one page. Returns the number of retries it took."""
        reports = p.page_reports(number, data)
        try:
            for attempt in range(ATTEMPTS):
                for r in reports:
                    self._send(h, r)
                if self._acknowledged(h, number):
                    log.debug("page 0x%04x confirmed", number)
                    return attempt
                log.warning("page 0x%04x not confirmed (attempt %d)", number, attempt + 1)
        except ManagerError as e:
            e.detail = f"page 0x{number:04x}: {e.detail}"
            raise
        raise ManagerError("COMM_TIMEOUT", f"page 0x{number:04x}, {ATTEMPTS} attempts")
