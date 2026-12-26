# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Downloads files from the update address, and from nowhere else.

HTTPS only; plain HTTP only to this computer itself, for the tests and a trial, so this module cannot reach a stagebox. One GET for one
file name below the address, with nothing in the request that tells who asks. One redirect is followed, and only from a host of MOVES to
one of its own; what comes from there is checked like everything else. Every answer has a limit in size, and a time without data."""
from __future__ import annotations

import hashlib
import http.client
import logging
import os
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from ..core.errors import ManagerError
from .feed import RemoteFile, plain_name

log = logging.getLogger(__name__)
SILENCE = 10.0              # seconds without any data
PATIENCE = 30.0             # seconds until the content of a file begins, and for all of a small one, however slowly it comes
BLOCK = 64 << 10
PART = (".download-", ".part")          # name of a file that is not complete
LEFT_BEHIND = 3600.0        # seconds: a running download writes at least every SILENCE
THIS_COMPUTER = "127.0.0.1"
# GitHub keeps the files of a release on another host and answers with its address. No other host is ever asked.
MOVES = {"github.com": ("release-assets.githubusercontent.com", "objects.githubusercontent.com")}
MOVED = (301, 302, 303, 307, 308)
MAC_AUTHORITIES = Path("/etc/ssl/cert.pem")         # of the system. The Python inside the packaged program may know no others


class Cancel:
    """Stops a download from another thread, also one that waits for data."""

    def __init__(self):
        self._lock = threading.Lock()
        self._socket = None
        self.set = False

    def now(self) -> None:
        """Give up."""
        self.set = True
        self.hang_up()

    def hang_up(self) -> None:
        """End the running request, whatever it waits for."""
        with self._lock:
            if self._socket:
                try:
                    socket.socket.shutdown(self._socket, socket.SHUT_RDWR)      # below the TLS layer, which another thread uses
                except OSError:             # it ended by itself
                    pass

    def watch(self, sock) -> None:
        """`sock`: of the request that begins."""
        with self._lock:
            self._socket = sock
        self.check()

    def forget(self) -> None:
        """The request is over."""
        with self._lock:
            self._socket = None

    def check(self) -> None:
        """Raise ManagerError once it was given up."""
        if self.set:
            raise ManagerError("CANCELLED", what="The download was cancelled.")


def unreachable(detail: str) -> ManagerError:
    """The error for every answer that is not the file."""
    return ManagerError("UPDATE_UNREACHABLE", detail)


def _authorities() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if sys.platform == "darwin" and MAC_AUTHORITIES.is_file():
        context.load_verify_locations(MAC_AUTHORITIES)
    return context


class Address:
    """The folder with the feed. Raise ManagerError for one that may not be used."""

    def __init__(self, url: str):
        try:
            parts = urlsplit(url)
            self._host, self._port = parts.hostname or "", parts.port
        except ValueError as e:
            raise unreachable(str(e)) from e
        self._secure = parts.scheme == "https"
        if not self._host or parts.username or parts.password or parts.query or parts.fragment or \
                not (self._secure or parts.scheme == "http" and self._host == THIS_COMPUTER):
            raise ManagerError("UPDATE_UNREACHABLE", "address", what="The update address is not a secure one (https).")
        self._folder = parts.path.rstrip("/") + "/"

    def _new_place(self, name: str, answer: http.client.HTTPResponse) -> tuple[str, int | None, str]:
        """Host, port and path that a redirect names. Raise ManagerError unless it is one that MOVES allows, as secure as before."""
        try:
            parts = urlsplit(answer.getheader("Location") or "")
            host, port = parts.hostname or "", parts.port
        except ValueError as e:
            raise unreachable(f"{name}: {e}") from e
        if host not in MOVES.get(self._host, ()) or parts.scheme != ("https" if self._secure else "http") or parts.username or parts.password:
            raise unreachable(f"{name}: status {answer.status}, to {host[:60]!r}")
        return host, port, parts.path + (f"?{parts.query}" if parts.query else "")

    def _open(self, host: str, port: int | None, cancel: Cancel, in_time: Callable[[], None]) -> http.client.HTTPConnection:
        """Connected step by step, so that the handshake can be ended from outside too."""
        kind = http.client.HTTPSConnection if self._secure else http.client.HTTPConnection
        connection = kind(host, port)
        connection.sock = socket.create_connection((connection.host, connection.port), SILENCE)
        try:
            if self._secure:
                connection.sock = _authorities().wrap_socket(connection.sock, server_hostname=host, do_handshake_on_connect=False)
            cancel.watch(connection.sock)
            in_time()
            if self._secure:
                connection.sock.do_handshake()
        except BaseException:
            connection.close()
            raise
        return connection

    def _read(self, name: str, limit: int, cancel: Cancel, take: Callable[[bytes], None], small=False) -> int:
        """Hand the content of one file to `take`, block by block. Returns its length. `small`: all of it has to come within PATIENCE, not
        only its beginning."""
        if not plain_name(name):
            raise unreachable(f"file name {name[:60]!r}")
        cancel.check()
        done, connection, late = 0, None, threading.Event()

        def give_up() -> None:
            late.set()
            cancel.hang_up()

        def in_time() -> None:                      # an answer that was cut by this can look like a short one
            cancel.check()
            if late.is_set():
                raise unreachable(f"{name}: too slow")
        clock = threading.Timer(PATIENCE, give_up)
        clock.daemon = True
        clock.start()
        try:
            place = self._host, self._port, self._folder + name
            for last in (False, True):
                connection = self._open(*place[:2], cancel, in_time)
                connection.request("GET", place[2])
                answer = connection.getresponse()
                if last or answer.status not in MOVED:
                    break
                place = self._new_place(name, answer)
                connection.close()
            if not small:
                clock.cancel()
            in_time()
            if answer.status != 200:                # a second redirect too
                raise unreachable(f"{name}: status {answer.status}")
            announced = answer.length or 0
            if announced > limit:
                raise ManagerError("UPDATE_DAMAGED", f"{name}: {announced} bytes, at most {limit}")
            while block := answer.read1(BLOCK):
                cancel.check()
                done += len(block)
                if done > limit:
                    raise ManagerError("UPDATE_DAMAGED", f"{name}: longer than {limit} bytes")
                take(block)
            in_time()
            if done < announced:
                raise unreachable(f"{name}: the connection ended {announced - done} bytes early")
        except (OSError, http.client.HTTPException) as e:
            in_time()                               # the closed connection of a cancelled one is no fault
            raise unreachable(f"{name}: {e!r}") from e
        finally:
            clock.cancel()
            cancel.forget()
            if connection:
                connection.close()
        cancel.check()
        return done

    def read(self, name: str, limit: int, cancel: Cancel) -> bytes:
        """A small file, into memory."""
        parts: list[bytes] = []
        self._read(name, limit, cancel, parts.append, small=True)
        return b"".join(parts)

    def save(self, file: RemoteFile, folder: Path, cancel: Cancel, notify: Callable[[int], None] = lambda done: None,
             check: Callable[[Path], None] = lambda path: None) -> Path:
        """Download a file of known size and content into `folder`. It has its name only when both are right and `check` accepted it:
        whatever happens before, nothing that could be taken for it is left behind."""
        part = None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(folder).free < file.size:
                raise ManagerError("UPDATE_NOT_SAVED", f"{file.name}: {file.size} bytes", what="There is not enough free space on the disk.")
            handle, name = tempfile.mkstemp(dir=folder, prefix=PART[0], suffix=PART[1])
            part, digest, done = Path(name), hashlib.sha256(), 0
            with os.fdopen(handle, "wb") as out:
                def take(block: bytes) -> None:     # one block to the disk
                    nonlocal done
                    try:
                        out.write(block)
                    except OSError as e:
                        raise _not_saved(file, e) from e
                    digest.update(block)
                    done += len(block)
                    notify(done)
                self._read(file.name, file.size, cancel, take)
                out.flush()
                os.fsync(out.fileno())
            if done != file.size or digest.hexdigest() != file.sha256:
                raise ManagerError("UPDATE_DAMAGED", f"{file.name}: {done} bytes, SHA-256 {digest.hexdigest()}")
            check(part)
            cancel.check()
            os.replace(part, folder / file.name)
            log.info("downloaded %s, SHA-256 %s", file.name, file.sha256)
            return folder / file.name
        except OSError as e:
            raise _not_saved(file, e) from e
        finally:
            if part:
                part.unlink(missing_ok=True)


def sweep(folder: Path) -> None:
    """Remove what a download left behind when the program was killed. Only old files: another window may be downloading now."""
    for part in folder.glob("*".join(PART)):
        try:
            if time.time() - part.stat().st_mtime > LEFT_BEHIND:
                part.unlink()
        except OSError as e:
            log.info("%s stays: %s", part.name, e)


def _not_saved(file: RemoteFile, e: OSError) -> ManagerError:
    return ManagerError("UPDATE_NOT_SAVED", f"{file.name}: {e!r}", what=f"The file could not be saved: {e.strerror or e}.")
