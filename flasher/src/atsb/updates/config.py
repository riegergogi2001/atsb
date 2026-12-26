# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Where updates come from, and who signs them. As long as ADDRESS is empty, the program contacts nobody and shows no update controls."""
from __future__ import annotations

import os

# Address of the folder with the feed, for example "https://updates.example.org/atsb/". EMPTY: there is no server yet.
ADDRESS = ""

# ############################################################################################################################
# PUBLIC KEY OF THE FEED: 64 hexadecimal digits, printed by `scripts/make_feed.py --key FILE --public`.
# EMPTY: the key was not made yet, and every feed is refused. The private key never comes near this repository.
PUBLIC_KEY = ""
# ############################################################################################################################

# Serial of the update list that was the newest when this version was released: also a new installation refuses older ones. 0: there is none.
MIN_SERIAL = 0

VARIABLE = "ATSB_UPDATE_URL"        # another address, for the tests and for a trial. The key stays that of the program


def address() -> str:
    """Where to look for updates, empty for nowhere."""
    return os.environ.get(VARIABLE, "").strip() or ADDRESS


def public_key() -> bytes:
    """Empty if there is none, or none that can be used: then no signature is right."""
    try:
        return bytes.fromhex(PUBLIC_KEY)
    except ValueError:
        return b""
