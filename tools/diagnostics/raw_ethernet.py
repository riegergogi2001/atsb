# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""One Ethernet interface, whole frames in and out: BPF on macOS, a packet socket on Linux. Needs administrator rights.

Nothing is put in promiscuous mode: only what the interface receives anyway is seen. Python's standard library only.
"""
import errno
import os
import select
import socket
import struct
import sys
import time

ETHERTYPE = 0x8908                       # SoundGrid
MIN_FRAME = 60                           # shortest frame without its check sequence
# ioctl numbers of macOS, <net/bpf.h>
BIOCGBLEN, BIOCSETIF, BIOCIMMEDIATE = 0x40044266, 0x8020426c, 0x80044270
BIOCSHDRCMPLT, BIOCSSEESENT = 0x80044275, 0x80044277


def bpf_frames(buf):
    """The complete frames in what one read of a BPF device gives: each after a header, padded to 4 bytes."""
    at = 0
    while at + 18 <= len(buf):
        size, whole, head = struct.unpack_from('<IIH', buf, at + 8)
        if head < 18:
            return
        if size == whole and at + head + size <= len(buf):
            yield buf[at + head:at + head + size]
        at += (head + size + 3) & ~3


class Link:
    """The interface `name`, for SoundGrid frames. Raises OSError without the rights or the interface."""

    def __init__(self, name):
        if sys.platform == 'darwin':
            self.sock, self.fd = None, self._open_bpf(name)
        elif sys.platform.startswith('linux'):
            self.sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETHERTYPE))
            self.sock.bind((name, ETHERTYPE))
            self.fd = self.sock.fileno()
        else:
            raise OSError('raw Ethernet frames: macOS and Linux only')

    def _open_bpf(self, name):
        import fcntl
        for i in range(256):
            try:
                fd = os.open('/dev/bpf%d' % i, os.O_RDWR)
                break
            except OSError as e:
                if e.errno != errno.EBUSY:
                    raise
        else:
            raise OSError('no free BPF device')
        try:
            self.size = struct.unpack('I', fcntl.ioctl(fd, BIOCGBLEN, bytes(4)))[0]     # a read must ask for exactly this
            fcntl.ioctl(fd, BIOCSETIF, struct.pack('16s16x', name.encode()))
            for number, value in ((BIOCSHDRCMPLT, 1), (BIOCSSEESENT, 0), (BIOCIMMEDIATE, 1)):
                fcntl.ioctl(fd, number, struct.pack('I', value))
        except OSError:
            os.close(fd)
            raise
        return fd

    def send(self, frame):
        """Sends one frame, padded to the shortest length."""
        os.write(self.fd, frame.ljust(MIN_FRAME, b'\0'))

    def receive(self, seconds):
        """The SoundGrid frames that arrive within `seconds`."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.fd], [], [], left)[0]:
                return
            for f in [self.sock.recv(2048)] if self.sock else bpf_frames(os.read(self.fd, self.size)):
                if f[12:14] == ETHERTYPE.to_bytes(2, 'big'):
                    yield f

    def close(self):
        """Gives the interface back."""
        if self.sock:
            self.sock.close()
        else:
            os.close(self.fd)
