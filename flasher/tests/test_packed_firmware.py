# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Firmware inside the program beside packages added on this computer: one content is one line, one firmware is one row, whatever the
local names are. And a further firmware of a box needs its manifest only. SIMULATED stageboxes, placeholder images."""
import json

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from conftest import SD8_MANIFEST, pin_placeholder, placeholder_bit, write_index  # noqa: E402
from atsb.core.errors import ManagerError  # noqa: E402
from atsb.operations.choices import versions_for  # noqa: E402
from atsb.operations.firmware import InstallFirmware  # noqa: E402
from atsb.operations.package_maker import make_package  # noqa: E402
from atsb.packages.manifest import ManifestError, validate_manifest  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402

NEW, OLD = b"\x21\x84" * 128, b"\x42\x18" * 128
KEY = "SIM0000000000001"


@pytest.fixture
def services(resource_copy, make_services, usb):
    """The program knows a made-up second firmware of the SD16, 0.2.0, by its manifest alone: box.json does not name it."""
    d = json.loads((resource_copy / SD8_MANIFEST).read_text("utf-8")) | {
        "id": "sd16-pigeon-0.2.0", "name": "ATSB for Pigeons", "short": "Pigeons", "version": "0.2.0", "purpose": "For letters", "level": "simulated",
        "device": "behringer-sd16", "path": "pigeon.bit", "facts": {"Sample rate": "slow"}}
    pin_placeholder(resource_copy / "boxes/behringer-sd16/pigeon/0.2.0.json", d, NEW)
    write_index(resource_copy)
    usb.devices.clear()
    return make_services(root=resource_copy)


def add(services, folder, name, version, content):
    bit = folder / f"{version}.bit"
    bit.write_bytes(placeholder_bit(content))
    return make_package(services, bit, name=name, version=version, device="behringer-sd16", revision="A", purpose="Mine", controller="03.00")


def rows(services):
    box = next(d for d in services.registry.devices if d.id == "behringer-sd16")
    return {v[0].name: [(c.version, c.local) for c in v] for v in versions_for(services, box)}


def test_its_manifest_alone_makes_a_row(services, open_window):  # noqa: F811
    assert "Pigeons" not in json.dumps([dict(c) for d in services.registry.devices for c in d.firmware_choices])
    gui = open_window(services)
    gui.w.home.pick_model("behringer-sd16")
    gui.connect(SimulatedStagebox("SD16 03.00"))
    row = gui.rows()["ATSB for Pigeons"]
    assert (row.name.text(), row.purpose.text(), row.versions.text(), row.level.text()) == ("Pigeons", "Letters", "0.2.0", "Test")
    assert "Sample rate: slow" in row.info._info().text() and gui.button_for("ATSB for Pigeons").text() == "Check 0.2.0…"


@pytest.mark.parametrize("name, version", [("Pigeons", "0.2.0"), ("ATSB for Pigeons", "0.2.0"), ("My own name", "7.0")])
def test_the_same_content_is_shown_once(services, tmp_path, name, version):
    add(services, tmp_path, name, version, NEW)
    assert rows(services)["ATSB for Pigeons"] == [("0.2.0", False)] and "My own name" not in rows(services) and "Pigeons" not in rows(services)


@pytest.mark.parametrize("name", ["Pigeons", "ATSB for Pigeons"])
def test_an_older_local_version_stands_in_the_same_row(services, tmp_path, name, open_window):  # noqa: F811
    add(services, tmp_path, "Pigeons", "0.2.0", NEW)
    add(services, tmp_path, name, "0.1.0", OLD)
    assert rows(services)["ATSB for Pigeons"] == [("0.2.0", False), ("0.1.0", True)] and "Pigeons" not in rows(services)
    gui = open_window(services)
    gui.connect(box := SimulatedStagebox("SD16 03.00"))
    menu = gui.rows()["ATSB for Pigeons"].open_versions()
    menu.actions()[1].trigger()
    menu.close()
    gui.idle()
    row = gui.rows()["ATSB for Pigeons"]
    assert row.name.text() == "Pigeons" and row.versions.text() == "0.1.0 (local)"
    gui.check("ATSB for Pigeons")
    gui.read_all()
    gui.start()
    assert box.restarted and services.state.device(KEY)["firmware"] == f"{name} 0.1.0"
    gui.w.open_home()
    gui.connect(box)
    assert "Last written from this computer: 0.1.0" in row.info._info().text()


def test_another_firmware_keeps_its_row(services, tmp_path):
    add(services, tmp_path, "Doves", "0.1.0", OLD)
    assert list(rows(services)) == ["ATSB for SoundGrid", "ATSB for Pigeons", "Doves", "Original Behringer"]


def test_a_damaged_image_of_the_program_does_not_hide_the_local_one(services, tmp_path):
    p = add(services, tmp_path, "Pigeons", "0.2.0", NEW)
    next(x for x in services.registry.firmware if x.id == "sd16-pigeon-0.2.0").file.write_bytes(b"x")
    assert rows(services)["ATSB for Pigeons"] == [("0.2.0", True)] and p.local


def test_older_is_older_under_both_names(services, tmp_path, usb):
    """The new version was written under its long name, the older file calls itself by the short one."""
    p = add(services, tmp_path, "Pigeons", "0.1.0", OLD)
    usb.devices.append(SimulatedStagebox("SD16 03.00"))
    for name in ("ATSB for Pigeons", "Pigeons"):
        services.state.set_device(KEY, model="behringer-sd16", firmware=f"{name} 0.2.0", version="0.2.0", status="written")
        assert "downgrade" in {a.id for a in InstallFirmware(services, p).prepare().acknowledgements}, name
    services.state.set_device(KEY, model="behringer-sd16", firmware="Doves 0.2.0", version="0.2.0", status="written")
    assert "downgrade" not in {a.id for a in InstallFirmware(services, p).prepare().acknowledgements}


@pytest.mark.parametrize("name", ["Pigeons", "ATSB for Pigeons"])
def test_the_version_of_a_known_firmware_cannot_be_taken_by_another_file(services, tmp_path, name):
    with pytest.raises(ManagerError) as e:
        add(services, tmp_path, name, "0.2.0", OLD)
    assert "exists already, with other content" in e.value.what and not services.registry.local_firmware()[0]
    add(services, tmp_path, "ATSB for Pigeons", "0.1.0", OLD)
    with pytest.raises(ManagerError):
        add(services, tmp_path, "Pigeons", "0.1.0", b"\x99\x66" * 128)


@pytest.mark.parametrize("width", [720, 880])
def test_a_known_fault_stands_beside_the_button(services, open_window, monkeypatch, width):  # noqa: F811
    """From the manifest, for exactly the version that has it, and never cut."""
    monkeypatch.setattr(services.registry, "proven", lambda *_: True)
    known = next(p for p in services.registry.firmware if p.id == "sd16-pigeon-0.2.0")
    gui = open_window(services)
    gui.w.resize(width, 528)
    gui.connect(SimulatedStagebox("SD16 03.00"))
    gui.button_for("ATSB for Pigeons")
    assert gui.seen() == "Unplug all XLRs, keep USB"
    known.data["fault"] = {"text": "Rare loud click", "fixed_in": "1.4.0"}
    gui.connect(SimulatedStagebox("SD16 03.00"))
    gui.wait(ms=30)
    assert gui.seen() == "Rare loud click, fixed in 1.4.0  Unplug all XLRs, keep USB" and gui.bar.write.isEnabled()
    assert gui.bar.write.mapTo(gui.w, gui.bar.write.rect().topRight()).x() < width - 20
    services.state.set_device(KEY, model="behringer-sd16", firmware="ATSB for Pigeons 9.0", version="9.0", status="written")
    gui.connect(SimulatedStagebox("SD16 03.00"))
    gui.wait(ms=30)
    assert gui.seen() == "Older. Rare loud click, fixed in 1.4.0  Unplug all XLRs, keep USB", "one does not hide the other"


def test_the_faults_of_the_repository_are_in_the_manifests():
    from atsb.packages.registry import Registry
    from atsb.platform.paths import SOURCE
    faults = {p.version: p.data["fault"] for p in Registry(SOURCE).firmware if "fault" in p.data and p.root.name == "soundgrid"}
    assert faults == dict.fromkeys(("1.2.0", "1.3.0"), {"text": "Rare loud click", "fixed_in": "1.4.0"})


@pytest.mark.parametrize("fault", [{}, {"text": "x"}, {"text": "", "fixed_in": "1"}, {"text": "x" * 25, "fixed_in": "1"}, {"text": "x", "fixed_in": "soon"},
                                   {"text": "x", "fixed_in": 1}, {"text": 1, "fixed_in": "1"}])
def test_a_wrong_fault_is_refused(services, fault):
    with pytest.raises(ManifestError):
        validate_manifest(services.registry.firmware[0].data | {"fault": fault})
