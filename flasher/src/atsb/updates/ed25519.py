# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Checks Ed25519 signatures (RFC 8032). Only checks: the program never holds a private key.

Everything here is public, so nothing has to take a constant time. A signature that could be written in two ways is refused in its second
form, and so is a key of small order, for which a signature fits many messages: a key of zeros is one."""
from __future__ import annotations

from hashlib import sha512

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493       # order of the base point
D = -121665 * pow(121666, -1, P) % P
ROOT = pow(2, (P - 1) // 4, P)                                # of -1
KEY_SIZE, SIGNATURE_SIZE = 32, 64

Point = tuple[int, int, int, int]                           # extended coordinates: X, Y, Z, T with x = X/Z, y = Y/Z, xy = T/Z
ZERO: Point = (0, 1, 1, 0)


def add(p: Point, q: Point) -> Point:
    """The sum of two points of the curve."""
    a, b = (p[1] - p[0]) * (q[1] - q[0]) % P, (p[1] + p[0]) * (q[1] + q[0]) % P
    c, d = 2 * p[3] * q[3] * D % P, 2 * p[2] * q[2] % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % P, g * h % P, f * g % P, e * h % P


def times(n: int, p: Point) -> Point:
    """`p` added `n` times."""
    out = ZERO
    while n:
        if n & 1:
            out = add(out, p)
        p, n = add(p, p), n >> 1
    return out


def same(p: Point, q: Point) -> bool:
    """One point can have many extended coordinates."""
    return (p[0] * q[2] - q[0] * p[2]) % P == 0 and (p[1] * q[2] - q[1] * p[2]) % P == 0


def decode(data: bytes) -> Point | None:
    """The point that 32 bytes stand for, None if they stand for none or are not its only form."""
    n = int.from_bytes(data, "little")
    y, odd = n & (1 << 255) - 1, n >> 255
    if len(data) != KEY_SIZE or y >= P:
        return None
    square = (y * y - 1) * pow(D * y * y + 1, -1, P) % P
    x = pow(square, (P + 3) // 8, P)
    if (x * x - square) % P:
        x = x * ROOT % P
    if (x * x - square) % P or x == 0 and odd:
        return None
    if x & 1 != odd:
        x = P - x
    return x, y, 1, x * y % P


def encode(p: Point) -> bytes:
    """The 32 bytes that stand for a point."""
    z = pow(p[2], -1, P)
    return (p[1] * z % P | (p[0] * z % P & 1) << 255).to_bytes(KEY_SIZE, "little")


BASE = decode((4 * pow(5, -1, P) % P).to_bytes(KEY_SIZE, "little"))


def challenge(r: bytes, key: bytes, message: bytes) -> int:
    """The number that binds a signature to its key and its message."""
    return int.from_bytes(sha512(r + key + message).digest(), "little") % L


def verify(key: bytes, signature: bytes, message: bytes) -> bool:
    """True only if the owner of the private key signed exactly this message."""
    if len(key) != KEY_SIZE or len(signature) != SIGNATURE_SIZE:
        return False
    a, r, s = decode(key), decode(signature[:32]), int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= L or same(times(8, a), ZERO):
        return False
    return same(times(s, BASE), add(r, times(challenge(signature[:32], key, message), a)))
