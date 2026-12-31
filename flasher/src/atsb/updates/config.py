# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Where updates come from, and who signs them. As long as ADDRESS is empty, the program contacts nobody and shows no update controls."""
from __future__ import annotations

import os

# The files of one release of the public repository. Its tag is always "updates", so that a release of something else never changes where to look.
ADDRESS = "https://github.com/riegergogi2001/atsb/releases/download/updates/"

# ############################################################################################################################
# PUBLIC KEY OF THE FEED: 64 hexadecimal digits, printed by `scripts/make_feed.py --key FILE --public`.
# The private key never comes near this repository. Empty: every feed is refused.
PUBLIC_KEY = "53184972f8294aed5380c63d5fd13bef66f3d946a64cc571ee269b48b6ce7017"
# ############################################################################################################################

# Serial of the update list that comes with the release of this version: also a new installation refuses older ones, which may offer what this version replaced.
# So this list has to be there with the release. 0: there is none.
MIN_SERIAL = 10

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
