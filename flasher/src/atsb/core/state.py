"""What this program did, per stagebox.

The installed firmware version cannot be read over USB, so the record kept here is the only
history available, and it is always presented as such.
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from .fsutil import read_json, write_json


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class State:
    def __init__(self, folder: Path):
        self._devices = folder / "devices.json"
        self._config = folder.parent / "config/settings.json"
        self._guard = threading.Lock()

    # status: writing -> written -> confirmed | startup_failed ; or interrupted
    def device(self, key: str, model: str | None = None) -> dict | None:
        """Record of one unit. With `model`, only if it is of that model: two makers may use the same serial number."""
        record = read_json(self._devices, {}).get(key)
        return record if record and record.get("model", model) == (model or record.get("model")) else None

    def only_device(self, model: str) -> dict | None:
        """Record of the only stagebox of this model ever written here. None if there are several: which of them is meant
        is not known before one is connected."""
        found = [r for r in read_json(self._devices, {}).values() if r.get("model") == model]
        return found[0] if len(found) == 1 else None

    def set_device(self, key: str, **values) -> None:
        all_ = read_json(self._devices, {})
        all_[key] = {**all_.get(key, {}), **values, "date": _now()}
        write_json(self._devices, all_)

    def restore_device(self, key: str, record: dict | None) -> None:
        """Put back an earlier record: nothing was written after all."""
        all_ = read_json(self._devices, {})
        all_.pop(key, None)
        write_json(self._devices, all_ | ({key: record} if record else {}))

    def setting(self, name: str, default=None):
        return read_json(self._config, {}).get(name, default)

    def set_setting(self, name: str, value) -> None:
        with self._guard:                   # the live side keeps addresses from its own thread
            all_ = read_json(self._config, {})
            all_[name] = value
            write_json(self._config, all_)
