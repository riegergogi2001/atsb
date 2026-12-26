# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What the (i) of a firmware says: a few facts from its manifest and from the record of this computer."""
from __future__ import annotations

from ..operations.choices import Choice
from ..packages.levels import PROVEN
from ..packages.manifest import version_key
from .info_button import Info


def shown_purpose(choice: Choice) -> str:
    """Behind the name there is no room for “For”."""
    purpose = choice.purpose.removeprefix("For ")
    return purpose[:1].upper() + purpose[1:]


def missing(choice: Choice) -> str:
    """What to do about a file that is not here, empty if it is. The original firmware belongs to its maker and is never part of the program."""
    return "" if choice.ready else "Needs the official file" if choice.needs else "Download from official site" if choice.is_original else "Not included"


def firmware_info(choice: Choice, versions: tuple[Choice, ...], level: str, model: str, record: dict | None) -> Info:
    """`versions`: all of this firmware, newest first. `record`: what this computer wrote last to the box."""
    facts = [("Tested on", f"real {model}" if level == PROVEN else "not yet proven")] if choice.version else []
    if choice.made_for:
        facts.append(("Made for", f"{model} {choice.made_for}"))
    facts += choice.facts
    if choice.fault:
        facts.append(("Known issue", choice.fault[:1].lower() + choice.fault[1:]))
    if (newest := versions[0].version) and version_key(newest) > version_key(choice.version or "0"):
        facts.append(("Newer version", newest))
    if written := choice.recorded_version(record):
        facts.append(("Last written from this computer", f"{written}, {record['date'][:10]}" if record.get("date") else written))
    lines = [choice.problem] if choice.problem else []
    if not choice.facts:                            # nobody summed it up: the limits in their own words, two at most
        lines += [x for x in (choice.limits or (choice.note,)) if x][:2]
    return Info(choice.label, tuple(facts), tuple(lines))
