# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Drawing of the front of a box, boxes/<id>/front.json: housing, sockets, lamps and words as data. A box without one is
shown as a plain body with its name, so a new box needs no picture and no code."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Numbers in `at`. case, panel: x, y, width, height of the housing and of the front plate. handle: x, y, height. rect: an outline.
# grille: a field of round holes. label: a strip to write on. display: the dark window of one. network: a socket for a network plug. hole: of a rack ear. jack: for headphones. power: the sign of
# the power lamp. The others: x, y of the middle.
KINDS = {"case": 4, "panel": 4, "rect": 4, "grille": 4, "label": 4, "display": 4, "handle": 3, "network": 2, "usb": 2, "socket": 2, "jack": 2, "knob": 2, "button": 2,
         "hole": 2, "lamp": 2, "power": 2, "text": 2}
TONES = ("", "black", "grey", "light", "red", "blue", "cream")                                       # "": the usual colour of the part
PLATE = 32                                                                 # width of a socket, unless it has a size
LIT = ("power",)                                                           # what the program knows while a box is connected
MAX_PARTS = 500
MAX_WORDS = 60                                                             # letters of one text
SIZES = (2, 60)
SHAPE = (1.5, 20)                                                          # width : height; the page keeps this room free


class FrontError(ValueError):
    """The drawing cannot be used. The message names the part."""


@dataclass(frozen=True)
class Part:
    """`at`: see KINDS. `round`: of the corners; of a grille, how far they are cut off. `align`: of a text, or the side of a handle. `lit`: when a lamp lights up. `text`: the words, for a socket what
    stands before its number. `size`: height of letters, width of a lamp, a knob or a socket. `turned`: a text that runs down, or a network socket that lies on its side.
    `male`: a socket with pins, an output. `latch`: an input for XLR only, others take a jack too. `bare`: a round
    socket held by two screws, without a square plate. `pin_up`: an output whose single pin is above the other two. `tone`: another colour than the
    usual one. `channel`: of a socket, for its level: ("in" | "out", number)."""
    kind: str
    at: tuple[float, ...]
    text: str = ""
    size: float = 7
    align: str = "left"
    round: float = 0
    bold: bool = False
    turned: bool = False
    lit: str = ""
    male: bool = False
    latch: bool = False
    bare: bool = False
    pin_up: bool = False
    tone: str = ""
    channel: tuple[str, int] | None = None


@dataclass(frozen=True)
class Front:
    width: float
    height: float
    parts: tuple[Part, ...]


_PART = {"kind": str, "at": list, "text": str, "size": (int, float), "align": str, "round": (int, float), "bold": bool, "turned": bool,
         "lit": str, "male": bool, "latch": bool, "bare": bool, "pin_up": bool, "tone": str, "channel": str, "repeat": dict}


def load_front(path: Path) -> Front | None:
    """None if the box has no drawing. Raise FrontError if it is wrong: a drawing that misleads is worse than none."""
    if not path.is_file():
        return None
    try:
        return parse_front(json.loads(path.read_text("utf-8")))
    except (OSError, ValueError) as e:
        raise FrontError(f"{path.parent.name}: {e}") from e


def parse_front(d: dict) -> Front:
    if not isinstance(d, dict) or d.keys() - {"note", "width", "height", "parts"} or not isinstance(d.get("parts"), list):
        raise FrontError("width, height and parts are needed, and nothing else but a note")
    if not all(_number(d.get(k)) and 0 < d[k] <= 4000 for k in ("width", "height")):
        raise FrontError("width and height must be numbers up to 4000")
    if not SHAPE[0] <= d["width"] / d["height"] <= SHAPE[1]:
        raise FrontError("the front must be {} to {} times as wide as high".format(*SHAPE))
    parts: list[Part] = []
    for i, raw in enumerate(d["parts"], 1):
        for part in _parts(raw, f"part {i}"):
            if not _inside(part, d["width"], d["height"]):
                raise FrontError(f"part {i}: outside of the drawing")
            parts.append(part)
            if len(parts) > MAX_PARTS:
                raise FrontError(f"more than {MAX_PARTS} parts")
    return Front(d["width"], d["height"], tuple(parts))


def _inside(p: Part, width: float, height: float) -> bool:
    x, y, *more = p.at
    left, top, right, low = (x, y, x + more[0], y + more[1]) if len(more) == 2 else (x, y, x, y + sum(more))
    return 0 <= left <= right <= width and 0 <= top <= low <= height


def _number(v) -> bool:
    """JSON also has NaN, infinity and numbers of any length: none of them passes the comparison."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= 4000


def _parts(d, where: str):
    """One entry of the file: a part, or several with `repeat`: {count, step: [x, y], first}. The number counts from `first`."""
    if not isinstance(d, dict):
        raise FrontError(f"{where}: not an object")
    if unknown := d.keys() - _PART.keys():
        raise FrontError(f"{where}: unknown field {sorted(unknown)[0]!r}")
    for key, kind in _PART.items():
        if key in d and (not isinstance(d[key], kind) or isinstance(d[key], bool) and kind is not bool):
            raise FrontError(f"{where}: field {key!r} is wrong")
    if d.get("kind") not in KINDS or len(d.get("at", ())) != KINDS[d["kind"]] or not all(map(_number, d["at"])):
        raise FrontError(f"{where}: kind and at do not fit")
    if d.get("lit", "power") not in LIT or d.get("align", "left") not in ("left", "right", "center") or \
            d.get("channel", "in") not in ("in", "out"):
        raise FrontError(f"{where}: lit, align or channel is unknown")
    if d.get("tone", "") not in TONES:
        raise FrontError(f"{where}: tone is unknown")
    if "channel" in d and "size" in d:
        raise FrontError(f"{where}: a socket with a level has the usual size, its meter stands beside it")
    if len(d.get("text", "")) > MAX_WORDS or not SIZES[0] <= d.get("size", 7) <= SIZES[1] or \
            not (_number(d.get("round", 0)) and d.get("round", 0) >= 0):
        raise FrontError(f"{where}: text, size or round is out of its limits")
    again = d.get("repeat", {"count": 1, "step": [0, 0], "first": 1})
    if again.keys() - {"count", "step", "first"} or not isinstance(again.get("count"), int) or not 0 < again["count"] <= 64 or \
            not isinstance(again.get("step"), list) or len(again["step"]) != 2 or not all(map(_number, again["step"])) or \
            not isinstance(again.get("first", 1), int) or not _number(again.get("first", 1)):
        raise FrontError(f"{where}: repeat is wrong")
    for i in range(again["count"]):
        number = again.get("first", 1) + i
        at = (d["at"][0] + i * again["step"][0], d["at"][1] + i * again["step"][1], *d["at"][2:])
        socket = d["kind"] == "socket"
        text = d.get("text", "OUT " if d.get("male") else "") + str(number) if socket else d.get("text", "")
        yield Part(d["kind"], at, text, d.get("size", PLATE if socket else 7), d.get("align", "left"), d.get("round", 0), d.get("bold", False),
                   d.get("turned", False), d.get("lit", ""), d.get("male", False), d.get("latch", False), d.get("bare", False), d.get("pin_up", False),
                   d.get("tone", ""), (d["channel"], number) if "channel" in d else None)
