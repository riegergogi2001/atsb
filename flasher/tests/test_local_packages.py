# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Firmware files added on this computer: made, found, refused. Placeholder content and simulated stageboxes only."""
import json

import pytest

from conftest import UPDATE
from firmware_files import SD16, choices_for, make
from atsb import cli
from atsb.core.errors import ManagerError
from atsb.core.fsutil import sha256_file
from atsb.operations.base import Job, Outcome
from atsb.operations.choices import add_file
from atsb.operations.firmware import InstallFirmware, is_downgrade
from simulated import SimulatedStagebox

ALL = {"audio-safe", "keep-power"}


@pytest.fixture
def sd16(usb):
    usb.devices[:] = [u := SimulatedStagebox("SD16 03.00")]
    return u


def choices(services):
    return {c.name: c for c in choices_for(services, next(d for d in services.registry.devices if d.model == "SD16"))}


def code(call, *a, **k):
    with pytest.raises(ManagerError) as e:
        call(*a, **k)
    return e.value.code


def test_choices_come_from_data(services, tmp_path):
    assert list(choices(services)) == ["ATSB for SoundGrid", "Original Behringer"]
    assert not any(c.ready for c in choices(services).values())
    for name in ("Third", "Second", "ATSB for SoundGrid"):
        make(services, tmp_path, name)
    found = choices(services)
    assert list(found) == ["ATSB for SoundGrid", "Second", "Third", "Original Behringer"], "a fourth firmware needs no code"
    assert found["Second"].ready and found["Second"].local and found["Second"].note == "Note of Second"
    assert found["ATSB for SoundGrid"].purpose == "For ATSB for SoundGrid" and not found["Original Behringer"].ready


def test_written_package_is_the_chosen_one(services, tmp_path, sd16):
    make(services, tmp_path, "ATSB for SoundGrid")
    p = make(services, tmp_path, "Second", "9.0")
    op = InstallFirmware(services, p)
    assert op.prepare().ready
    assert op.run(Job(), ALL | {"unproven"}).outcome is Outcome.VERIFIED
    payload = services.payload(p)
    assert sd16.loaded_image(len(payload)) == payload
    assert choices(services)["Second"].recorded_version(services.state.device(sd16.info["serial_number"])) == "9.0"
    assert services.registry.firmware_for(services.device()).name == "ATSB for SoundGrid", "a higher number of another firmware"


def test_newest_version_is_offered(services, tmp_path):
    make(services, tmp_path, version="1.10.0")
    make(services, tmp_path, version="1.9.0")
    assert choices(services)["ATSB for SoundGrid"].version == "1.10.0"


def test_tampered_image_is_refused(services, tmp_path, sd16):
    p = make(services, tmp_path)
    data = bytearray(p.file.read_bytes())
    data[300000] ^= 1
    p.file.write_bytes(data)
    c = choices(services)["ATSB for SoundGrid"]
    assert not c.ready and "changed" in c.problem
    assert InstallFirmware(services, p).prepare().error.code == "LOCAL_PACKAGE_DAMAGED" and not sd16.reports


def test_missing_image_can_be_chosen_again(services, tmp_path):
    p = make(services, tmp_path)
    p.file.unlink()
    c = choices(services)["ATSB for SoundGrid"]
    assert not c.ready and not c.problem and c.version == "1.2.0"
    wrong = tmp_path / "wrong.bit"
    wrong.write_bytes(b"x")
    assert code(add_file, services, c, wrong) == "PACKAGE_INVALID"
    add_file(services, c, tmp_path / "ATSB for SoundGrid-1.2.0.bit")
    assert choices(services)["ATSB for SoundGrid"].ready


def test_package_of_another_computer(services, make_services, tmp_path):
    p = make(services, tmp_path, "Second")
    folder = tmp_path / "from elsewhere"
    p.root.rename(folder)
    p.root.mkdir()
    slot = choices(services)["ATSB for SoundGrid"]
    manifest = folder / f"{p.id}.json"
    assert code(add_file, services, slot, manifest) == "PACKAGE_INVALID", "another firmware than the one clicked"
    d = json.loads(manifest.read_text("utf-8")) | {"name": "ATSB for SoundGrid"}
    manifest.write_text(json.dumps(d))
    add_file(services, slot, manifest)
    assert choices(services)["ATSB for SoundGrid"].ready


@pytest.mark.parametrize("change", [{"sha256": "0"}, {"path": "../x.bit"}, {"kind": "driver"}, {"revisions": [1]},
                                    {"note": 5}, {"version": "x"}])
def test_bad_manifest_is_set_aside(services, tmp_path, change):
    p = make(services, tmp_path)
    make(services, tmp_path, "Second")
    path = p.root / f"{p.id}.json"
    path.write_text(json.dumps(p.data | change))
    found, refused = services.registry.local_firmware()
    assert [x.name for x in found] == ["Second"] and list(refused) == [path.name]


def test_embedded_image_cannot_be_relabelled(services, tmp_path):
    sd8 = services.registry.firmware[0]
    services.registry.local.save(sd8.data | {"id": "x", "device": "behringer-sd16"}, sd8.file.read_bytes(), [])
    found, refused = services.registry.local_firmware()
    assert not found and "already pinned for behringer-sd8" in refused["x.json"]


@pytest.mark.parametrize("change", [
    {"device": "behringer-sd8"}, {"revision": "B"}, {"controller": "01.02"}])
def test_package_for_other_hardware(services, tmp_path, sd16, change):
    if change == {"device": "behringer-sd8"}:
        p = make(services, tmp_path, **change)
        assert InstallFirmware(services, p).prepare().error.code == "WRONG_PACKAGE" and not sd16.reports
    else:
        assert code(make, services, tmp_path, **change) == "PACKAGE_INVALID"


def test_controller_version_of_the_package(services, tmp_path, sd16):
    p = make(services, tmp_path)
    p.data["controller_versions"] = ["02.00"]
    assert InstallFirmware(services, p).prepare().error.code == "WRONG_PACKAGE" and not sd16.reports


@pytest.mark.parametrize("change", [{"name": "Original Behringer"}, {"name": "!!"}, {"version": "abc"}, {"purpose": ""},
                                    {"version": "../1"}, {"device": "behringer-s16"}])
def test_maker_refuses(services, tmp_path, change):
    with pytest.raises((ManagerError, OSError)):
        name = change.pop("name", None)
        bit = tmp_path / "x.bit"
        from conftest import placeholder_bit
        from atsb.operations.package_maker import make_package
        bit.write_bytes(placeholder_bit(b"\x01" * 256))
        make_package(services, bit, **({"name": name or "ATSB for SoundGrid", "version": "1.0", "device": "behringer-sd16",
                                        "revision": "A", "purpose": "x", "controller": "03.00"} | change))
    assert not list(services.paths.local_firmware.iterdir())


def test_maker_refuses_what_is_no_image(services, tmp_path):
    from atsb.operations.package_maker import make_package
    for n, data in enumerate((b"", b"hello", bytes(600000), b"\x00\x09" + b"\0" * 20)):
        bit = tmp_path / f"{n}.bit"
        bit.write_bytes(data)
        with pytest.raises(ManagerError):
            make_package(services, bit, name="ATSB for SoundGrid", version="1.0", device="behringer-sd16", revision="A",
                         purpose="x", controller="03.00")


def test_manifest_that_points_at_too_much(services, tmp_path, monkeypatch):
    """The image that a manifest names is measured before it is read."""
    from atsb.operations import package_maker
    p = make(services, tmp_path)
    monkeypatch.setattr(package_maker, "MAX_FILE", 1000)
    monkeypatch.setattr(type(p), "read", lambda _: pytest.fail("it was read"))
    with pytest.raises(ManagerError) as e:
        package_maker.recognise(services, p.root / f"{p.id}.json")
    assert "too large" in e.value.what


def test_original_is_copied_and_checked_at_every_use(services, tmp_path, factory_file, sd16):
    source = factory_file[0]
    add_file(services, choices(services)["Original Behringer"], source)
    source.unlink()
    c = choices(services)["Original Behringer"]
    assert c.ready and c.version == "3.1"
    op = c.operation(services)
    assert op.prepare().ready
    data = bytearray(services.original.path(UPDATE).read_bytes())
    data[0x200 + 1000] ^= 1
    services.original.path(UPDATE).write_bytes(data)
    assert c.operation(services).prepare().error.code == "FACTORY_FILE_INVALID"
    assert not choices(services)["Original Behringer"].ready and choices(services)["Original Behringer"].problem
    assert not sd16.reports


def test_refused_original_keeps_the_earlier_copy(services, tmp_path, factory_file):
    services.original.add(factory_file[0])
    bad = tmp_path / "bad.exe"
    bad.write_bytes(b"MZ" + bytes(300))
    assert code(services.original.add, bad) == "FACTORY_FILE_INVALID"
    services.original.load(UPDATE)


def test_versions_of_two_firmwares_do_not_compare(services, tmp_path):
    p = make(services, tmp_path)
    assert is_downgrade({"firmware": "ATSB for SoundGrid 1.3.0", "version": "1.3.0"}, p)
    assert not is_downgrade({"firmware": "Second 9.0", "version": "9.0"}, p)
    assert not is_downgrade({"firmware": "ATSB for SoundGrid 1.2.0", "version": "1.2.0"}, p) and not is_downgrade(None, p)


def test_same_version_with_other_content(services, tmp_path):
    from conftest import placeholder_bit
    from atsb.operations.package_maker import make_package
    p = make(services, tmp_path)
    make(services, tmp_path, note="another note")                   # the same image: only the texts change
    assert choices(services)["ATSB for SoundGrid"].note == "another note"
    bit = tmp_path / "other.bit"
    bit.write_bytes(placeholder_bit(b"\x33\xcc" * 128))
    values = {"name": "ATSB for SoundGrid", "version": "1.2.0", "purpose": "x", **SD16}
    assert code(make_package, services, bit, **values) == "PACKAGE_INVALID"
    assert choices(services)["ATSB for SoundGrid"].package.sha256 == p.sha256 and choices(services)["ATSB for SoundGrid"].ready
    # also when the earlier one came from another computer, with an id of its own
    (p.root / f"{p.id}.json").rename(p.root / "elsewhere.json")
    assert code(make_package, services, bit, **values) == "PACKAGE_INVALID"
    make_package(services, bit, replace=True, **values)
    found, _ = services.registry.local_firmware()
    assert [x.sha256 for x in found] == [sha256_file(bit)]


def test_version_of_an_embedded_package_is_taken(make_services, sd16_resources, tmp_path):
    services = make_services(root=sd16_resources)
    embedded = next(p for p in services.registry.firmware if p.device == "behringer-sd16")
    embedded.data["name"] = "Second"
    for replace in (False, True):
        assert code(make, services, tmp_path, "Second", "0.1.0", replace=replace) == "PACKAGE_INVALID"
    make(services, tmp_path, "Second", "0.2.0")


def test_local_package_is_marked_on_the_operation_page(services, tmp_path, sd16):
    make(services, tmp_path)
    plan = InstallFirmware(services).prepare()
    assert dict(plan.summary)["To write"] == "ATSB for SoundGrid 1.2.0 (local)"


def test_no_file_name_of_the_official_update_in_the_log(services, factory_file, sd16, caplog, tmp_path):
    from atsb.operations.firmware import RestoreFactory
    caplog.set_level("DEBUG")
    named = factory_file[0].rename(tmp_path / "invoice-of-a-client.exe")
    services.original.add(named)
    RestoreFactory(services, named).prepare()
    RestoreFactory(services, tmp_path / "invoice-gone.exe").prepare()
    assert caplog.records and "invoice" not in caplog.text


def test_commands(monkeypatch, services, tmp_path, factory_file, capsys, unit):
    from conftest import placeholder_bit
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    base = ["--data-dir", str(tmp_path / "data")]
    bit = tmp_path / "top.bit"
    bit.write_bytes(placeholder_bit(b"\x02" * 256))
    assert cli.main([*base, "make-package", str(bit), "--name", "Second", "--version", "0.1", "--device", "behringer-sd16",
                     "--revision", "A", "--purpose", "For tests", "--controller", "03.00"]) == 0
    assert sha256_file(bit) in capsys.readouterr().out
    bit.write_bytes(placeholder_bit(b"\x03" * 256))
    again = ["make-package", str(bit), "--name", "Second", "--version", "0.1", "--device", "behringer-sd16", "--revision",
             "A", "--purpose", "For tests", "--controller", "03.00"]
    assert cli.main([*base, *again]) == 1 and "--replace" in capsys.readouterr().err
    assert cli.main([*base, *again, "--replace"]) == 0
    assert cli.main([*base, "add-firmware", str(bit)]) == 0, "known by now"
    bit.write_bytes(placeholder_bit(b"\x04" * 256))
    capsys.readouterr()
    assert cli.main([*base, "add-firmware", str(bit)]) == 1 and "make-package" in capsys.readouterr().err
    known = services.registry.firmware[0]
    bit.write_bytes(known.read())
    assert cli.main([*base, "add-firmware", str(bit)]) == 0 and f"[{known.id}]" in capsys.readouterr().out
    assert cli.main([*base, "add-original", str(factory_file[0])]) == 0
    assert cli.main([*base, "add-original", str(bit)]) == 1
    assert cli.main([*base, "status"]) == 0 and "Local: Second 0.1" in capsys.readouterr().out
    assert choices(services)["Second"].ready and choices(services)["Original Behringer"].ready and not unit.reports
