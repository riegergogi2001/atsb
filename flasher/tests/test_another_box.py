# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The program is generic: an invented box with an invented USB protocol (invented.py) works like the real ones, and no line of
the program knows it. SIMULATED hardware only."""
import json
from pathlib import Path

import pytest

from invented import ORIGINAL, LanternBackend, Unit, add_to, bare_services, files, image, manifest  # noqa: F401
from atsb.core.errors import ManagerError
from atsb.core.fsutil import write_json
from atsb.flashing import backends
from atsb.flashing.base import Image
from atsb.operations.base import Job, Outcome
from atsb.operations.choices import add_file, versions_for
from atsb.operations.firmware import InstallFirmware, RestoreFactory
from atsb.operations.package_maker import make_package, recognise
from simulated import SimulatedStagebox

ALL = {"audio-safe", "keep-power"}


@pytest.fixture
def lantern():
    return Unit()


@pytest.fixture
def services(bare_services, lantern):  # noqa: F811
    """One LB4 is connected."""
    LanternBackend.bus.append(lantern)
    return bare_services


def cards(services):
    box = next(d for d in services.registry.devices if d.model == "LB4")
    return {versions[0].name: versions[0] for versions in versions_for(services, box)}


def test_no_line_of_the_program_knows_it():
    source = Path(backends.__file__).parents[2]
    assert not [p for p in source.rglob("*.py") if "lantern" in p.read_text("utf-8").lower()]


def test_every_backend_only_sees_its_own_boxes(services, usb):
    usb.devices.append(SimulatedStagebox("SD16 03.00"))
    assert [d.name for d in services.scan()] == ["Behringer SD16", "Lantern LB4"]
    ids = {b.id: services.usb_ids(b.id) for b in services.backends.values()}
    assert ids == {"sdx-usb-hid": {(0x1397, 0x00D5), (0x1397, 0x00F5)}, "lantern-bulk": {(0x0F0F, 0x0042)}}


def test_recognised_without_a_controller_version(services):
    d = services.device()
    assert (d.name, d.revision.id, d.controller_version, d.problem) == ("Lantern LB4", "1", None, None)


def test_all_its_firmwares_and_the_original(services, tmp_path):
    assert list(cards(services)) == ["Bridge", "Mixer", "Original Lantern"]
    have = files(tmp_path)
    for name, choice in cards(services).items():
        assert not choice.ready
        add_file(services, choice, have[name.split()[0]])
    assert all(c.ready for c in cards(services).values())
    box = services.device().definition
    assert [c.level(services.registry, box, services.device()) for c in cards(services).values()] == [
        "proven", "simulated", "proven"]


def test_written_and_read_back(services, tmp_path, lantern):
    p = recognise(services, files(tmp_path)["Bridge"])
    op = InstallFirmware(services, p)
    plan = op.prepare()
    assert plan.ready and {a.id for a in plan.acknowledgements} == ALL
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.VERIFIED and "read back" in r.components[0].detail
    assert lantern.memory == image("Bridge")[24:]
    assert r.next_steps == ["Press MENU to leave the update mode."]
    assert "Behringer" not in json.dumps(r.as_dict()) + str(plan.summary)


def test_the_original_is_a_plain_file_without_a_controller_part(services, tmp_path, lantern):
    op = RestoreFactory(services, files(tmp_path)["Original"])
    assert op.prepare().ready and not op.updates_controller
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED and lantern.memory == ORIGINAL
    assert services.state.device("LAN1")["firmware"] == "Lantern 7.0 (factory)"


def test_own_image_needs_the_extra_confirmation(services, tmp_path, lantern):
    own = files(tmp_path)["Own"]
    assert recognise(services, own) is None, "no manifest: the words of the user are needed"
    p = make_package(services, own, name="Own", version="0.1", device="lantern-lb4", revision="1", purpose="Mine")
    assert p.file.suffix == ".lan" and p.format == "lantern-image"
    op = InstallFirmware(services, p)
    assert {a.id for a in op.prepare().acknowledgements} == ALL | {"unproven"}
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)
    assert not lantern.blocks


def test_interrupted_write_names_its_own_way_back(services, tmp_path, lantern):
    op = InstallFirmware(services, recognise(services, files(tmp_path)["Bridge"]))
    op.prepare()
    lantern.unplug_after = 2
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.FAILED and r.next_steps[0].startswith("MENU always brings the update mode back.")
    assert r.next_steps[1:] == ["Hold MENU.", "Switch it on.", "Connect USB when the display says LOAD."]
    assert services.state.device("LAN1")["status"] == "interrupted"


def test_memory_that_differs_is_a_failed_write(services, tmp_path, lantern):
    op = InstallFirmware(services, recognise(services, files(tmp_path)["Bridge"]))
    op.prepare()
    lantern.wears_out = True
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.FAILED and r.components[0].error.code == "VERIFY_FAILED"
    assert services.state.device("LAN1")["status"] == "interrupted"


def test_nothing_crosses_between_the_two_protocols(services, tmp_path, usb, lantern, factory_file):
    """Neither a package, nor an image, nor an official update."""
    bridge = recognise(services, files(tmp_path)["Bridge"])
    sd8 = services.registry.firmware_for(next(iter(_connected(services, usb, SimulatedStagebox()))))
    LanternBackend.bus.clear()
    assert InstallFirmware(services, bridge).prepare().error.code == "WRONG_PACKAGE"
    assert RestoreFactory(services, files(tmp_path)["Original"]).prepare().error.code == "WRONG_PACKAGE"
    device = services.device()
    with pytest.raises(ManagerError):
        services.backend(device).program(device, Image(services.payload(bridge), bridge.targets), lambda *a: None)
    assert not usb.devices[0].reports
    usb.devices.clear()
    LanternBackend.bus.append(lantern)
    assert InstallFirmware(services, sd8).prepare().error.code == "WRONG_PACKAGE"
    assert RestoreFactory(services, factory_file[0]).prepare().error.code == "WRONG_PACKAGE"
    with pytest.raises(ManagerError):       # an image of the other protocol, declared for this box
        bit = tmp_path / "x.bit"
        bit.write_bytes(services.payload(sd8))
        make_package(services, bit, name="X", version="1", device="lantern-lb4", revision="1", purpose="x")
    assert not lantern.blocks


def _connected(services, usb, unit):
    usb.devices.append(unit)
    return [d for d in services.scan() if d.key == unit.info["serial_number"]]


def test_same_serial_number_of_two_makers(services, usb):
    """The records do not mix, and neither box can be picked by a number that both have."""
    services.state.set_device("LAN1", model="lantern-lb4", firmware="Bridge 1.0", version="1.0", status="written")
    assert services.state.device("LAN1", "behringer-sd8") is None and services.state.device("LAN1", "lantern-lb4")
    usb.devices.append(SimulatedStagebox(serial="LAN1"))
    services.selected_key = "LAN1"
    with pytest.raises(ManagerError) as e:
        services.device()
    assert e.value.code == "MULTIPLE_DEVICES"


def test_the_command_line_does_not_guess_between_two_firmwares(services):
    """The box names no main firmware."""
    error = InstallFirmware(services).prepare().error
    assert error.code == "NO_FIRMWARE" and "Bridge, Mixer" in error.what


def test_a_package_does_not_replace_another_one_with_its_id(services, tmp_path):
    p = recognise(services, files(tmp_path)["Mixer"])
    (tmp_path / "own.lan").write_bytes(image("Own"))
    write_json(tmp_path / "own.json", manifest("Own", "1.0", "simulated") | {"path": "own.lan", "id": p.id})
    with pytest.raises(ManagerError) as e:
        recognise(services, tmp_path / "own.json")
    assert "has the same id" in e.value.what and services.registry.local_firmware()[0][0].name == "Mixer"


def test_a_box_without_its_backend_stops_the_start(resource_copy, make_services):
    add_to(resource_copy)
    with pytest.raises(ManagerError) as e:
        make_services(root=resource_copy)
    assert "no backend for lantern-lb4" in e.value.detail


def test_package_that_brings_more_than_an_image(services, tmp_path):
    """Only the manifest and the image are taken. Code beside them, or named as the image, stays where it is."""
    folder = tmp_path / "from somebody"
    folder.mkdir()
    (folder / "own.lan").write_bytes(data := image("Own"))
    (folder / "own.py").write_text("raise SystemExit")
    d = manifest("Own", "1.0", "proven") | {"path": "own.lan"}
    write_json(folder / "own.json", d)
    p = recognise(services, folder / "own.json")
    assert p.file.read_bytes() == data and "level" not in p.data
    assert sorted(x.suffix for x in p.root.iterdir()) == [".json", ".lan"]
    write_json(folder / "own.json", d | {"path": "own.py", "size": 16, "version": "1.1"})
    with pytest.raises(ManagerError):
        recognise(services, folder / "own.json")
    write_json(folder / "own.json", d | {"id": "../../escape", "version": "1.2"})
    with pytest.raises(ManagerError):
        recognise(services, folder / "own.json")
