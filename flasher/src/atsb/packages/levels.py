# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Levels of support: how sure it is that a firmware runs on a box. Who decides: packages/registry.py."""
from __future__ import annotations

PROVEN, SIMULATED, KNOWN, PLANNED = "proven", "simulated", "known", "planned"

# Word on the pages, and what it promises.
WORD = {PROVEN: "Proven", SIMULATED: "Simulated", KNOWN: "Not supported", PLANNED: "Planned"}
SHORT = WORD | {SIMULATED: "Test"}         # in the window, beside a tick, a triangle or nothing
MEANING = {
    PROVEN: "This exact firmware has run on a real unit of the same model, revision and controller version.",
    SIMULATED: "Not proven on a real unit, or from an unverified source. Writing requires an additional confirmation.",
    KNOWN: "No ATSB firmware is available for this model or revision.",
    PLANNED: "No firmware yet. ATSB wants to support this model later; there is no date.",
}
