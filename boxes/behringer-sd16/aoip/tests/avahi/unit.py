# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The firmware on the network of a container: carries datagrams between its UDP ports and the program control_server (argument)."""
import select
import socket
import subprocess
import sys
import time

# The address that tests/platform.c gives the unit. There is no default route.
HERE = socket.inet_aton("169.254.7.9")
program = subprocess.Popen([sys.argv[1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
sockets = {}
for port in (4440, 4455, 5353, 8700, 8800):
    sockets[port] = s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, HERE)
    s.bind(("", port))
sockets[5353].setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("224.0.0.251") + HERE)
start = time.monotonic()


def give(port, address, data):
    if port == 5353 and data and data[2] & 0x80:
        return                                   # responses go to the receive part in the unit
    ms = int((time.monotonic() - start) * 1000) + 1
    program.stdin.write(f"{ms} {port} {address[0]} {address[1]} {data.hex() or '-'}\n")
    while (line := program.stdout.readline().strip()) != ".":
        ip, target, source, content = line.split()[:4]      # the fifth is the port that it left through: A, there is no other one here
        sockets[int(source)].sendto(bytes.fromhex(content), (ip, int(target)))


while True:
    for s in select.select(list(sockets.values()), [], [], 0.05)[0]:
        data, address = s.recvfrom(2048)
        give(s.getsockname()[1], address, data)
    give(5353, ("169.254.7.9", 5353), b"")
