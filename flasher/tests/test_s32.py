# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The S32 with its Lattice FPGA: which blocks are sent, the way back, and what must never be written. SIMULATED hardware only."""
import logging
import lzma
import zipfile
import zlib
from dataclasses import replace

import pytest

from atsb.core.errors import ManagerError
from atsb.core.fsutil import sha256_bytes, write_json
from atsb.devices.base import RawDevice, identify
from atsb.diagnostics import report
from atsb.flashing import factory
from atsb.flashing.backends import s32_image as s32
from atsb.flashing.base import Image
from atsb.operations.base import Job, Outcome
from atsb.operations.choices import add_file, versions_for
from atsb.operations.firmware import InstallFirmware, RestoreFactory
from atsb.operations.package_maker import make_package
from atsb.packages.registry import Registry
from s32_box import (ORIGINAL_BIT, ORIGINAL_PROGRAM, PATTERN, SimulatedS32, bit, combined_parts, official, original_program, package, program,  # noqa: F401
                     s32_root, s32_services, s32_unit, s32_usb, sent, single_parts)
from simulated import SimulatedStagebox, factory_updater

ALL = {"audio-safe", "keep-power", "unproven"}
KEY = "S32SIM1"


@pytest.fixture
def services(s32_services):  # noqa: F811
    return s32_services


@pytest.fixture
def unit(s32_unit):  # noqa: F811
    return s32_unit


@pytest.fixture
def usb(s32_usb):  # noqa: F811
    return s32_usb


def sd_package(services):
    """The image for the SD8 that the tests have. Its FPGA and its protocol are those of the SD16."""
    return services.registry.firmware[0]


def write(services, op):
    plan = op.prepare()
    assert plan.ready, plan.error
    assert {a.id for a in plan.acknowledgements} == ALL, "never one click: nothing of the S32 is proven"
    return op.run(Job(), ALL)


# -- what is recognised ----------------------------------------------------------------------------

@pytest.mark.parametrize("product", ["", "S32", "S32  03.10", "anything\0", "two\nlines"])
def test_the_usb_id_alone_tells_the_model(services, usb, product):
    usb.devices[:] = [SimulatedS32(product)]
    d = services.device()
    assert (d.name, d.revision.id, d.controller_version, d.problem) == ("Behringer S32", "B", None, None)
    assert report.collect(services)["stageboxes"][0]["product"] == product, "whoever reports it can say what it was"


def test_the_xilinx_type_is_named_and_refused(services, usb, official, tmp_path):  # noqa: F811
    usb.devices[:] = [u := SimulatedS32(pid=0x00D6)]
    d = services.device()
    assert (d.name, d.revision.id, d.problem) == ("Behringer S32", "A", "UNSUPPORTED_DEVICE")
    for op in (InstallFirmware(services, package(services, tmp_path)), RestoreFactory(services, official)):
        assert op.prepare().error.code == "UNSUPPORTED_DEVICE"
    image = Image(s32.build(single_parts()), frozenset({("behringer-s32", "A"), ("behringer-s32", "B")}))
    for claims in (d, replace(d, revision=replace(d.revision, supported=True, fpga_idcode=s32.IDCODE))):    # also if box.json said so
        with pytest.raises(ManagerError):
            services.backend(d).program(claims, image, lambda *a: None)
    assert not u.reports


def test_a_unit_that_calls_itself_another_model_is_nobody(services, usb):
    usb.devices[:] = [SimulatedS32("SD16 03.00")]
    assert services.device().problem == "AMBIGUOUS_DEVICE"


def test_a_dl32_is_not_seen_and_not_written(services, usb, unit, official):  # noqa: F811
    """It gets the same FPGA image from its maker. Only the vendor on USB tells the two apart."""
    usb.devices.append(dl32 := SimulatedS32("S32", 0x000D, "DL32SIM", 0x26A0))
    assert [d.key for d in services.scan()] == [KEY]
    assert write(services, RestoreFactory(services, official)).outcome is Outcome.VERIFIED and unit.blocks and not dl32.reports
    usb.devices[:] = [dl32]
    assert RestoreFactory(services, official).prepare().error.code == "NO_DEVICE"
    seen = identify(RawDevice(b"", 0x26A0, 0x000D, "S32", ""), services.registry.devices)
    assert seen.definition is None and seen.problem == "UNKNOWN_REVISION" and not dl32.reports


# -- without any firmware of ours ------------------------------------------------------------------

def test_without_a_manifest_there_is_only_the_original(services, official, unit):  # noqa: F811
    box = services.device().definition
    (original,), = versions_for(services, box)
    assert original.name == "Original Behringer" and not original.ready and services.registry.level(box) == "known"
    assert InstallFirmware(services).prepare().error.code == "NO_FIRMWARE"
    add_file(services, original, official)
    (original,), = versions_for(services, box)
    assert original.ready and original.level(services.registry, box, services.device()) == "simulated"
    assert not original.updates_controller(services.device()) and not unit.reports


# -- what is sent ----------------------------------------------------------------------------------

def test_blocks_of_a_single_firmware(services, unit, tmp_path):
    result = write(services, InstallFirmware(services, package(services, tmp_path)))
    assert result.outcome is Outcome.VERIFIED and "all 6 blocks" in result.components[0].detail
    assert unit.order == [0x1000, 0x1001, 0x1002, 4, 5, 6]
    assert unit.bitstream() == bit() and b"".join(unit.blocks[n] for n in (4, 5, 6)) == sent(program())
    assert not unit.restarted, "the box waits for USB out and a power cycle"
    assert result.next_steps[0].startswith("Disconnect USB, then switch the stagebox off and on") and any("48 V" in x for x in result.next_steps)
    assert services.state.device(KEY)["status"] == "written"


def test_blocks_of_the_combined_firmware(services, unit, tmp_path):
    parts = combined_parts()
    assert write(services, InstallFirmware(services, package(services, tmp_path, parts, "SoundGrid and AoIP"))).outcome is Outcome.VERIFIED
    assert unit.order == [4, 5, *range(18, 78), *range(0x1000, 0x1005), 0x1006, 0x1007, 0x1008]
    assert unit.bitstream() == bit(9000) and unit.bitstream(0x1006) == bit(5000, b"\x11\x22")
    assert all(b"".join(unit.blocks[n] for n in range(x.first, x.end)) == (x.data if x.first >= 0x1000 else sent(x.data)) for x in parts) and not unit.restarted


def test_the_order_and_the_length_limit_of_the_sd_boxes_do_not_apply(services, unit, tmp_path):
    """Their board needs both above 250 blocks. Here a long bitstream goes in order, with its true length."""
    parts = s32.single(bit(600_000), program())
    write(services, InstallFirmware(services, package(services, tmp_path, parts)))
    assert unit.order == [*range(0x1000, 0x1000 + 293), 4, 5, 6] and unit.bitstream() == bit(600_000)


# -- the official update that it takes ------------------------------------------------------------

def test_without_the_official_update_nothing_is_written(services, unit, tmp_path, official):  # noqa: F811
    p = package(services, tmp_path)
    services.original.path("behringer-s32-3.1").unlink()
    error = InstallFirmware(services, p).prepare().error
    assert error.code == "ORIGINAL_NEEDED" and "S32 Firmware 3.1" in error.next_steps
    ours, original = (v[0] for v in versions_for(services, services.device().definition))
    assert not ours.ready and ours.needs is original.update and not ours.is_original and not original.ready
    add_file(services, ours, official)
    ours, original = (v[0] for v in versions_for(services, services.device().definition))
    assert ours.ready and not ours.needs and original.ready and not unit.reports, "one file for both"
    assert write(services, InstallFirmware(services, p)).outcome is Outcome.VERIFIED


def test_a_backend_alone_does_not_send_without_it(services, unit):
    d, image = services.device(), Image(s32.build(single_parts()), frozenset({("behringer-s32", "B")}))
    for official_program, code in ((None, "ORIGINAL_NEEDED"), (b"", "WRONG_PACKAGE"), (program(6), "WRONG_PACKAGE"), (ORIGINAL_PROGRAM[:-1], "WRONG_PACKAGE")):
        with pytest.raises(ManagerError) as e:
            services.backend(d).program(d, replace(image, official=official_program), lambda *a: None)
        assert e.value.code == code
    assert not unit.reports


def test_the_pattern_leaves_no_trace(services, unit, tmp_path, caplog):
    """Neither in the files of the program nor in what it logs or reports: only the copy of the official update holds it."""
    caplog.set_level(logging.DEBUG)
    write(services, InstallFirmware(services, package(services, tmp_path)))
    said = (caplog.text + report.render(report.collect(services))).lower()
    copy = services.original.path("behringer-s32-3.1")
    for i in range(0, 160, 16):
        piece = PATTERN[i:i + 16]
        assert piece.hex() not in said and repr(piece)[2:-1].lower() not in said
        for f in (tmp_path / "data").rglob("*"):
            assert f == copy or not f.is_file() or piece not in f.read_bytes(), f


def test_a_box_without_a_way_back_is_refused_at_the_checks(services, tmp_path):
    p, d = package(services, tmp_path), services.device()
    services.registry.devices[:] = [replace(x, revisions=tuple(replace(r, original=None) for r in x.revisions)) if x.id == d.definition.id else x
                                    for x in services.registry.devices]
    assert InstallFirmware(services, p).prepare().error.code == "ORIGINAL_NEEDED"


def test_contents_stay_out_of_every_text():
    image = Image(ORIGINAL_BIT, frozenset(), ORIGINAL_PROGRAM, PATTERN)
    assert len(repr(image)) < 200 and len(repr(single_parts())) < 200


@pytest.mark.parametrize("error", [zlib.error, EOFError, lzma.LZMAError])
def test_a_damaged_official_archive_is_refused_with_a_message(services, tmp_path, official, monkeypatch, error):  # noqa: F811
    file = tmp_path / "update.zip"
    with zipfile.ZipFile(file, "w") as z:
        z.write(official, "update.exe")

    def damaged(*_):
        raise error("invented")
    monkeypatch.setattr(zipfile.ZipFile, "read", damaged)
    with pytest.raises(ManagerError) as e:
        services.original.add(file)
    assert e.value.code == "FACTORY_FILE_INVALID"
    services.original.path("behringer-s32-3.1").parent.mkdir(parents=True, exist_ok=True)
    services.original.path("behringer-s32-3.1").write_bytes(file.read_bytes())
    (original,), = versions_for(services, services.device().definition)
    assert not original.ready and original.problem, "the page goes on"


# -- the original ----------------------------------------------------------------------------------

def test_the_original_is_written_completely(services, unit, official):  # noqa: F811
    """With its controller program every time: ours replaces it, and the box does not tell what is in it."""
    op = RestoreFactory(services, official)
    assert write(services, op).outcome is Outcome.VERIFIED
    assert unit.order == [*range(0x1000, 0x111D), *range(4, 10)] and not unit.restarted
    assert unit.bitstream() == ORIGINAL_BIT and b"".join(unit.blocks[n] for n in range(4, 10)) == ORIGINAL_PROGRAM
    assert ("Controller update", "Yes, always: its version is not known") in op.plan.summary and not op.updates_controller
    assert services.state.device(KEY)["firmware"] == "Behringer 3.1 (factory)"


def test_the_original_after_the_combined_firmware(services, unit, tmp_path, official):  # noqa: F811
    write(services, InstallFirmware(services, package(services, tmp_path, combined_parts())))
    write(services, RestoreFactory(services, official))
    assert unit.bitstream() == ORIGINAL_BIT and unit.blocks[4] == ORIGINAL_PROGRAM[:2048]


@pytest.mark.parametrize("fpga, controller", [
    (ORIGINAL_BIT, original_program(b"\x01\x5b\x3a")),            # as the update of the DL32: the same FPGA image, another controller
    (ORIGINAL_BIT[:-1] + b"\0", ORIGINAL_PROGRAM)])
def test_another_official_update_is_refused(services, unit, tmp_path, fpga, controller):
    file = tmp_path / "other.exe"
    file.write_bytes(factory_updater(fpga, controller, b"_l_fpgabin"))
    assert RestoreFactory(services, file).prepare().error.code == "FACTORY_FILE_INVALID" and not unit.reports


def test_an_original_without_its_controller_program_is_never_sent(services, unit):
    d = services.device()
    for image in (Image(ORIGINAL_BIT, frozenset({("behringer-s32", "B")})), Image(ORIGINAL_BIT, frozenset({("behringer-s32", "B")}), b"x" * 2048)):
        with pytest.raises(ManagerError):
            services.backend(d).program(d, image, lambda *a: None)
    assert not unit.reports


def test_a_part_of_the_official_update_is_found_inside_an_image(services):
    """The build and the update list ask this for every file: a wrapper of ours must not hide it."""
    updates = services.registry.originals.values()
    assert factory.holds_manufacturer_content(s32.build(s32.single(ORIGINAL_BIT, program())), updates)
    with pytest.raises(ValueError, match="no whole program"):        # its program does not even get into one of our files
        s32.build(s32.single(bit(), ORIGINAL_PROGRAM))
    assert not factory.holds_manufacturer_content(s32.build(single_parts()), updates)


# -- wrong boxes and wrong files -------------------------------------------------------------------

def test_nothing_crosses_between_an_s32_and_an_sd16(services, usb, unit, tmp_path, official, factory_file):  # noqa: F811
    """Neither packages, nor original firmware, nor an image declared for the wrong box."""
    ours, theirs = package(services, tmp_path), sd_package(services)
    sd16 = SimulatedStagebox("SD16 03.00", serial="SD16SIM")
    fpga, controller = factory_file[1:]
    services.registry.originals["behringer-sdx-3.1"].releases[0]["sha256"] = {"fpga": sha256_bytes(fpga), "controller": sha256_bytes(controller)}
    for op in (InstallFirmware(services, theirs), RestoreFactory(services, factory_file[0])):
        assert op.prepare().error.code == "WRONG_PACKAGE"
    s32_box = services.device()
    usb.devices[:] = [sd16]
    for op in (InstallFirmware(services, ours), RestoreFactory(services, official)):
        assert op.prepare().error.code == "WRONG_PACKAGE"
    for device, data in ((services.device(), s32.build(single_parts())), (s32_box, services.payload(theirs))):
        image = Image(data, frozenset({(device.definition.id, device.revision.id)}))
        with pytest.raises(ManagerError):
            services.backend(device).program(device, image, lambda *a: None)
    (tmp_path / "x.bit").write_bytes(bit())                 # a bare bitstream is no image of an S32
    with pytest.raises(ManagerError):
        make_package(services, tmp_path / "x.bit", name="X", version="1", device="behringer-s32", revision="B", purpose="x")
    assert not unit.reports and not sd16.reports


def test_an_sd16_beside_it_stays_as_it_is(services, usb, unit, tmp_path):
    usb.devices.append(sd16 := SimulatedStagebox("SD16 03.00", serial="SD16SIM"))
    assert sorted(d.name for d in services.scan()) == ["Behringer S32", "Behringer SD16"]
    op = InstallFirmware(services, package(services, tmp_path))
    assert op.prepare().error.code == "MULTIPLE_DEVICES"
    services.selected_key = KEY
    assert write(services, op).outcome is Outcome.VERIFIED and unit.blocks and not sd16.reports


def test_two_of_them(services, usb, unit, tmp_path):
    """The chosen one is written. Two that cannot be told apart are not."""
    usb.devices.append(second := SimulatedS32(serial="S32SIM2"))
    services.selected_key = "S32SIM2"
    op = InstallFirmware(services, package(services, tmp_path))
    assert write(services, op).outcome is Outcome.VERIFIED and second.blocks and not unit.reports
    usb.devices[:] = [unit, twin := SimulatedS32()]
    twin.info["path"] = b"another port"
    services.selected_key = None
    assert op.prepare().error.code == "MULTIPLE_DEVICES" and not unit.reports and not twin.reports


# -- a write that breaks off -----------------------------------------------------------------------

@pytest.mark.parametrize("fault, code", [
    (lambda u: setattr(u, "unplug_after", 1), "DEVICE_LOST"), (lambda u: setattr(u, "unplug_after", 100), "DEVICE_LOST"),
    (lambda u: u.drop_acks.add(5), "COMM_TIMEOUT")])
def test_an_interrupted_write_is_recorded_and_can_be_repeated(services, usb, unit, tmp_path, fault, code):
    op = InstallFirmware(services, package(services, tmp_path))
    fault(unit)
    result = write(services, op)
    assert result.outcome is Outcome.FAILED and result.components[0].error.code == code
    assert services.state.device(KEY)["status"] == "interrupted" and result.next_steps[0].startswith("Write it again before you use the stagebox.")
    assert "will not start" not in " ".join(result.next_steps), "it may: with what was there, or with a half of the new one"
    assert result.next_steps[1:] == list(op.device.definition.update_mode)
    usb.devices[:] = [again := SimulatedS32()]
    assert write(services, op).outcome is Outcome.VERIFIED and len(again.blocks) == 6
    assert services.state.device(KEY)["status"] == "written"


def test_units_without_a_serial_number_share_no_record(services, usb, tmp_path):
    """What happened is known of the one that is plugged in, until it goes. Nothing of it reaches the disk, or the next one."""
    op = InstallFirmware(services, package(services, tmp_path))

    def record():
        d = services.device()
        return services.state.device(d.key, "behringer-s32")
    usb.devices[:] = [first := SimulatedS32(serial="")]
    assert record() is None and write(services, op).outcome is Outcome.VERIFIED
    assert record()["status"] == "written" and ("Serial", "Not reported by the stagebox") in op.plan.summary
    assert services.state.only_device("behringer-s32") is None and not (services.paths.state / "devices.json").exists()
    first.info["path"] = b"plugged in again"                # so fast that no scan saw it go
    assert record() is None
    first.drop_acks.add(5)
    assert write(services, op).outcome is Outcome.FAILED and record()["status"] == "interrupted", "it is still plugged in"
    usb.devices.clear()
    assert not services.scan()
    usb.devices[:] = [second := SimulatedS32(serial="")]
    second.info["path"] = first.info["path"]
    assert record() is None and not second.reports
    second.unplug_after = 0
    assert write(services, op).outcome is Outcome.FAILED and not services.scan()


def test_another_unit_without_a_serial_number_after_the_checks_is_not_written(services, usb, tmp_path):
    usb.devices[:] = [first := SimulatedS32(serial="")]
    op = InstallFirmware(services, package(services, tmp_path))
    assert op.prepare().ready
    usb.devices[:] = [other := SimulatedS32(serial="")]
    other.info["path"] = b"another port"
    assert op.run(Job(), ALL).components[0].error.code == "NO_DEVICE" and not first.reports and not other.reports


def test_what_a_write_that_broke_off_leaves_behind(services, usb, unit, tmp_path):
    """The loader and the whole SoundGrid are there, AoIP is not: such a box can start, and the text must not deny it."""
    op = InstallFirmware(services, package(services, tmp_path, combined_parts()))
    unit.drop_acks.add(0x1006)
    result = write(services, op)
    assert unit.bitstream() == bit(9000) and set(range(18, 58)) <= set(unit.blocks) and 0x1007 not in unit.blocks
    assert "start with a part of the firmware" in result.next_steps[0]


def test_an_image_file_is_not_opened_as_an_official_update(services, tmp_path, monkeypatch):
    file = tmp_path / "x.s32image"
    file.write_bytes(s32.build(s32.single(ORIGINAL_BIT, program(6))))
    monkeypatch.setattr(factory, "contents", lambda data: pytest.fail("opened"))
    assert RestoreFactory(services, file).prepare().error.code == "FACTORY_FILE_INVALID"


def test_a_cable_that_goes_before_the_first_report_changes_nothing(services, unit, tmp_path):
    unit.unplug_after = 0
    result = write(services, InstallFirmware(services, package(services, tmp_path)))
    assert result.components[0].error.modified == "Nothing was modified." and services.state.device(KEY) is None


def test_a_block_is_sent_again(services, unit, tmp_path, caplog):
    unit.flaky = {0x1001: 2}
    with caplog.at_level(logging.INFO):
        assert write(services, InstallFirmware(services, package(services, tmp_path))).outcome is Outcome.VERIFIED
    assert unit.order == [0x1000, 0x1001, 0x1001, 0x1001, 0x1002, 4, 5, 6] and "6 blocks confirmed, 2 retries" in caplog.text


def test_the_simulated_box_guards_its_bootloader(services, unit):
    """What the tests above rest on: it answers no block outside of its two memories."""
    d, backend = services.device(), services.backends["s32-usb-hid"]
    for number in (0, 3, 0x80, 0xFFF, 0x1200):
        with pytest.raises(ManagerError):
            backend._write_blocks(d, [("x", number, b"x")], lambda *a: None, restart=False)
    assert not unit.blocks


def test_a_manifest_in_boxes_is_all_that_is_missing(services, s32_root, tmp_path):  # noqa: F811
    """With one, the S32 has a firmware of the program: a manifest and its image, no code."""
    d = package(services, tmp_path).data | {"level": "simulated"}
    folder = s32_root / "boxes/behringer-s32/soundgrid"
    write_json(folder / "0.1.json", d)
    (folder / d["path"]).write_bytes(s32.build(single_parts()))
    r = Registry(s32_root)
    box = next(x for x in r.devices if x.id == "behringer-s32")
    assert r.level(box) == "simulated" and r.firmware_for(services.device()).name == "ATSB for SoundGrid"
