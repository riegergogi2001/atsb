# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Levels of support: only the program can call a firmware proven, and only on hardware like that of the proof."""
import json
from types import SimpleNamespace

import pytest

from conftest import SD8_MANIFEST, UPDATE, placeholder_bit
from firmware_files import choices_for, make
from atsb import cli
from atsb.core.errors import ManagerError
from atsb.core.fsutil import sha256_bytes, write_json
from atsb.operations.base import Job, Outcome
from atsb.operations.choices import versions_for
from atsb.operations.firmware import InstallFirmware, RestoreFactory, unproven
from atsb.operations.package_maker import make_package, recognise
from atsb.packages.levels import KNOWN, PLANNED, PROVEN, SIMULATED
from atsb.packages.registry import Registry
from atsb.platform.paths import SOURCE
from simulated import SimulatedStagebox

ALL = {"audio-safe", "keep-power"}


def asked(op):
    plan = op.prepare()
    assert plan.ready, plan.error
    return {a.id for a in plan.acknowledgements}


def change_manifest(root, **changes):
    path = root / SD8_MANIFEST
    write_json(path, json.loads(path.read_text("utf-8")) | changes)


def test_proven_firmware_asks_nothing_more(services):
    op = InstallFirmware(services)
    assert asked(op) == ALL and dict(op.plan.summary)["Level"] == "Proven"


def forget_the_way_back(root):
    path = root / "boxes/behringer-sd8/box.json"
    box = json.loads(path.read_text("utf-8"))
    del box["revisions"][0]["original"]["after_atsb"]
    write_json(path, box)


def test_a_proven_firmware_asks_when_the_way_back_was_never_tried(resource_copy, make_services, unit):
    """However well it is proven. The original firmware itself is the way back and asks nothing more."""
    forget_the_way_back(resource_copy)
    services = make_services(root=resource_copy)
    op = InstallFirmware(services)
    assert asked(op) == ALL | {"way-back"} and dict(op.plan.summary)["Level"] == "Proven"
    assert "Nobody has reported yet that the original firmware came back" in op.plan.acknowledgements[-1].text
    with pytest.raises(ManagerError) as e:
        op.run(Job(), ALL)
    assert e.value.code == "ACKNOWLEDGEMENT_MISSING" and not unit.reports
    definition, device = services.device().definition, services.device()
    shown = [v[0] for v in versions_for(services, definition)]
    ours, original = next(c for c in shown if c.ready), next(c for c in shown if c.is_original)
    for connected in (device, None):
        assert ours.level(services.registry, definition, connected) == PROVEN and not ours.one_click(services.registry, definition, connected)
        assert original.one_click(services.registry, definition, connected)
    assert op.run(Job(), ALL | {"way-back"}).outcome is Outcome.VERIFIED


def test_a_test_version_says_it_once(resource_copy, make_services):
    """One statement with both: not proven, and no known way back."""
    forget_the_way_back(resource_copy)
    change_manifest(resource_copy, level="simulated")
    op = InstallFirmware(make_services(root=resource_copy))
    assert asked(op) == ALL | {"unproven"} and "Nobody has reported yet" in op.plan.acknowledgements[-1].text


def test_yes_does_not_accept_an_untried_way_back(resource_copy, make_services, monkeypatch, tmp_path, unit, capsys):
    forget_the_way_back(resource_copy)
    services = make_services(root=resource_copy)
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    base = ["--data-dir", str(tmp_path / "data"), "install-firmware", "--yes"]
    assert cli.main(base) == 1 and not unit.reports and "add --accept-way-back" in capsys.readouterr().err
    assert cli.main([*base, "--accept-way-back"]) == 0 and unit.restarted


@pytest.mark.parametrize("change", [{"level": "simulated"}, {"payload_sha256": "0" * 64}])
def test_without_a_proof_it_asks(resource_copy, make_services, change, unit):
    """The manifest says simulated, or its proof is for another payload than the file has."""
    change_manifest(resource_copy, **change)
    op = InstallFirmware(make_services(root=resource_copy))
    assert asked(op) == ALL | {"unproven"}
    with pytest.raises(ManagerError) as e:
        op.run(Job(), ALL)
    assert e.value.code == "ACKNOWLEDGEMENT_MISSING" and not unit.reports
    assert op.run(Job(), ALL | {"unproven"}).outcome is Outcome.VERIFIED


def test_the_warning_says_whether_the_way_back_was_tried():
    boxes = {d.id: d for d in Registry(SOURCE).devices}
    said = {}
    for box in ("behringer-sd8", "behringer-sd16", "midas-dl32", "behringer-s32"):
        revision = next(r for r in boxes[box].revisions if r.original)
        said[box] = unproven(SimpleNamespace(name=boxes[box].marketing_name, revision=revision)).text
    assert all("not proven on a" in text and "at your own risk" in text for text in said.values())
    assert {box for box, text in said.items() if "Nobody has reported" not in text} == {"behringer-sd16", "midas-dl32"}
    original = unproven(SimpleNamespace(name="S32", revision=revision), original=True).text
    assert original.startswith("Writing the original firmware is not proven on a S32") and "ATSB firmware" not in original and "own risk" in original


def test_a_proof_is_for_one_kind_of_hardware(services):
    payload = services.registry.firmware[0].payload_sha256
    assert services.registry.proven(payload, "behringer-sd8", "A", "03.00")
    for other in (("behringer-sd8", "A", "03.01"), ("behringer-sd8", "B", "03.00"), ("behringer-sd16", "A", "03.00")):
        assert not services.registry.proven(payload, *other)


def test_a_package_cannot_call_itself_proven(services, tmp_path, usb):
    usb.devices[:] = [SimulatedStagebox("SD16 03.00")]
    p = make(services, tmp_path)
    write_json(p.root / f"{p.id}.json", p.data | {"level": "proven"})
    p = services.registry.local_firmware()[0][0]
    assert p.level == "proven" and "unproven" in asked(InstallFirmware(services, p))
    definition = services.device().definition
    assert choices_for(services, definition)[0].level(services.registry, definition, None) == SIMULATED


def test_the_same_build_with_another_header_is_proven(services, tmp_path, unit):
    """The build time is in the header of the file and is not sent: somebody's own identical build is the proven firmware."""
    known = services.registry.firmware[0]
    data = known.read().replace(b"2000/01/01", b"2001/02/03")
    assert data != known.read()
    rebuilt = tmp_path / "mine.bit"
    rebuilt.write_bytes(data)
    p = recognise(services, rebuilt)
    assert (p.name, p.version, p.local, p.sha256) == (known.name, known.version, True, sha256_bytes(data))
    assert asked(op := InstallFirmware(services, p)) == ALL
    op.run(Job(), ALL)
    assert unit.loaded_image(100) == services.payload(known)[:100]


def test_an_image_known_for_one_box_is_refused_for_another(services, tmp_path):
    """Also behind another header, and also when the first one was added on this computer."""
    known = services.registry.firmware[0].read().replace(b"2000/01/01", b"2001/02/03")
    for n, data in enumerate((known, placeholder_bit(b"\x77" * 256))):
        bit = tmp_path / f"{n}.bit"
        bit.write_bytes(data)
        words = {"name": "X", "version": "1.0", "revision": "A", "purpose": "x"}
        if n:
            make_package(services, bit, device="behringer-sd8", **words)
        with pytest.raises(ManagerError) as e:
            make_package(services, bit, device="behringer-sd16", **words)
        assert "known for behringer-sd8" in e.value.what


@pytest.mark.parametrize("claim", [{}, {"payload_sha256": "0" * 64}])
def test_a_manifest_laid_into_the_folder_by_hand_cannot_hide_the_box(services, tmp_path, usb, claim):
    """Its header, and what it says of its payload, are not those of the image that is known for the SD8."""
    usb.devices[:] = [u := SimulatedStagebox("SD16 03.00")]
    p = make(services, tmp_path)
    data = services.registry.firmware[0].read().replace(b"2000/01/01", b"2001/02/03")
    p.file.write_bytes(data)
    d = {k: v for k, v in p.data.items() if k != "payload_sha256"} | {"size": len(data), "sha256": sha256_bytes(data)} | claim
    write_json(p.root / f"{p.id}.json", d)
    found, refused = services.registry.local_firmware()
    assert found and not refused, "the manifest alone looks right"
    error = InstallFirmware(services, found[0]).prepare().error
    assert error.code == "WRONG_PACKAGE" and "known for behringer-sd8" in error.what and not u.reports


def test_original_firmware(services, factory_file, usb):
    assert asked(RestoreFactory(services, factory_file[0])) == ALL
    definition = services.device().definition
    a, b = definition.revisions
    assert services.registry.original_proven(definition, UPDATE, a)
    assert not services.registry.original_proven(definition, UPDATE, b)


def test_level_of_a_box(make_services, resource_copy, services):
    def levels(s):
        return {d.model: s.registry.level(d) for d in s.registry.devices}
    assert levels(services)["SD8"] == PROVEN and levels(services)["S32"] == PLANNED
    change_manifest(resource_copy, level="simulated")
    assert levels(make_services(root=resource_copy))["SD8"] == SIMULATED
    change_manifest(resource_copy, revisions=["B"])
    assert levels(make_services(root=resource_copy))["SD8"] == KNOWN, "a firmware for a revision that is refused"


@pytest.fixture
def run(monkeypatch, services, tmp_path):
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    return lambda *args: cli.main(["--data-dir", str(tmp_path / "data"), *args])


def foreign(services, tmp_path, **changes):
    """An SD8 package from elsewhere, under a name or an id that the program uses."""
    known = services.registry.firmware[0]
    image = tmp_path / "foreign.bit"
    image.write_bytes(data := placeholder_bit(b"\x99" * 256))
    write_json(tmp_path / "foreign.json", known.data | {
        "id": "foreign", "path": image.name, "size": len(data), "sha256": sha256_bytes(data)} | changes)
    return recognise(services, tmp_path / "foreign.json")


def test_the_id_of_a_known_firmware_is_taken(services, tmp_path, run, unit, capsys):
    known = services.registry.firmware[0]
    with pytest.raises(ManagerError) as e:
        foreign(services, tmp_path, id=known.id, name="Other", version="0.0.1")
    assert "has the same id" in e.value.what and not services.registry.local_firmware()[0]
    p = foreign(services, tmp_path, name="Other", version="0.0.1")          # and laid into the folder by hand
    write_json(p.root / "foreign.json", p.data | {"id": known.id})
    assert run("install-firmware", "--package", known.id, "--yes", "--accept-unproven") == 1 and not unit.reports
    assert "Two different firmwares have the id" in capsys.readouterr().err


def test_a_higher_version_from_elsewhere_does_not_replace_the_known_one(services, tmp_path, run, unit):
    known = services.registry.firmware[0]
    p = foreign(services, tmp_path, version="9.0")
    assert p.name == known.name and services.registry.firmware_for(services.device()) is known
    assert run("install-firmware", "--yes") == 0 and unit.loaded_image(100) == services.payload(known)[:100]


def test_yes_is_not_enough_for_a_special_write(services, tmp_path, run, unit, capsys):
    p, base = foreign(services, tmp_path, version="1.0"), ("install-firmware", "--yes", "--package", "foreign")
    services.state.set_device(services.device().key, model="behringer-sd8", firmware=f"{p.name} 1.1.1", version="1.1.1", status="written")
    for more in ((), ("--accept-unproven",), ("--accept-downgrade",)):
        assert run(*base, *more) == 1 and not unit.reports
        out = capsys.readouterr()
        assert "is not proven on a" in out.out and "with the older 1.0" in out.out and "add --accept-" in out.err
    assert run(*base, "--accept-unproven", "--accept-downgrade") == 0 and unit.restarted


def test_command_line_names_it_and_takes_a_package_by_id(monkeypatch, services, tmp_path, capsys, usb):
    usb.devices[:] = [u := SimulatedStagebox("SD16 03.00")]
    p = make(services, tmp_path, "Second", "0.1.0")
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    monkeypatch.setattr("builtins.input", lambda _: "no")
    base = ["--data-dir", str(tmp_path / "data")]
    assert cli.main([*base, "install-firmware", "--package", p.id]) == 3
    assert "not proven on a Behringer SD16 of this type" in capsys.readouterr().out and not u.reports
    assert cli.main([*base, "install-firmware", "--package", "nothing"]) == 1
    assert cli.main([*base, "install-firmware", "--package", p.id, "--yes", "--accept-unproven"]) == 0 and u.restarted
    assert cli.main([*base, "status"]) == 0
    out = capsys.readouterr().out
    assert "Box: Behringer SD8, Proven" in out and f"[{p.id}]" in out
