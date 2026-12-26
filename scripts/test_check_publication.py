#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""check_publication.py: the two fixed addresses of the product may be named, every other private address is refused, in every file; so are
e-mail addresses and links to a private session. They are put together here, because this file is checked too. usage: test_check_publication.py"""
import sys

sys.dont_write_bytecode = True
import check_publication as cp  # noqa: E402

NET = "192." + "168."


def refused(text, name="docs/x.md", rule="private IPv4"):
    return [p for p in cp.problems(name, text.encode(), set(), [], True) if p.startswith(rule)]


for own in (NET + "10.100", NET + "11.99"):
    for text in ("%s", "http://%s/s", "the address %s.", "(%s)", "%s, and %s again", "IP %s\nand more"):
        assert not refused(text.replace("%s", own)), text
    # Longer ones, and one that only begins or ends like it.
    for text in (own + "1", "1" + own, own + "0/24", own + ".5", own[:-1] + "1", own.rpartition(".")[0] + ".1"):
        assert refused(text), text
    # One that is allowed does not cover another one behind it.
    assert refused(own + " or " + NET + "10.101"), "only the first one was looked at"
for text in (NET + "11.98", NET + "11.100", NET + "10.99", NET + "12.100", NET + "1.10", "10." + "1.2.3", "172." + "16.0.1", "172." + "31.255.255"):
    for name in ("docs/x.md", "boxes/behringer-sd16/soundgrid/fw/main.c", "flasher/CHANGELOG.md"):
        assert refused(text, name), (text, name)
former = NET + "11.100"
assert not refused(former, "scripts/check_publication.py") and refused(NET + "11.101", "scripts/check_publication.py"), "only the former one, only there"
assert refused(former, "scripts/check_links.py") and refused(former, "boxes/behringer-sd16/aoip/fw/address.c"), "the former one elsewhere"
assert not refused("192.0.2.3, 169.254.1.0, 255.255.255.0, version 1.10.1.2 of 8.8.8.8"), "what is no private address"
for domain in ("name.hu", "name.de", "mail.name.me", "name.co.uk", "name.com"):
    assert refused("write to someone@" + domain + ".", rule="e-mail"), domain
for text in ("someone@" + "example.com", "ISE_HOST=user@build-host", "actions/checkout@v4", "nobody@invalid"):
    assert not refused(text, rule="e-mail"), text
for text in ("https://claude" + ".ai/code/x", "session_" + "0123456789abcdefABCD"):
    assert refused(text, rule="private session"), text
assert not refused("the field session_tag", rule="private session")
print("ok  publication rules: private addresses and the two of the product, e-mail, sessions")
