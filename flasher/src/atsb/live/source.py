# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What the live side shows, whatever network protocol it comes from.

A second protocol is one more `Source`: a class that finds its boxes, keeps their last readings in the background and hands them out as
`LiveBox`. The page (ui/live_page.py) takes a list of sources, asks each for its boxes ten times a second and shows them side by side.
A source only reads. What a box does not say is None or a dash, never a guess."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

DASH = "–"


@dataclass(frozen=True)
class LiveBox:
    """The last readings of one box, as words where the page only shows them. `key`: its identity, the same after a new address.
    `status`: ok; warning if something needs a look; neutral if it fell silent, then the readings are old. `facts`: five names
    and values. `faults`: what went wrong with the audio since the counts of the box were cleared, empty if nothing did. `more`: names and values for the (i)."""
    key: str
    model: str                                              # id of the box definition, for the drawing
    name: str                                               # until the user gives it one
    mode: str
    status: str
    rate: str
    facts: tuple[tuple[str, str], ...]
    faults: str = ""
    levels: dict[tuple[str, int], float] | None = None      # dBFS by ("in" | "out", channel)
    preamps: tuple[tuple[int, int, bool], ...] = ()         # input, gain in dB, 48 V asked for
    more: tuple[tuple[str, str], ...] = ()

    @property
    def lost(self) -> bool:
        return self.status == "neutral"


class Source(ABC):
    """`start` and `stop` are called as the live side comes into view and leaves it: nothing is asked in between."""

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None:
        """Returns at once. No further question is sent; an answer that is on its way is dropped."""

    @abstractmethod
    def boxes(self) -> tuple[LiveBox, ...]:
        """Every box heard since the start, in the order they came. One that falls silent stays."""
