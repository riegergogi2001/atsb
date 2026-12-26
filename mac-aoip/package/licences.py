#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Puts the licence texts that have to go with the program into a folder: ours, those of adapted code, and those of every Rust package that is linked in, as cargo has them."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]


def linked():
    """The packages inside the program: what cargo builds for it, without what only runs while it is built."""
    tree = subprocess.run(["cargo", "tree", "--edges", "normal", "--prefix", "none", "--format", "{p}"], cwd=HERE.parent, capture_output=True, text=True, check=True).stdout
    names = {tuple(line.split()[:2]) for line in tree.splitlines() if line.strip()}
    packages = json.loads(subprocess.run(["cargo", "metadata", "--format-version", "1"], cwd=HERE.parent, capture_output=True, text=True, check=True).stdout)["packages"]
    return [p for p in packages if p["source"] and (p["name"], "v" + p["version"]) in names]


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True)
    shutil.copy(REPOSITORY / "LICENSE", out / "ATSB VSC.txt")
    for name in ("THIRD_PARTY_NOTICES.md", "LICENSES/Apache-2.0.txt", "LICENSES/Inferno-FPGA-NOTICE.txt"):
        shutil.copy(REPOSITORY / name, out / Path(name).name)
    for p in linked():
        texts = [f for f in Path(p["manifest_path"]).parent.iterdir() if f.is_file() and f.name.upper().startswith(("LICEN", "COPYING", "UNLICENSE"))]
        assert texts, f"{p['name']}: no licence text in its package"
        for f in texts:
            shutil.copy(f, out / f"{p['name']} {p['version']} {f.name}")
    print("licences:", ", ".join(sorted(f.name for f in out.iterdir())))


main()
