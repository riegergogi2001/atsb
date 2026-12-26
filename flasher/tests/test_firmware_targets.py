"""An image only ever reaches the model it was made for.

The SD8 and the SD16 share their USB identifiers and their FPGA, so nothing in the hardware refuses the
image of the other model: these rules are the only protection.
"""
import json
from dataclasses import replace

import pytest

from conftest import SD8_MANIFEST, SD16_MANIFEST
from atsb.core.errors import ManagerError
from atsb.core.fsutil import write_json
from atsb.flashing.base import Image
from atsb.operations.base import Job, Outcome
from atsb.operations.firmware import InstallFirmware, RestoreFactory
from atsb.packages.registry import Registry
from simulated import SimulatedStagebox

ALL = {"audio-safe", "keep-power"}
PRODUCTS = {"behringer-sd8": "SD8  03.00", "behringer-sd16": "SD16 03.00"}
BOTH_WAYS = [("behringer-sd8", "behringer-sd16"), ("behringer-sd16", "behringer-sd8")]


@pytest.fixture
def both(make_services, sd16_resources, usb):
    """Services that hold a firmware for each model, and a way to connect one of them."""
    s = make_services(root=sd16_resources)

    def connect(model):
        usb.devices[:] = [u := SimulatedStagebox(PRODUCTS[model])]
        return u
    return s, connect


def package(services, model):
    return next(p for p in services.registry.firmware if p.device == model)


@pytest.mark.parametrize("model", PRODUCTS)
def test_each_model_receives_its_own_image(both, model):
    s, connect = both
    unit = connect(model)
    op = InstallFirmware(s)
    assert op.prepare().ready and op.package.device == model
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED
    expected = s.payload(package(s, model))
    assert unit.loaded_image(len(expected)) == expected


@pytest.mark.parametrize("model, other", BOTH_WAYS)
def test_wrong_package_is_blocked_by_the_checks(both, monkeypatch, model, other):
    """Even if the selection of the package were wrong."""
    s, connect = both
    unit = connect(model)
    monkeypatch.setattr(s.registry, "firmware_for", lambda d: package(s, other))
    op = InstallFirmware(s)
    assert op.prepare().error.code == "WRONG_PACKAGE"
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)
    assert not unit.reports


@pytest.mark.parametrize("model, other", BOTH_WAYS)
def test_wrong_image_is_refused_before_the_first_block(both, monkeypatch, model, other):
    """Even if the checks had passed, and whatever the programming backend accepts."""
    s, connect = both
    unit = connect(model)
    op = InstallFirmware(s)
    assert op.prepare().ready
    wrong = package(s, other)
    op.image = Image(s.payload(wrong), wrong.targets)
    monkeypatch.setattr(s.backend(op.device), "validate", lambda device, image: None)
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.FAILED and r.components[0].error.code == "WRONG_PACKAGE"
    assert not unit.reports and s.state.device(unit.info["serial_number"]) is None


@pytest.mark.parametrize("model, other", BOTH_WAYS)
def test_backend_refuses_a_wrong_image_by_itself(both, model, other):
    s, connect = both
    unit = connect(model)
    device, wrong = s.device(), package(s, other)
    with pytest.raises(ManagerError) as e:
        s.backend(device).program(device, Image(s.payload(wrong), wrong.targets), lambda *a: None)
    assert e.value.code == "WRONG_PACKAGE" and not unit.reports


@pytest.mark.parametrize("model, other", BOTH_WAYS)
def test_model_swapped_after_the_checks(both, model, other):
    """Same USB identifiers and same serial: the product string is the only difference."""
    s, connect = both
    connect(model)
    op = InstallFirmware(s)
    assert op.prepare().ready
    unit = connect(other)
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.FAILED and r.components[0].error.code == "NO_DEVICE" and not unit.reports


def test_one_image_cannot_be_declared_for_two_models(sd16_resources):
    """A manifest that relabels the SD8 image would defeat every other check."""
    sd8 = json.loads((sd16_resources / SD8_MANIFEST).read_text("utf-8"))
    path = sd16_resources / SD16_MANIFEST
    sd16 = json.loads(path.read_text("utf-8"))
    write_json(path, sd16 | {k: sd8[k] for k in ("sha256", "size")})
    with pytest.raises(ManagerError) as e:
        Registry(sd16_resources)
    assert e.value.code == "RESOURCE_CORRUPTED"


@pytest.mark.parametrize("product", ["SD16 03.00", "SD16 01.02"])
def test_sd16_without_firmware(services, usb, product):
    usb.devices[:] = [u := SimulatedStagebox(product)]
    op = InstallFirmware(services)
    assert op.prepare().error.code == "NO_FIRMWARE"
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)
    assert not u.reports


def test_sd16_firmware_states_its_limits(both):
    s, connect = both
    connect("behringer-sd16")
    assert "Gain and 48 V are locked off" in dict(InstallFirmware(s).prepare().summary)["Limits"]


@pytest.mark.parametrize("product, controller_written", [("SD16 03.00", False), ("SD16 01.02", True)])
def test_restore_on_sd16(services, usb, factory_file, product, controller_written):
    path, fpga, controller = factory_file
    usb.devices[:] = [u := SimulatedStagebox(product)]
    op = RestoreFactory(services, path)
    plan = op.prepare()
    assert plan.ready, plan.error
    assert not any("not been tried" in c.detail for c in plan.checks), "its owner went back to it"
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED
    assert u.loaded_image(len(fpga)) == fpga
    assert b"".join(u.controller[k] for k in sorted(u.controller)) == (controller if controller_written else b"")


def test_restore_is_limited_to_the_listed_models(services, usb, factory_file):
    """A definition without an official update for its revision."""
    devices = services.registry.devices
    devices[:] = [replace(d, revisions=tuple(replace(r, original=None) for r in d.revisions)) if d.model == "SD16" else d
                  for d in devices]
    usb.devices[:] = [SimulatedStagebox("SD16 03.00")]
    assert RestoreFactory(services, factory_file[0]).prepare().error.code == "FACTORY_UNAVAILABLE"


def test_target_needs_the_revision_too(both):
    s, connect = both
    connect("behringer-sd16")
    device, own = s.device(), package(s, "behringer-sd16")
    image = Image(s.payload(own), own.targets)
    image.require_target(device)
    for other in (replace(device, revision=device.definition.revisions[1]), replace(device, revision=None),
                  replace(device, definition=None)):
        with pytest.raises(ManagerError):
            image.require_target(other)
