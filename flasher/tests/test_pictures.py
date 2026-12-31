# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The main states of the window, as the documents show them. With ATSB_SHOTS=../docs/images this file makes the pictures of
the documents from the real widgets: SIMULATED stageboxes, placeholder images behind the texts of the real manifests."""
import json

import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from conftest import ROOT, SD8_MANIFEST, pin_placeholder, placeholder_bit, write_index  # noqa: E402
from firmware_files import make  # noqa: E402
from atsb.operations.base import Event  # noqa: E402
from atsb.live.web_source import WebSource  # noqa: E402
from atsb.ui.one_click import State  # noqa: E402
from simulated import SimulatedStagebox  # noqa: E402
from simulated_web import WebBox, WebNetwork  # noqa: E402

SD16 = "boxes/behringer-sd16"
SD8_AOIP = "boxes/behringer-sd8/aoip/0.3.6-b.json"


@pytest.fixture
def gui(resource_copy, make_services, open_window, usb, factory_file):  # noqa: F811
    """The boxes and firmwares of the repository, with every image inside as in a release. Nothing connected."""
    manifests = {m: json.loads((ROOT.parent / m).read_text("utf-8")) for m in (SD8_MANIFEST, *(p.relative_to(ROOT.parent).as_posix() for p in sorted((ROOT.parent / SD16).glob("*/*.json"))
                                                                                              if not p.stem.endswith("-b")))}         # revision B is refused in these resources
    sd8 = json.loads((ROOT.parent / SD8_AOIP).read_text("utf-8"))           # a Test version for the SD8 of revision A, also while the repository has none
    manifests[SD8_AOIP] = sd8 | {"revisions": ["A"], "format": "xilinx-bit", "backend": "sdx-usb-hid"}
    for i, (manifest, d) in enumerate(manifests.items()):
        pin_placeholder(resource_copy / manifest, d, bytes([0x5a + i, 0xa5]) * 128)
    write_index(resource_copy)
    usb.devices.clear()
    return open_window(make_services(root=resource_copy))


def test_main_states(gui, factory_file, services, tmp_path):
    s = gui.w.s
    s.registry.originals["behringer-sdx-3.1"].releases[0]["sha256"] = \
        services.registry.originals["behringer-sdx-3.1"].releases[0]["sha256"]
    s.original.add(factory_file[0])
    gui.w.resize(880, 528)                      # the first size on a screen that has the room
    assert gui.box_name() == "Behringer SD16"
    gui.connect()
    assert "Not connected" in gui.text()
    gui.shot("not-connected")
    sd16, sd8 = SimulatedStagebox("SD16 03.00", serial="0000000000000002"), SimulatedStagebox(serial="0000000000000001")
    gui.connect(sd16)
    gui.shot("sd16")
    gui.rows()["ATSB for SoundGrid"].info.open_card()
    gui.shot("info")
    gui.rows()["ATSB for SoundGrid"].info.close_card()
    gui.connect(sd8)                            # on the SD8 it is a Test version
    gui.check("ATSB for AoIP")
    gui.shot("confirm")
    gui.w.open_home()
    gui.connect(sd16, sd8)
    gui.shot("several")
    gui.connect(sd8)
    gui.shot("sd8")
    gui.connect(sd16)
    gui.button_for("ATSB for SoundGrid")

    click = gui.w.one_click
    click.choice = gui.rows()["ATSB for SoundGrid"].choice
    click.progress = Event("Writing firmware", 120, 272, True)
    click._set(State.WRITING)
    gui.shot("writing")
    click._set(State.IDLE)
    gui.write("ATSB for SoundGrid")
    assert sd16.restarted and "1.4.0 written" in gui.text()
    gui.shot("done")
    gui.click("Done")

    gui.w.open_boxes()
    gui.idle()
    assert "ATSB for SoundGrid 1.4.0" in gui.text()
    gui.shot("all-boxes")
    gui.w.open_add_firmware()
    gui.idle()
    page = gui.w.add_firmware
    image = tmp_path / "my-image.bit"
    image.write_bytes(placeholder_bit(b"\x11\xee" * 128))
    page._show_file(image.name)
    page._take(image, {".json", ".bit"})
    for key, text in {"name": "ATSB for SoundGrid", "version": "1.5.0", "purpose": "For Waves LV1"}.items():
        page.fields[key].setText(text)
    page.box.setCurrentIndex(0)
    gui.idle()
    assert page.add.isEnabled()
    gui.shot("add-firmware")


def test_live_side(gui):
    gui.w.resize(880, 528)
    boxes = [WebBox(i + 1, aoip=i == 2) for i in range(3)]
    for i, b in enumerate(boxes):
        b.play(i + 1)
    net, page = WebNetwork(boxes[0]), gui.w.home.live
    page.web = WebSource(gui.w.s.state, "behringer-sd16", "SD16", net.fetch, net.ports)
    page.sources = [page.web]
    gui.w.s.state.set_setting("live_names", dict(zip([b.mac for b in boxes], ["Stage left", "Stage right", "Drums"], strict=True)))
    gui.connect()
    gui.w.open_live()
    assert gui.wait(lambda: len(page._boxes) == 1)
    gui.shot("live")
    net.at |= WebNetwork(*boxes).at
    page.web.allow("", False)
    assert gui.wait(lambda: len(page._boxes) == 3)
    gui.shot("live-all")
