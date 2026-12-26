# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Which ports of a computer count as a cable. No test looks at the real ones."""
from types import SimpleNamespace

import pytest

from atsb.platform import networks
from PySide6.QtNetwork import QHostAddress, QNetworkInterface as N

LISTING = "Hardware Port: USB LAN\nDevice: en7\nEthernet Address: x\n\nHardware Port: Wi-Fi\nDevice: en0\n\nHardware Port: Bridge\nDevice: bridge0\n"
REAL = networks.ports


def port(name, kind=N.Ethernet, mac="00:11:22:33:44:55", flags=N.IsUp | N.IsRunning, address="203.0.113.5", prefix=24):
    entry = SimpleNamespace(ip=lambda: QHostAddress(address), prefixLength=lambda: prefix)
    return SimpleNamespace(name=lambda: name, humanReadableName=lambda: name, type=lambda: kind, flags=lambda: flags, hardwareAddress=lambda: mac,
                           addressEntries=lambda: [entry])


@pytest.mark.parametrize("found, cable", [
    (port("en7"), True), (port("en0", N.Wifi), False), (port("feth12"), False), (port("bridge0"), False), (port("en7", mac="7e:11:22:33:44:55"), False),
    (port("utun3", N.Unknown, "", N.IsUp | N.IsRunning | N.IsPointToPoint), False)])
def test_only_a_real_wired_port_is_a_cable(monkeypatch, found, cable):
    monkeypatch.setattr(networks, "_known_ports", lambda: networks.mac_port_names(LISTING))
    monkeypatch.setattr(networks, "QNetworkInterface", SimpleNamespace(allInterfaces=lambda: [found], IsRunning=N.IsRunning, IsLoopBack=N.IsLoopBack,
                                                                      IsPointToPoint=N.IsPointToPoint, Ethernet=N.Ethernet))
    p, = REAL()
    assert p.cable is cable and str(p.addresses[0]) == "203.0.113.5/24"
    assert p.name == {"en7": "USB LAN", "en0": "Wi-Fi", "bridge0": "Bridge"}.get(p.id, p.id)
