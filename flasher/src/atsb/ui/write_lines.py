# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The one line beside the button in every state, and what its (i) says. Nothing is decided here.

“Unplug all XLRs, keep USB” stands in every line whose button writes, and “Do not switch off” while a write runs: never only behind the (i)."""
from __future__ import annotations

from dataclasses import dataclass

from .info_button import Info
from .write_bar import Line

UNPLUG = "Unplug all XLRs, keep USB"
OLDER = "Older than the last one written"
OTHER_BOX = "Different stagebox connected"
UPDATES_CONTROLLER = "Also updates the controller"
SAFE = ("Outputs may jump to full level.", "Keep power and USB connected.")
CONNECT = "Connect the stagebox in update mode"           # for a box that brings no line of its own


@dataclass(frozen=True)
class Problem:
    """Why nothing can be written now. `words`: what to do, a few words; `head`: what is wrong, if more has to be said."""
    words: str
    lines: tuple[str, ...] = ()
    head: str = ""


def numbered(steps) -> tuple[str, ...]:
    return tuple(f"{i}. {x}" for i, x in enumerate(steps, 1))


def warning(choice, device, record: dict | None, refused: str) -> str:
    """The one thing to know before the click. What the click accepts, and a known fault, are never left out for one another."""
    if refused:
        return refused
    if choice.updates_controller(device):
        return UPDATES_CONTROLLER
    older = choice.is_older(record)
    if choice.fault:
        return f"Older. {choice.fault}" if older else choice.fault
    return OLDER if older else choice.problem


def unfinished(record: dict | None) -> str:
    """The write that did not reach its end, also in an earlier session. Empty if the last one did."""
    return record.get("firmware", "") if record and record.get("status") in ("writing", "interrupted") else ""


def ready(box, device, choice, no_file: bool, warning: str, problem: Problem | None, broken: str) -> Line:
    """Nothing runs. `broken`: see `unfinished`."""
    if problem:
        return Line(problem.words, Info(lines=problem.lines), problem.head, "warning" if problem.head else "")
    if not choice:
        return Line("Planned. No firmware for this stagebox yet", Info(lines=box.limitations[:3]))
    if no_file:
        official = choice.wanted
        return Line("Official file required" if choice.needs else "Firmware file required", Info(lines=(
            f"Select “{official.title}”, unmodified, as downloaded from {official.manufacturer}." if official else
            f"Select the file for {choice.label}. Nothing is written at this point.",
            *((f"The {box.model} takes our firmware only with it, and it is your way back. Nothing is written at this point.",) if choice.needs else ()))), choice.problem, "warning" if choice.problem else "")
    if not device:
        return Line(box.connect_line or CONNECT, Info("Update mode", lines=numbered(box.update_mode)),
                    f"Incomplete: {broken}" if broken else "", "blocked" if broken else "")
    if broken and not warning:
        warning = "The last write did not complete"
    return Line(UNPLUG, Info(lines=(*SAFE, *([f"Last write: {broken}, incomplete."] if broken else []))), warning,
                "warning" if warning else "")


def checking(click) -> Line:
    return Line("Checking the stagebox…", Info())


def writing(click) -> Line:
    p = click.progress
    return Line("Do not switch off", Info(click.choice.label, (("Block", f"{p.done} of {p.total}"),) if p.total else (),
                                          ("Keep power and USB connected until writing has finished.",)))


def waiting(click, box) -> Line:
    left = f"{click.seconds_left // 60}:{click.seconds_left % 60:02d}"
    return Line(UNPLUG, Info(f"{click.choice.label} will be written as soon as the stagebox is detected", lines=numbered(box.update_mode)),
                f"Waiting for the stagebox, {left}")


def ended(click, box, offered: bool, problem: Problem | None) -> Line:
    """`offered`: the button can write, so what it asks for stands here too."""
    end = click.outcome
    lines = (*end.lines, *(numbered(box.update_mode) if click.wrote and offered else ()), *(problem.lines if problem else ()))
    words = UNPLUG if offered else ""
    if problem and problem.words and click.wrote:
        words = problem.words                       # the button is off: it is not the box that the end is about
    elif end.status == "ok":
        words = box.done_line or box.after_write[0]
    return Line(words, Info(end.title, lines=lines), end.short, end.status)
