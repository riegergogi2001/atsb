# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The script that makes the image file of the S32 from a build. Placeholders only."""
import importlib.util
import json
import re
import struct
import sys
from pathlib import Path

import pytest

from atsb.core.fsutil import sha256_bytes
from atsb.flashing.backends import s32_image as s32
from atsb.operations.package_maker import recognise
from atsb.platform.paths import SOURCE
from s32_box import START, bit, program, s32_root, s32_services, s32_unit, s32_usb  # noqa: F401

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/pack_s32.py"
FILES = {"loader.bin": b"", "soundgrid-program.bin": program(40, b"\x42\x98", 18), "aoip-program.bin": program(20, b"\x53\x97", 58), "soundgrid.bit": bit(9000), "aoip.bit": bit(5000, b"\x11\x22")}
KINDS = {"combined": tuple(FILES), "soundgrid": ("soundgrid.bit", "soundgrid-program.bin"), "aoip": ("aoip.bit", "aoip-program.bin")}


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("pack_s32", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


COMMIT = "1a2b3c4d" * 5


def build_output(folder, script, kind="combined", port_b=1, changes="no", **other):
    """What `make images` leaves: the files and BUILD. `other`: files with another content."""
    folder.mkdir()
    files = {n: FILES[n] for n in KINDS[kind]}
    if kind != "combined":                          # linked for the place of the loader
        files[f"{kind}-program.bin"] = program(20)
    files |= other
    if kind == "combined":
        named = b"".join(struct.pack("<II", len(b), script.check_sum(b)) for b in (files["soundgrid.bit"], files["aoip.bit"]))
        files["loader.bin"] = other.get("loader.bin", START + bytes(64) + b"S32bits:" + named + b"code")
    for n, data in files.items():
        (folder / n).write_bytes(data)

    def sums(names):
        return "".join(f"{sha256_bytes((folder / n).read_bytes())}  {n}\n" for n in names)
    (folder / "BUILD").write_text(f"commit {COMMIT}\nchanges {changes}\nversion {kind}\nport-b {port_b}\n" + sums(files))
    return folder


@pytest.fixture
def run(script, tmp_path, monkeypatch):
    def run(folder, out="out", commit="1a2b3c4"):
        monkeypatch.setattr(sys, "argv", ["pack_s32.py", str(folder), "--version", "0.3.1", "--commit", commit, "--date", "2026-12-26",
                                          "--out", str(tmp_path / out)])
        script.main()
        return tmp_path / out
    return run


@pytest.mark.parametrize("kind, name", [("combined", "SoundGrid and AoIP"), ("soundgrid", "ATSB for SoundGrid"), ("aoip", "ATSB for AoIP")])
def test_image_and_manifest_of_every_version(run, script, tmp_path, s32_services, kind, name):  # noqa: F811
    folder = build_output(tmp_path / "build", script, kind)
    out, again = run(folder), run(folder, "again")
    one, two = ([(p.name, p.read_bytes()) for p in sorted(f.iterdir())] for f in (out, again))
    assert one == two and [n for n, _ in one] == [f"behringer-s32-{kind}-0.3.1.json", f"behringer-s32-{kind}-0.3.1.s32image"]
    d = json.loads(one[0][1])
    assert d["name"] == name and d["level"] == "simulated" and d["note"].startswith("First write the original") and d["build"]["commit"] == COMMIT
    assert d["validation"] == "Not written to any S32 with ATSB Flasher, also not to a simulated one."
    for licence, there in (("GPL-3.0-only", kind != "aoip"), ("PolyForm-Noncommercial-1.0.0", kind != "soundgrid")):
        assert (licence in d["licence"]) == there
    assert ("GPL-3.0-only" in d["redistribution"]) == (kind != "aoip") and ("side by side" in d["redistribution"]) == (kind == "combined")
    assert any("48 V" in x for x in d["limitations"]) and any("MUTE ALL" in x for x in d["limitations"]) == (kind == "combined")
    assert (kind == "combined") == ("Power on + MUTE ALL" in d.get("facts", {})), "how to change the mode, behind the (i)"
    programs = [x.data for x in s32.read(one[1][1]) if x.first < 0x1000]
    assert [x.data for x in s32.read(one[1][1]) if x.first >= 0x1000] == [s32.record(FILES[n]) for n in KINDS[kind] if n.endswith(".bit")]
    assert programs == [program(20)] if kind != "combined" else programs[1:] == [FILES["soundgrid-program.bin"], FILES["aoip-program.bin"]]
    package = recognise(s32_services, out / one[0][0])      # the checks of a write
    assert package.name == name and package.payload_sha256 == d["payload_sha256"] == d["sha256"]


def test_a_build_without_port_b_cannot_be_taken_for_the_other(run, script, tmp_path):
    ids = {}
    for port_b in (1, 0):
        for kind in ("aoip", "combined", "soundgrid"):
            out = run(build_output(tmp_path / f"{kind}{port_b}", script, kind, port_b), f"out-{kind}{port_b}")
            d = json.loads(next(out.glob("*.json")).read_text("utf-8"))
            ids[kind, port_b] = (d["id"], d["name"])
            assert any("no port B" in x for x in d["limitations"]) == (port_b == 0 and kind != "soundgrid")
    assert ids["aoip", 0] == ("behringer-s32-aoip-port-a-0.3.1", "ATSB for AoIP, port A")
    assert ids["combined", 0] == ("behringer-s32-combined-port-a-0.3.1", "SoundGrid and AoIP, port A") and ids["soundgrid", 0] == ids["soundgrid", 1]


@pytest.mark.parametrize("name", ["aoip.bit", "loader.bin", "soundgrid-program.bin"])
def test_a_file_of_another_build_is_refused(run, script, tmp_path, name):
    folder = build_output(tmp_path / "build", script)
    data = (folder / name).read_bytes()
    (folder / name).write_bytes(data + b" ")
    with pytest.raises(SystemExit, match=f"not the files of one build: {re.escape(name)}"):
        run(folder)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("loader", [
    b"", b"S32bits:", b"S32bits:" + bytes(16), b"S32bits:" + struct.pack("<4I", 9000, 0, 5000, 0)])
def test_a_loader_that_names_other_bitstreams_is_refused(run, script, tmp_path, loader):
    """Also when every list is right."""
    with pytest.raises(SystemExit, match="built for other bitstreams"):
        run(build_output(tmp_path / "build", script, **{"loader.bin": loader}))


def test_the_check_sum_is_that_of_the_loader(script):
    """The same worked out bit by bit. With real images it was compared with the numbers in a real loader, by hand."""
    record = struct.pack(">I", 5) + b"12345" + b"\xff" * 3
    crc = 0xFFFFFFFF
    for (word,) in struct.iter_unpack("<I", record):
        crc ^= word
        for _ in range(32):
            crc = (crc << 1 ^ (0x04C11DB7 if crc >> 31 else 0)) & 0xFFFFFFFF
    assert script.check_sum(b"12345") == crc


def test_what_is_missing_or_wrong_stops_it(run, script, tmp_path, monkeypatch):
    (tmp_path / "empty").mkdir()
    folder = build_output(tmp_path / "build", script)
    (folder / "aoip.bit").unlink()
    for incomplete in (folder, tmp_path / "empty"):
        with pytest.raises(SystemExit, match="no complete build output"):
            run(incomplete)
    with pytest.raises(SystemExit, match="no whole program"):
        run(build_output(tmp_path / "half", script, "aoip", **{"aoip-program.bin": bytes(500)}))
    with pytest.raises(SystemExit, match="changes that are in no commit"):
        run(build_output(tmp_path / "changed", script, "aoip", changes="yes"))
    good = build_output(tmp_path / "good", script, "aoip")
    for commit, words in (("main", "no commit"), ("1a2b3c5", f"built from {COMMIT}, not from 1a2b3c5")):
        with pytest.raises(SystemExit, match=words):
            run(good, commit=commit)
    with pytest.raises(SystemExit, match="never goes into the repository"):
        run(good, out=SOURCE / "boxes/behringer-s32")
    monkeypatch.setattr(script, "holds_manufacturer_content", lambda *a: True)
    with pytest.raises(SystemExit, match="must not be distributed"):
        run(good)
    assert not (tmp_path / "out").exists()
