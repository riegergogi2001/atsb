# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# Changes: Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""USB HID transport of the boxes that take their firmware in confirmed blocks of 2 KB (sdx_protocol.py).

What the SD8, SD16 and S32 have in common: finding the unit, opening the one that was identified, sending a block until it is
confirmed. Which blocks a box may get, in which order, and how a write ends is the matter of its own backend.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from typing import Protocol

from ...core.errors import ManagerError
from ...devices.base import DetectedDevice, RawDevice
from ..base import Image, Progress, WriteReport
from . import sdx_protocol as p

log = logging.getLogger(__name__)

ATTEMPTS = 4


class HidHandle(Protocol):
    """An open USB HID device, as the hidapi module gives it."""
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


class BlockHidBackend:
    """Base of the backends of these boxes. `api`: replaced by a simulated one in tests."""

    def __init__(self, usb_ids: frozenset[tuple[int, int]], api=None, sleep=time.sleep):
        self._ids, self._api = usb_ids, api
        self._sleep = sleep
        self._sent = False         # the current write has sent at least one report

    @property
    def api(self):
        """The USB library, opened at the first use."""
        if self._api is None:
            self._api = self._open_usb()
        return self._api

    def scan(self) -> list[RawDevice]:
        """The devices of this protocol that are connected now, each once."""
        seen: dict[bytes, RawDevice] = {}
        for i in self.api.enumerate():
            seen[i["path"]] = RawDevice(i["path"], i["vendor_id"], i["product_id"], i.get("product_string") or "",
                                        i.get("serial_number") or "", i.get("manufacturer_string") or "")
        return list(seen.values())

    def _open_usb(self):
        """The USB library, looked up when the first scan needs it."""
        return HidApi(self._ids)

    @staticmethod
    def _require_board(device: DetectedDevice, image: Image, boards: frozenset[tuple[int, int]]) -> None:
        """Raise ManagerError unless the image was made for this model and revision, and its board is one of `boards`: the (vendor,
        product) ids the backend was made for, whatever a box.json calls supported."""
        revision, usb = device.revision, (device.raw.vid, device.raw.pid)
        if not revision or not revision.supported or device.raw.pid != revision.usb_pid or usb not in boards:
            raise ManagerError("UNSUPPORTED_DEVICE", f"usb {usb[0]:04x}:{usb[1]:04x}")
        image.require_target(device)

    def _write_blocks(self, device: DetectedDevice, jobs: Sequence[tuple[str, int, bytes]], progress: Progress, *,
                      restart: bool) -> WriteReport:
        """Send `jobs`, (label, block number, data), in their order. `restart`: end with the command that lets the box start what
        was written; without it, the box stays in its update mode until its next power cycle."""
        h = self._open(device)
        retries = 0
        self._sent = False
        try:
            for i, (label, number, data) in enumerate(jobs):
                progress(i, len(jobs), label)
                retries += self._write_page(h, number, data)
            progress(len(jobs), len(jobs), "Restarting the stagebox" if restart else "Finishing")
            if restart:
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
