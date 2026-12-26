#!/bin/sh
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# In a container that shares the network of the one with unit.py (a Docker network without a way out carries no multicast): Avahi must find the unit, its two services and its 16 channels, with address and port, a multicast flow that is
# made, and
# the port found must answer with the name of the unit.
set -e
mkdir -p /run/dbus && dbus-daemon --system && avahi-daemon -D
sleep 3
for service in arc:4440:1 cmc:8800:1 chan:4455:16; do
    kind=${service%%:*}; rest=${service#*:}
    avahi-browse -rpt "_netaudio-$kind._udp" > "/tmp/$kind"
    found=$(grep "^=" "/tmp/$kind" | grep -c ";SD16-a00bff.local;169.254.7.9;${rest%:*};" || true)
    echo "avahi: $kind: $found of ${rest#*:} records resolved"
    [ "$found" = "${rest#*:}" ] || { cat "/tmp/$kind"; exit 1; }
done
grep "^=" /tmp/chan | head -1
python3 - <<'P'
import socket
import subprocess
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
s.sendto(bytes.fromhex("2809000a000110020000"), ("169.254.7.9", 4440))
answer = s.recv(2048)
assert answer[10:] == b"SD16-a00bff\0", answer
print("avahi: the port found answers with the name of the unit")
flow = "2809 0040 0001 2201 0000 0101 0010 0000 0008 0002 00000000 00000000 0000 0004 0001 0002 0003 0004 002c 0000 0a00" + "00" * 14 + "0001 0000"
s.sendto(bytes.fromhex(flow), ("169.254.7.9", 4440))
answer = s.recv(2048)
assert answer[8:].hex() == "0001000100000008", answer
found = subprocess.run(["avahi-browse", "-rpt", "_netaudio-bund._udp"], capture_output=True, text=True, check=True).stdout
record = [line for line in found.splitlines() if line.startswith("=")]
assert len(record) == 1 and ";SD16-a00bff.local;169.254.7.9;4321;" in record[0] and '"id=8"' in record[0] and '"a.0=239.255.' in record[0], found
print("avahi: the multicast flow is found")
P
