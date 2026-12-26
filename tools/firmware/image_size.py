#!/usr/bin/env python3
"""Size that a .bit file takes in the configuration flash of an SD8 or SD16, and whether it may be programmed: boxes/<box>/box.json
says how large an image has been proven there (max_pages).

usage: image_size.py <top.bit> <box>     exit code 0: usable, 1: too large, 3: larger than any proven image
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "flasher/src"))
from atsb.flashing.backends import sdx_protocol as p  # noqa: E402

box = json.loads((ROOT / "boxes" / sys.argv[2] / "box.json").read_text("utf-8"))
proven = max(r.get("max_pages", 0) for r in box["revisions"])

image = p.strip_bit_header(Path(sys.argv[1]).read_bytes())
pages = len(p.fpga_pages(image))
print(f"{sys.argv[1]}: {len(image)} bytes in flash, {pages} pages of 2 KiB "
      f"(proven on hardware: {proven})")
if pages > 512:
    sys.exit("image too large for the 1 MiB flash")
if pages > proven:
    print("LARGER THAN ANY PROVEN IMAGE: ATSB Flasher refuses it", file=sys.stderr)
    sys.exit(3)
