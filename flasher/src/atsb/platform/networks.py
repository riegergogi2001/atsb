# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The IPv4 networks this computer is in, and which of them may be searched without being asked for: only those on a cable."""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from ipaddress import IPv4Interface

from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

LOCAL_BIT = 0x02            # of the first byte of a hardware address: not given by a maker, so most often a VPN or a virtual machine


@dataclass(frozen=True)
class Port:
    """One network port with its IPv4 addresses. `id` is the name of the system, `name` the one people know. `cable`: a wired port
    of this computer. Wi-Fi, a VPN and everything virtual are not."""
    id: str
    name: str
    cable: bool
    addresses: tuple[IPv4Interface, ...]


def mac_port_names(listing: str) -> dict[str, str]:
    """{"en7": "USB LAN"} from the output of `networksetup -listallhardwareports`."""
    return {device: name for name, device in re.findall(r"Hardware Port: (.+)\nDevice: (\S+)", listing)}


def _known_ports() -> dict[str, str] | None:
    """The ports that macOS calls hardware, with their names. None on another system."""
    if sys.platform != "darwin":
        return None
    return mac_port_names(subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True, text=True,
                                         check=False).stdout)


def ports() -> list[Port]:
    known, out = _known_ports(), []
    for i in QNetworkInterface.allInterfaces():
        flags = i.flags()
        if not flags & QNetworkInterface.IsRunning or flags & QNetworkInterface.IsLoopBack:
            continue
        addresses = tuple(IPv4Interface(f"{e.ip().toString()}/{e.prefixLength()}") for e in i.addressEntries()
                          if e.ip().protocol() == QAbstractSocket.IPv4Protocol and 0 < e.prefixLength() < 32)
        if not addresses:
            continue
        made = int(i.hardwareAddress()[:2] or "2", 16) & LOCAL_BIT == 0
        cable = i.type() == QNetworkInterface.Ethernet and made and not flags & QNetworkInterface.IsPointToPoint and (
            known is None or i.name() in known and not i.name().startswith("bridge"))
        out.append(Port(i.name(), (known or {}).get(i.name()) or i.humanReadableName(), cable, addresses))
    return out
