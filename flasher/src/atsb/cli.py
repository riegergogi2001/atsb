"""Command line. Uses exactly the same operations as the graphical interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import APP_NAME, __version__, cli_firmware_files, cli_updates
from .core.errors import ManagerError
from .diagnostics import log, report
from .operations.base import Event, Job, Outcome
from .operations.firmware import DOWNGRADE, OPERATIONS, POWER, SAFE_AUDIO, UNPROVEN, RestoreFactory
from .operations.services import Services
from .packages.levels import SIMULATED, WORD
from .packages.manifest import same_content
from .platform.paths import DataPaths

# The statements that --yes accepts: those of every write. The others say that this write is special, so each has its own option:
# a script made for a proven firmware must stop when the file is another one.
BY_YES = {SAFE_AUDIO.id, POWER.id}
EXIT = {Outcome.VERIFIED: 0, Outcome.NEEDS_CHECK: 0, Outcome.CANCELLED: 3, Outcome.FAILED: 1}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="atsb", description=f"{APP_NAME} {__version__}. "
                                 "Without a command, the graphical interface opens.")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    ap.add_argument("--data-dir", help="folder for firmware files, logs and settings")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("status", help="stageboxes and firmware packages").add_argument("--json", action="store_true")
    for op in OPERATIONS.values():
        p = sub.add_parser(op.id, help=op.title)
        p.add_argument("--yes", action="store_true", help="no question: every XLR is unplugged, power and USB stay connected")
        p.add_argument("--accept-unproven", action="store_true", help="with --yes: also write a firmware that is not proven")
        p.add_argument("--accept-terms", metavar="VERSION", help="version of the disclaimer that you have "
                       "read and accept, for this run. “terms” shows it")
        p.add_argument("--check-only", action="store_true", help="run the checks and stop: changes nothing")
        p.add_argument("--device", help="serial of the stagebox, when several are connected")
        if op.id == "restore-factory":
            p.add_argument("file", type=Path, help="official update of the manufacturer, as downloaded")
        else:
            p.add_argument("--accept-downgrade", action="store_true", help="with --yes: also write an older version")
            p.add_argument("--package", metavar="ID", help="firmware to install, an id from “status”. Default: the main one")
    sub.add_parser("terms", help="the disclaimer, with its version")
    cli_firmware_files.add_parsers(sub)
    cli_updates.add_parser(sub)
    d = sub.add_parser("diagnostics", help="write a diagnostic report")
    d.add_argument("output", nargs="?", help="file to write (default: standard output)")
    t = sub.add_parser("self-test", help="check this executable: resources, USB support, interface")
    t.add_argument("--output", help="write the result to a JSON file")
    t.add_argument("--screenshots", help="folder for pictures of the interface")
    return ap


def _print_plan(plan) -> None:
    print(plan.title)
    for c in plan.checks:
        print(f"  [{ {'ok': ' ok ', 'warning': 'warn', 'blocked': 'STOP'}[c.status] }] {c.title}"
              + (f": {c.detail}" if c.detail else ""))
    for k, v in plan.summary:
        print(f"  {k}: {v}")


def _print_error(e: ManagerError) -> None:
    print(f"\n{e.title} ({e.code})\n{e.what}\n{e.modified}\n{e.next_steps}", file=sys.stderr)
    if e.detail:
        print(f"Technical detail: {e.detail}", file=sys.stderr)


def _package(s: Services, wanted: str | None):
    """The package with this id, the one whose file is there first. None without an id: the operation takes the main one."""
    found = [p for p in s.registry.firmware + s.registry.local_firmware()[0] if p.id == wanted]
    if wanted and not found:
        raise ManagerError("PACKAGE_INVALID", what=f"No firmware has the id {wanted}.",
                           next_steps="The command “status” lists the ids.")
    if any(not same_content(p.data, found[0].data) for p in found):
        raise ManagerError("PACKAGE_INVALID", what=f"Two different firmwares have the id {wanted}.",
                           next_steps="Give the package that was added on this computer another id, or remove it.")
    return max(found, key=lambda p: p.file.exists(), default=None)


def _operation(s: Services, a) -> int:
    op = OPERATIONS[a.command](s, a.file if a.command == RestoreFactory.id else _package(s, a.package))
    s.selected_key = a.device
    plan = op.prepare()
    _print_plan(plan)
    if plan.error:
        _print_error(plan.error)
        return 1
    if a.accept_terms:
        s.accept_terms(a.accept_terms, remember=False)
    if a.check_only:
        print("\nChecks passed. Nothing was modified.")
        return 0
    if not s.terms_accepted:
        print("\n" + "\n\n".join(s.terms.paragraphs))
        raise ManagerError("TERMS_NOT_ACCEPTED", next_steps=f"If you accept the text above, add --accept-terms {s.terms.version}.")
    for ack in plan.acknowledgements:
        print(f"\n{ack.text}")
    if a.yes:
        extra = {x for x in (UNPROVEN, DOWNGRADE) if getattr(a, f"accept_{x}", False)}
        if missing := [x.id for x in plan.acknowledgements if x.id not in BY_YES | extra]:
            raise ManagerError("ACKNOWLEDGEMENT_MISSING", ", ".join(missing), what="--yes does not accept every statement above.",
                               next_steps=f"If you accept them, add {' '.join(f'--accept-{x}' for x in missing)}.")
    else:
        try:
            if input("\nType YES to continue: ").strip() != "YES":
                raise ManagerError("CANCELLED")
        except EOFError:
            print("Cancelled.")
            return 3
    last = [None]

    def show(e: Event) -> None:
        if e.stage != last[0] or (e.total and e.done % 25 == 0):
            print(f"  {e.stage}" + (f" {e.done}/{e.total}" if e.total else ""), flush=True)
            last[0] = e.stage

    r = op.run(Job(show), {x.id for x in plan.acknowledgements})
    print(f"\n{r.headline} [{r.outcome.word}]")
    for c in r.components:
        print(f"  {c.name}: {c.detail}")
        if c.error:
            _print_error(c.error)
    for i, step in enumerate(r.next_steps, 1):
        print(f"  {i}. {step}")
    return EXIT[r.outcome]


def main(argv: list[str]) -> int:
    a = parser().parse_args(argv)
    if a.command is None:
        from .ui.main import run_gui
        return run_gui(a.data_dir)
    if a.command == "self-test":
        from .selftest import run
        return run(a)
    paths = DataPaths.locate(a.data_dir)
    log_file = log.start(paths.logs)
    try:
        s = Services(paths)
        if a.command == "status":
            data = report.collect(s)
            if a.json:
                print(json.dumps(data, indent=2))
                return 0
            for d in s.scan():
                print(f"Stagebox: {d.name} {d.key} ({'supported' if d.supported else d.problem})")
            if not s.scan():
                print("Stagebox: none in USB update mode")
            for d in s.registry.devices:
                print(f"Box: {d.marketing_name}, {WORD[s.registry.level(d)]}")
            for p in s.registry.firmware:
                print(f"Known: {p.label} [{p.id}], {WORD[p.data.get('level', SIMULATED)]}")
            local, problems = s.registry.local_firmware()
            for p in local:
                print(f"Local: {p.label} [{p.id}], SHA-256 {p.sha256}")
            for name, problem in problems.items():
                print(f"Local, refused: {name}: {problem}")
            return 0
        if a.command == "terms":
            print("\n\n".join(s.terms.paragraphs) + f"\n\nVersion {s.terms.version}, "
                  + ("accepted on this computer" if s.terms_accepted else "not accepted on this computer"))
            return 0
        if a.command == "diagnostics":
            text = report.render(report.collect(s, log_file))
            Path(a.output).write_text(text, "utf-8") if a.output else print(text)
            return 0
        if "files" in a:
            return a.files(s, a)
        return _operation(s, a)
    except ManagerError as e:
        if e.code == "CANCELLED":
            print("Cancelled. Nothing was modified.")
            return 3
        _print_error(e)
        return 1
