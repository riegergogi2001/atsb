"""Protocol: identical to the flasher validated on the board, and correct on the memory model."""
import hashlib
import json
import random
from pathlib import Path

import pytest

from atsb.flashing.backends import sdx_protocol as p
from simulated import SimulatedStagebox

VALIDATED = json.loads((Path(__file__).parent / "data/validated_flasher.json").read_text("utf-8"))


def reports(pages):
    return [r for n, d in pages for r in p.page_reports(n, d)]


def digest(pages):
    return hashlib.sha256(b"".join(reports(pages))).hexdigest()


@pytest.mark.parametrize("size", [int(s) for s in VALIDATED["fpga"]])
def test_same_reports_as_validated_flasher(size):
    img = random.Random(size).randbytes(size)
    assert digest(p.send_order(p.fpga_pages(img))) == VALIDATED["fpga"][str(size)]


def test_finish_and_controller_pages():
    assert digest(p.controller_pages(random.Random(1).randbytes(0x3000))) == VALIDATED["controller"]
    assert p.FINISH == bytes([0]) + b"F*G\x00\xff" + bytes(58) and len(p.FINISH) == 64


@pytest.mark.parametrize("size", [510716, 592792, 1_000_000])
def test_memory_content_after_ghost_writes(size):
    img, unit = random.Random(size).randbytes(size), SimulatedStagebox()
    for r in reports(p.send_order(p.fpga_pages(img))):
        unit.write(r)
    assert unit.loaded_image(size) == img


def test_natural_order_would_corrupt_a_large_image():
    """Guards the simulator: without the ordering, it must fail like the real board did."""
    img, unit = random.Random(2).randbytes(578864), SimulatedStagebox()
    for r in reports(p.fpga_pages(img)):
        unit.write(r)
    assert unit.loaded_image(len(img)) != img
