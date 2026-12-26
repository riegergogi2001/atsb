# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The check of signatures: the vectors of RFC 8032, 7.1, and everything that is no signature."""
import pytest

from atsb.updates import ed25519
from atsb.updates.ed25519 import L, P, verify
from simulated_updates import KEY, PUBLIC, make_feed

# (private key, public key, message, signature)
RFC = [(bytes.fromhex(a), bytes.fromhex(b), bytes.fromhex(c), bytes.fromhex(d)) for a, b, c, d in (
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7", "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
    ("833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42", "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf",
     "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
     "dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b58909351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704"))]


@pytest.mark.parametrize("private, public, message, signature", RFC, ids=("empty", "one byte", "two bytes", "hash"))
def test_vectors_of_the_standard(private, public, message, signature):
    assert verify(public, signature, message)
    assert make_feed.public_key(private) == public and make_feed.sign(private, message) == signature
    assert not verify(public, signature, message + b"x")
    for i in (0, 31, 32, 63):
        assert not verify(public, signature[:i] + bytes([signature[i] ^ 1]) + signature[i + 1:], message)
    assert not verify(PUBLIC, signature, message), "another key"


@pytest.mark.parametrize("change", [
    lambda k, s: (b"", s), lambda k, s: (k[:31], s), lambda k, s: (k + b"\0", s), lambda k, s: (k, b""), lambda k, s: (k, s[:63]), lambda k, s: (k, s + b"\0"),
    lambda k, s: (k, bytes(64)), lambda k, s: (k, b"\xff" * 64), lambda k, s: (b"\xff" * 32, s)])
def test_wrong_lengths_and_nonsense(change):
    k, s = change(PUBLIC, make_feed.sign(KEY, b"m"))
    assert not verify(k, s, b"m")


def test_the_second_form_of_a_signature_is_refused():
    """S plus the order of the group gives the same equation: only the reduced one counts."""
    s = make_feed.sign(KEY, b"m")
    other = s[:32] + (int.from_bytes(s[32:], "little") + L).to_bytes(32, "little")
    assert verify(PUBLIC, s, b"m") and not verify(PUBLIC, other, b"m")


def test_points_that_are_none():
    off_curve = next(y for y in range(2, 100) if ed25519.decode(y.to_bytes(32, "little")) is None)
    s = make_feed.sign(KEY, b"m")
    assert not verify(off_curve.to_bytes(32, "little"), s, b"m") and not verify(PUBLIC, off_curve.to_bytes(32, "little") + s[32:], b"m")
    assert ed25519.decode((P + 1).to_bytes(32, "little")) is None, "a second form of y = 1"
    assert ed25519.decode((1 | 1 << 255).to_bytes(32, "little")) is None, "minus zero"


def test_a_key_of_small_order_signs_nothing():
    """With such a key a made-up signature fits: here R = S·B, for a message whose challenge makes the rest vanish."""
    for key in (bytes(32), (1).to_bytes(32, "little"), (P - 1).to_bytes(32, "little")):
        for n in range(40):
            message = b"%d" % n
            assert not verify(key, (1).to_bytes(32, "little") + bytes(32), message)
