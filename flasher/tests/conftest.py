import json
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from atsb.core.fsutil import sha256_bytes, sha256_file, tree_hashes, write_json  # noqa: E402
from atsb.flashing.backends import hid_blocks, sdx_hid, sdx_protocol  # noqa: E402
from atsb.operations.services import Services  # noqa: E402
from atsb.packages.local import LocalPackages  # noqa: E402
from atsb.packages.registry import INDEX, Registry  # noqa: E402
from atsb.platform.paths import DataPaths  # noqa: E402
from simulated import SimulatedStagebox, SimulatedUsb, factory_updater  # noqa: E402

SD8_MANIFEST = "boxes/behringer-sd8/openstagebox/1.1.1.json"
SD16_MANIFEST = "boxes/behringer-sd16/test/0.1.0.json"
UPDATE = "behringer-sdx-3.1"            # official update of both models
KNOWN_ONLY = ("behringer-s16", "behringer-s32", "midas-dl8", "midas-dl16", "midas-dl32")
HEADER = b"\xff" * 16 + bytes.fromhex("aa9930a10007200031") + b"\0" * 3 + bytes.fromhex("31c202230093")


def placeholder_bit(pattern: bytes) -> bytes:
    """A .bit file with the right header and identifier, and `pattern` as its content."""
    payload = (HEADER + pattern * 2400)[:592283 - 71]
    fields = b"".join(k + len(v).to_bytes(2, "big") + v for k, v in
                      ((b"a", b"top.ncd\0"), (b"b", b"3s1400aft256\0"), (b"c", b"2000/01/01\0"), (b"d", b"00:00:00\0")))
    start = bytes.fromhex("00090ff00ff00ff00ff0000001")
    return start + fields + b"e" + len(payload).to_bytes(4, "big") + payload


def pin_placeholder(manifest: Path, d: dict, pattern: bytes) -> None:
    """Write a placeholder .bit made of `pattern` and the manifest that pins it."""
    bit = manifest.parent / d["path"]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    bit.write_bytes(placeholder_bit(pattern))
    write_json(manifest, d | {"size": bit.stat().st_size, "sha256": sha256_file(bit),
                              "payload_sha256": sha256_bytes(sdx_protocol.strip_bit_header(bit.read_bytes()))})


def write_index(res: Path) -> None:
    write_json(res / INDEX, {"files": {k: v for k, v in tree_hashes(res).items() if k != INDEX}})


def add_sd16_firmware(res: Path) -> str:
    """What a firmware for the SD16 adds: one manifest and one .bit. Test content only. Returns the manifest name."""
    d = json.loads((res / SD8_MANIFEST).read_text("utf-8"))
    d |= {"id": "openstagebox-sd16-0.1.0", "name": "OpenStagebox for SD16 (test)", "version": "0.1.0",
          "device": "behringer-sd16", "path": "openstagebox-sd16-0.1.0.bit",
          "validation": "Test manifest, never released.",
          "limitations": ["Gain and 48 V are locked off: the preamplifiers stay at minimum gain.",
                          "44.1 and 48 kHz only."]}
    pin_placeholder(res / SD16_MANIFEST, d, bytes(range(255, -1, -1)))
    write_index(res)
    return SD16_MANIFEST


@pytest.fixture(scope="session")
def resources(tmp_path_factory):
    """The SD8 with a placeholder image pinned in a copy of its manifest, the SD16 without a firmware, and boxes that are known by
    name only. Named one by one: a box or a firmware that somebody adds to the repository changes no test but test_boxes.py."""
    res = tmp_path_factory.mktemp("res") / "resources"
    for name in ("boxes/behringer-sd8/box.json", "boxes/behringer-sd16/box.json", *(f"boxes/{box}/front.json" for box in ("behringer-sd8", "behringer-sd16", *KNOWN_ONLY)),
                 f"boxes/originals/{UPDATE}.json", SD8_MANIFEST):
        (res / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT.parent / name, res / name)
    template = json.loads((ROOT.parent / "docs/box-template/box.json").read_text("utf-8"))
    for name in KNOWN_ONLY:
        maker, model = name.split("-")
        write_json(res / f"boxes/{name}/box.json", template | {"id": name, "manufacturer": maker.title(), "model": model.upper()})
    pin_placeholder(res / SD8_MANIFEST, json.loads((res / SD8_MANIFEST).read_text("utf-8")), bytes(range(256)))
    write_index(res)
    return res


@pytest.fixture
def resource_copy(tmp_path, resources):
    """A copy that a test may damage."""
    return Path(shutil.copytree(resources, tmp_path / "resources"))


@pytest.fixture
def sd16_resources(resource_copy):
    """The same, with a firmware for the SD16 too."""
    add_sd16_firmware(resource_copy)
    return resource_copy


@pytest.fixture
def unit():
    return SimulatedStagebox()


@pytest.fixture
def usb(unit):
    return SimulatedUsb(unit)


@pytest.fixture
def make_services(tmp_path, resources, usb):
    def make(root=resources, api=usb):
        paths = DataPaths(tmp_path / "data").create()
        s = Services(paths, Registry(root, LocalPackages(paths.local_firmware)),
                     [sdx_hid.SdxHidBackend(frozenset(), api, sleep=lambda s: None)], tmp_path / "lock")
        s.accept_terms(s.terms.version)             # the gate itself: test_terms.py
        return s
    return make


@pytest.fixture
def services(make_services):
    return make_services()


@pytest.fixture
def factory_file(tmp_path, services):
    """Fake official updater, and the services told to accept its (fake) hashes."""
    fpga = (HEADER + bytes(range(256)) * 2000)[:510716]
    controller = bytes(i * 7 & 0xFF for i in range(sdx_protocol.CONTROLLER_SIZE))
    services.registry.originals[UPDATE].releases[0]["sha256"] = {"fpga": sha256_bytes(fpga),
                                                                 "controller": sha256_bytes(controller)}
    path = tmp_path / "update.exe"
    path.write_bytes(factory_updater(fpga, controller))
    path_parts = (path, fpga, controller)
    return path_parts


@pytest.fixture
def tmp_path():
    """Plain temporary folder. The built-in fixture creates links that Windows refuses to follow in SSH sessions."""
    with tempfile.TemporaryDirectory(prefix="atsb-test-", ignore_cleanup_errors=True) as folder:
        yield Path(folder).resolve()


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """No test may reach anything but a server that it started itself, nor look at the networks of the computer that runs it."""
    import socket

    from atsb.platform import networks
    real = socket.create_connection

    def connect(address, *a, **k):
        assert address[0] == "127.0.0.1", f"a test tried to reach {address[0]}"
        return real(address, *a, **k)
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(networks, "ports", lambda: [])


@pytest.fixture(autouse=True)
def no_update_address(monkeypatch):
    """The address, the key and the serial of the released program are not those of the tests: a window would look for updates at its start."""
    from atsb.updates import config
    monkeypatch.delenv(config.VARIABLE, raising=False)
    monkeypatch.setattr(config, "ADDRESS", "")
    monkeypatch.setattr(config, "PUBLIC_KEY", "")
    monkeypatch.setattr(config, "MIN_SERIAL", 0)            # it grows with every release; the lists of the tests begin at 1


@pytest.fixture(autouse=True)
def no_real_usb(monkeypatch):
    """No test may see a stagebox that is connected to the computer that runs it."""
    def refuse(*_):
        raise AssertionError("a test tried to use the real USB")
    monkeypatch.setattr(sdx_hid, "HidApi", refuse)
    monkeypatch.setattr(hid_blocks, "HidApi", refuse)
