import json
from pathlib import Path

import pytest

from conftest import SD8_MANIFEST, placeholder_bit
from firmware_files import choices_for

from atsb.core.errors import CATALOG, ManagerError
from atsb.core.fsutil import sha256_bytes
from atsb.devices.base import RawDevice, identify
from atsb.flashing.backends import sdx_protocol
from atsb.packages.manifest import ManifestError, validate_manifest, version_key
from atsb.operations.choices import add_file, first_version, versions_for
from atsb.operations.firmware import is_downgrade
from atsb.packages.registry import Registry
from atsb.platform.paths import SOURCE


@pytest.fixture
def reg(resources):
    return Registry(resources)


def raw(product="SD8  03.00", pid=0x00D5, vid=0x1397, serial="S1"):
    return RawDevice(b"p", vid, pid, product, serial)


@pytest.mark.parametrize("device, problem", [
    (raw(), None),
    (raw("SD8  01.03"), "CONTROLLER_OUTDATED"),
    (raw("SD8  00.00"), "CONTROLLER_OUTDATED"),
    (raw("SD8  03.01"), "CONTROLLER_OUTDATED"),          # unknown, so not assumed compatible
    (raw("SD16 03.00", pid=0x00F5), "UNSUPPORTED_DEVICE"),
    (raw(pid=0x00F5), "UNSUPPORTED_DEVICE"),             # revision B
    (raw(pid=0x1234), "UNKNOWN_REVISION"),
    (raw(""), "UNKNOWN_REVISION"),
    (raw("SD8"), "UNKNOWN_REVISION"),
    (raw("SD88 03.00"), "UNKNOWN_REVISION"),
    (raw(vid=0x1111), "UNKNOWN_REVISION"),
])
def test_identification(reg, device, problem):
    d = identify(device, reg.devices)
    assert d.problem == problem
    if problem:
        with pytest.raises(ManagerError) as e:
            reg.firmware_for(d)
        assert e.value.code == problem
    else:
        assert (d.name, d.revision.id) == ("Behringer SD8", "A")
        assert reg.firmware_for(d).id == "openstagebox-sd8-1.1.1"


def test_sd16_is_identified_apart_from_the_sd8(reg):
    d = identify(raw("SD16 03.00"), reg.devices)
    assert (d.problem, d.name, d.revision.id) == (None, "Behringer SD16", "A")
    assert identify(raw("SD16 01.02"), reg.devices).problem == "CONTROLLER_OUTDATED"
    with pytest.raises(ManagerError) as e:
        reg.firmware_for(d)
    assert e.value.code == "NO_FIRMWARE"


def test_a_unit_that_two_definitions_claim_is_refused(resource_copy):
    """Copied from the SD16, with a pattern that is too wide: neither box is taken."""
    path = resource_copy / "boxes/behringer-sd16/box.json"
    wide = json.loads(path.read_text("utf-8")) | {"id": "acme-x16", "product_pattern": ".*(?P<major>..)\\.(?P<minor>..)"}
    (resource_copy / "boxes/acme-x16").mkdir()
    (resource_copy / "boxes/acme-x16/box.json").write_text(json.dumps(wide), "utf-8")
    reg = Registry(resource_copy)
    d = identify(raw("SD16 03.00"), reg.devices)
    assert (d.definition, d.problem, d.supported) == (None, "AMBIGUOUS_DEVICE", False)
    for use in (reg.firmware_for, reg.original_for):
        with pytest.raises(ManagerError) as e:
            use(d)
        assert e.value.code == "AMBIGUOUS_DEVICE"


def test_packages_are_intact(reg):
    reg.firmware[0].verify()
    assert reg.verify_index() == {}


def test_newest_compatible_package_is_selected(resource_copy, monkeypatch):
    path = resource_copy / SD8_MANIFEST
    d = json.loads(path.read_text())
    for version, minimum, revs in (("1.1.10", "0.9.0", ["A"]), ("1.2.0", "99.0.0", ["A"]), ("1.3.0", "0.9.0", ["B"])):
        (path.parent / f"{version}.json").write_text(json.dumps(
            d | {"id": version, "version": version, "minimum_manager_version": minimum, "revisions": revs}))
    r = Registry(resource_copy)
    assert r.firmware_for(identify(raw(), r.devices)).version == "1.1.10"


def test_a_proven_version_comes_before_a_newer_test_version(resource_copy, make_services):
    """In the window and on the command line. Without a proven one, the newest."""
    path = resource_copy / SD8_MANIFEST
    d = json.loads(path.read_text())
    image = placeholder_bit(b"\x5a\xa5" * 128)
    (path.parent / "newer.bit").write_bytes(image)
    newer = d | {"id": "newer", "version": "9.0.0", "path": "newer.bit", "size": len(image), "sha256": sha256_bytes(image),
                 "payload_sha256": sha256_bytes(sdx_protocol.strip_bit_header(image))}
    for level, shown in (("simulated", d["version"]), ("proven", "9.0.0")):
        (path.parent / "9.0.0.json").write_text(json.dumps(newer | {"level": level}))
        s = make_services(resource_copy)
        device = identify(raw(), s.registry.devices)
        versions = next(v for v in versions_for(s, device.definition) if v[0].name == d["name"])
        assert [v.version for v in versions][:2] == ["9.0.0", d["version"]], "the list stays newest first"
        for unit in (device, None):
            assert first_version(versions, s.registry, device.definition, unit).version == shown
        main = device.definition.firmware_choices[0]["name"]
        if d["name"] == main:
            assert s.registry.firmware_for(device).version == shown
    path.write_text(json.dumps(d | {"level": "simulated"}))
    (path.parent / "9.0.0.json").write_text(json.dumps(newer | {"level": "simulated"}))
    s = make_services(resource_copy)
    versions = next(v for v in versions_for(s, device.definition) if v[0].name == d["name"])
    assert first_version(versions, s.registry, device.definition, device).version == "9.0.0"


def test_the_first_choice_of_each_box():
    """Of the real manifests: what somebody gets who only connects the box and clicks."""
    r = Registry(Path(__file__).resolve().parents[2])
    unit = identify(raw("SD16 03.00"), r.devices)
    proven = [p.version for p in r.firmware if p.device == "behringer-sd16" and p.name == "ATSB for SoundGrid" and p.data["level"] == "proven"]
    assert r.firmware_for(unit).version == max(proven, key=version_key)


def test_corrupted_resources_are_refused(resource_copy):
    r = Registry(resource_copy)
    fw = r.firmware[0]
    data = bytearray(fw.file.read_bytes())
    data[300000] ^= 1
    fw.file.write_bytes(data)
    (fw.root / "extra.dll").write_bytes(b"x")
    for use in (fw.verify, fw.read):
        with pytest.raises(ManagerError) as e:
            use()
        assert e.value.code == "RESOURCE_CORRUPTED"
    assert sorted(r.verify_index().values()) == ["modified", "unexpected"]


@pytest.mark.parametrize("change", [
    {"sha256": None}, {"sha256": "12"}, {"kind": "x"}, {"size": "1"}, {"version": "abc"}, {"path": "../x"},
    {"path": "/etc/x"}, {"path": "C:\\x"}, {"revisions": "A"}])
def test_manifest_validation(resources, change):
    d = json.loads((resources / SD8_MANIFEST).read_text())
    validate_manifest(d)
    with pytest.raises(ManifestError):
        validate_manifest(d | change)


def test_broken_manifest_is_a_clear_error(resource_copy):
    (resource_copy / SD8_MANIFEST).write_text("{")
    with pytest.raises(ManagerError) as e:
        Registry(resource_copy)
    assert e.value.code == "RESOURCE_CORRUPTED"


def test_every_error_is_actionable():
    for code in CATALOG:
        e = ManagerError(code)
        assert e.title and e.what and e.modified and e.next_steps
        assert "something went wrong" not in (e.title + e.what).lower()
    assert version_key("1.10") > version_key("1.9")


def test_the_program_ships_manifests_without_images(resource_copy, make_services, unit, tmp_path):
    """The image comes from the user. A manifest without it is no damage, and the bare file is enough: its hash is known."""
    assert not any(p.file.exists() for p in Registry(SOURCE).firmware)
    bit = tmp_path / "from-the-release.bit"
    Registry(resource_copy).firmware[0].file.rename(bit)
    s = make_services(root=resource_copy)
    device = s.device()
    with pytest.raises(ManagerError) as e:
        s.payload(s.registry.firmware_for(device))
    assert e.value.code == "IMAGE_MISSING"
    choice = next(c for c in choices_for(s, device.definition) if c.name == "SoundGrid for SD8")
    assert not choice.ready and not choice.problem
    wrong = tmp_path / "other.bit"
    wrong.write_bytes(placeholder_bit(b"another"))
    with pytest.raises(ManagerError):
        add_file(s, choice, wrong)
    add_file(s, choice, bit)
    assert s.payload(next(p for p in s.registry.made_for(device.definition.id) if p.file.is_file()))


def test_a_record_with_a_version_that_no_longer_counts(services):
    """Earlier programs took “01.2” as a version. It cannot be compared: the page still opens, and the write asks."""
    p = services.registry.firmware[0]
    assert is_downgrade({"version": "01.2", "firmware": f"{p.name} 01.2"}, p)
    assert not is_downgrade({"version": "01.2", "firmware": "Another 01.2"}, p)
