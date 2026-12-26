#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Every file of a firmware folder, of the documents of the SD16 and of its tools names its authors.

A file with parts of the SD8 firmware: "Copyright (c) 2026 Norman Alié and the OpenStagebox contributors", and under it
"SD16 port: Rieger Gergő". A file written for the SD16 from the start: the same line with Rieger Gergő alone, or the one of a
new file, "2026 Rieger Gergő and the ATSB contributors" after "Copyright (c)" or "SPDX-FileCopyrightText:". Another box or
firmware may name other holders: any "Copyright (c) <year> <name>" counts there. Program files have it at their start, documents anywhere.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SD16 = tuple(f"boxes/behringer-sd16/{n}/" for n in ("aoip", "docs", "soundgrid", "web"))
WHERE = [":(glob)boxes/*/*/**", ":(glob)mac-aoip/**", "tools/diagnostics/sd16_status.py", "tools/diagnostics/raw_ethernet.py"]
# The documents of the SD8 come from its project; the README of the box says so.
OTHER = "boxes/behringer-sd8/docs/"
# Files whose format has no comments, or where ISE does not promise any. The README of the firmware names the authors for them.
WITHOUT = re.compile(r"(\.(json|prj|xst|lock)|/\.gitignore)$")
NEW = re.compile(r"(Copyright \(c\)|SPDX-FileCopyrightText:) 2026 Rieger Gergő and the (OpenStagebox|ATSB) contributors")
DERIVED = re.compile(r"Copyright \(c\) 2026 Norman Alié and the OpenStagebox contributors\n\W*SD16 port: Rieger Gergő")
ANY = re.compile(r"(Copyright \(c\)|SPDX-FileCopyrightText:) \d{4} \w+")


def main() -> int:
    names = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", *WHERE], cwd=ROOT, check=True, capture_output=True,
                           text=True).stdout.split()
    names = [n for n in names if (ROOT / n).is_file() and not n.startswith(OTHER) and not WITHOUT.search(n)]
    bad = []
    for n in names:
        text = (ROOT / n).read_text("utf-8")
        if not n.endswith(".md"):
            text = "\n".join(text.split("\n")[:8])
        rules = (NEW, DERIVED) if n.startswith((*SD16, "tools/")) else (ANY,)
        if not any(r.search(text) for r in rules):
            bad.append(n)
    print("\n".join(f"{n}: no copyright notice (scripts/check_notices.py)" for n in sorted(bad)) or f"ok  authors named: {len(names)} files")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
