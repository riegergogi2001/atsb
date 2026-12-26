# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The box definitions, manifests and tables of the repository itself, and what a definition may not contain."""
import copy
import json
import re
import shutil

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from atsb.core.errors import ManagerError
from atsb.devices.base import RawDevice, identify
from atsb.devices.schema import BoxError, validate_box
from atsb.flashing.backends import hid_blocks, sdx_hid
from atsb.operations.services import Services
from atsb.packages.levels import KNOWN, PROVEN, SIMULATED, WORD
from atsb.packages.local import LocalPackages
from atsb.packages.manifest import version_key
from atsb.packages.registry import Registry
from atsb.platform.paths import SOURCE, DataPaths
from s32_box import OwnBoxes
from simulated import SimulatedStagebox

BOXES = SOURCE / "boxes"
# What real units of every enabled box say on USB. A new box adds its line.
# That of an S32 is not known yet: its USB ids alone have to do, whatever it says.
PRODUCTS = {"behringer-sd8": ("SD8  03.00",), "behringer-sd16": ("SD16 03.00", "SD16 01.02"), "behringer-s32": ("", "S32", "S32  03.10", "?")}
REQUIRED = ("level", "payload_sha256", "authors", "licence", "source")


@pytest.fixture(scope="module")
def registry():
    return Registry(SOURCE)


def test_every_manifest_says_who_and_how_sure(registry):
    supported = {(d.id, r.id) for d in registry.devices for r in d.supported_revisions}
    tells_no_version = {d.id: d.controller_versions is None for d in registry.devices}
    assert registry.firmware
    for p in registry.firmware:
        assert not [k for k in REQUIRED if not p.data.get(k)], p.id
        assert p.root.parent.name == p.device and p.targets <= supported, p.id
        assert p.data["level"] != PROVEN or p.data.get("controller_versions") or tells_no_version[p.device], f"{p.id}: proven with which controller?"
        assert not p.file.exists(), "no image in the repository"


def test_version_is_the_top_one_of_the_changelog(registry):
    for p in registry.firmware:
        changelog = p.root / "CHANGELOG.md"
        if changelog.exists():
            newest = max((x for x in registry.firmware if x.root == p.root), key=lambda x: version_key(x.version))
            assert re.search(r"^## ([\d.]+)", changelog.read_text("utf-8"), re.M)[1] == newest.version


def test_table_of_the_boxes(registry):
    """boxes/README.md names every box with its level."""
    rows = [r for r in (BOXES / "README.md").read_text("utf-8").splitlines() if r.startswith("| ")]
    for d in registry.devices:
        assert any(d.model in r.split("|")[1] and r.split("|")[2].strip(" *") == WORD[registry.level(d)] for r in rows), d.id


def test_every_enabled_box_is_the_only_one_that_matches(registry):
    for d in (d for d in registry.devices if d.enabled):
        assert d.id in PRODUCTS, f"{d.id}: say in PRODUCTS what a unit calls itself"
        for product in PRODUCTS[d.id]:
            for r in d.revisions:
                found = identify(RawDevice(b"", d.usb_vid, r.usb_pid, product, ""), registry.devices)
                assert (found.definition, found.revision) == (d, r), product


def test_templates_are_accepted_as_they_are(tmp_path, monkeypatch, usb, open_window):  # noqa: F811
    """docs/box-template in the real boxes/, copied as the guide says: the box as a new folder, the firmware as one more of a box
    that is there. The window opens with both."""
    template, root = SOURCE / "docs/box-template", tmp_path / "repository"
    boxes = root / "boxes"
    shutil.copytree(BOXES, boxes)
    shutil.copytree(template, boxes / "maker-model", ignore=shutil.ignore_patterns("firmware"), dirs_exist_ok=True)
    shutil.copytree(template / "firmware", boxes / "behringer-sd16/my-firmware", dirs_exist_ok=True)
    paths = DataPaths(tmp_path / "data").create()
    for module in (sdx_hid, hid_blocks):
        monkeypatch.setattr(module, "HidApi", lambda usb_ids: OwnBoxes(usb, usb_ids))
    s = Services(paths, r := Registry(root, LocalPackages(paths.local_firmware)), lock_file=tmp_path / "lock")
    box = next(d for d in r.devices if d.id == "maker-model")
    assert r.level(box) == KNOWN and not box.supported_revisions
    p = next(p for p in r.firmware if p.root.name == "my-firmware")
    assert p.data["level"] == SIMULATED and not [k for k in REQUIRED if not p.data.get(k)]
    usb.devices.clear()
    gui = open_window(s)
    gui.connect(SimulatedStagebox("SD16 03.00"))
    assert "My firmware" in gui.text() and gui.box_name() == "Behringer SD16"
    gui.w.open_boxes()
    gui.idle()
    assert "Maker Model" in gui.text()


def test_official_updates_have_no_content(registry):
    assert all(len(h) == 64 for u in registry.originals.values() for h in u.hashes)
    assert registry.originals["behringer-sdx-3.1"].targets == {("behringer-sd8", "A"), ("behringer-sd16", "A")}
    assert registry.originals["behringer-s32-3.1"].targets == {("behringer-s32", "B")}


SD16 = json.loads((BOXES / "behringer-sd16/box.json").read_text("utf-8"))


def test_a_box_may_be_known_by_its_usb_ids_alone():
    """Then it cannot name controller versions, and it still needs its vendor and a revision."""
    d = json.loads((BOXES / "behringer-s32/box.json").read_text("utf-8"))
    assert d["product_pattern"] is None
    validate_box(d, "behringer-s32")
    for change in ({"controller_versions": ["03.10"]}, {"usb_vid": None}, {"revisions": []}, {"product_pattern": ""}):
        with pytest.raises(BoxError):
            validate_box(d | change, "behringer-s32")


def without(key):
    return lambda d: d.pop(key)


@pytest.mark.parametrize("damage", [
    lambda d: d.update(interrupted=""), without("limitations"), without("update_mode"), without("after_write"), without("product_pattern"),
    lambda d: d.update(id="behringer-sd8"), lambda d: d.update(enabled="yes"), lambda d: d.update(product_patern="x"),
    lambda d: d.update(product_pattern="SD16 ("), lambda d: d.update(product_pattern="SD16 (?P<version>.*)"),
    lambda d: d.update(product_pattern="SD16"), lambda d: d.update(usb_vid="1397"), lambda d: d.update(update_mode=["x"] * 5),
    lambda d: d.update(controller_versions=[3]), lambda d: d.update(revisions=[]), lambda d: d.update(revisions=["A"]),
    lambda d: d["revisions"][1].update(id="A"), lambda d: d["revisions"][0].update(suported=True),
    lambda d: d["revisions"][0].update(max_pages=True), lambda d: d["revisions"][0].update(fpga_idcode="big"),
    lambda d: d["revisions"][0]["original"].update(level="sure"), lambda d: d["revisions"][0]["original"].pop("update"),
    lambda d: d.update(firmware_choices=[{"name": "x"}])])
def test_a_wrong_definition_is_refused(damage):
    d = copy.deepcopy(SD16)
    validate_box(d, "behringer-sd16")
    damage(d)
    with pytest.raises(BoxError, match="behringer-sd16"):
        validate_box(d, "behringer-sd16")


def test_unknown_official_update_is_refused(resource_copy):
    path = resource_copy / "boxes/behringer-sd16/box.json"
    path.write_text(path.read_text("utf-8").replace("behringer-sdx-3.1", "nothing"), "utf-8")
    with pytest.raises(ManagerError) as e:
        Registry(resource_copy)
    assert "unknown official update" in e.value.detail
