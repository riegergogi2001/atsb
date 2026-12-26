# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What a feed may do: which lists are refused, and which firmware may join that of the program. Against a server on this computer."""
import json
import shutil

import pytest

from atsb.core.fsutil import sha256_bytes, write_json
from atsb.operations.package_maker import make_package
from atsb.packages.levels import PROVEN
from atsb.updates import config, updater
from atsb.updates.fetch import Cancel
from conftest import SD8_MANIFEST, UPDATE, write_index
from simulated_updates import KEY, OTHER_KEY, files, ids, make_feed, manifest, new, refused, server  # noqa: F401 - two are fixtures

# -- the feed --------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["", "zz", "00" * 32, "ab" * 31])
def test_without_a_right_key_every_feed_is_refused(server, services, new, monkeypatch, key):  # noqa: F811
    monkeypatch.setattr(config, "PUBLIC_KEY", key)
    server.publish(new)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    assert not files(services)


@pytest.mark.parametrize("spoil", [
    lambda s: s.files.update({"feed.json": s.files["feed.json"].replace(b"2.0.0", b"2.0.1", 1)}),
    lambda s: s.files.update({"feed.json": s.files["feed.json"] + b" "}),
    lambda s: s.files.update({"feed.json.sig": bytes(64)}),
    lambda s: s.files.update({"feed.json.sig": s.files["feed.json.sig"][:63]})])
def test_a_changed_byte(server, services, new, spoil):  # noqa: F811
    server.publish(new)
    spoil(server)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    assert not files(services) and not services.updates.found()


def test_a_foreign_signature(server, services, new):  # noqa: F811
    server.publish(new, key=OTHER_KEY)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")


def test_an_older_serial(server, services, new, make_services):  # noqa: F811
    server.publish(new, serial=7)
    services.updates.check(Cancel())
    server.publish(new, serial=6)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    server.publish(serial=7)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    assert services.updates.found().firmware, "the last good list stays"
    shutil.rmtree(services.paths.updates)       # its copy is gone, its number is not
    later = make_services()
    server.publish(new, serial=6)
    refused(lambda: later.updates.check(Cancel()), "UPDATE_REFUSED")
    server.publish(new, serial=7)
    assert later.updates.check(Cancel()).firmware


def test_the_stored_copy_is_checked_at_each_start(server, services, new, make_services, monkeypatch):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    stored = services.paths.updates / updater.STORED
    good = stored.read_bytes()
    stored.write_bytes(good.replace(b'"proven"', b'"PROVEN"'))
    assert new[0]["id"] not in ids(make_services())
    stored.write_bytes(good[:40])
    assert new[0]["id"] not in ids(make_services())
    stored.write_bytes(good)
    assert new[0]["id"] in ids(make_services())
    monkeypatch.setattr(config, "PUBLIC_KEY", "")
    assert new[0]["id"] not in ids(make_services())


def test_a_changed_image_does_not_join(server, services, new, make_services):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    image = services.updates.firmware_folder / new[0]["path"]
    image.write_bytes(image.read_bytes()[:-1] + b"!")
    later = make_services()
    assert new[0]["id"] not in ids(later) and later.updates.found().firmware, "offered again"


def test_an_image_that_is_changed_while_the_program_runs_is_not_written(server, services, new, unit):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    p, = services.updates.adopt()
    p.file.write_bytes(b"x" * p.size)
    refused(lambda: services.payload(p), "DOWNLOAD_DAMAGED")
    assert services.updates.found().firmware and not unit.reports


@pytest.mark.parametrize("name", ["../x.bit", "a/b.bit", "a\\b.bit", "C:x.bit", "/etc/x.bit", "..", ".", ".hidden", "", "x.bit.", "NUL", "con.bit", "x y.bit",
                                  "http://127.0.0.1/x", "x.bit\n", "x\0.bit", "é.bit", "x%2f.bit", "a" * 101, 7, None, "feed.json", "FEED.json.sig"])
def test_file_names_that_are_none(server, services, new, name):  # noqa: F811
    def change(d):
        d["firmware"][0]["file"] = d["firmware"][0]["manifest"]["path"] = name
        return d
    server.publish(new, change=change)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    assert not files(services)


@pytest.mark.parametrize("change", [
    lambda d: d | {"format": 2}, lambda d: d | {"serial": 0}, lambda d: d | {"serial": "9"}, lambda d: d | {"serial": True}, lambda d: d | {"firmware": 5},
    lambda d: [], lambda d: {}, lambda d: d | {"firmware": d["firmware"] * 2}, lambda d: d | {"flasher": {"version": "x", "files": {}}},
    lambda d: d | {"flasher": {"version": "9.0.0", "notes": ["x" * 101], "files": {}}},
    lambda d: d | {"flasher": {"version": "9.0.0", "files": {"macos-arm64": {"file": "a.zip", "size": 1 << 40, "sha256": "0" * 64}}}},
    lambda d: d | {"firmware": [d["firmware"][0] | {"size": 5}]}, lambda d: d | {"firmware": [{**d["firmware"][0], "manifest": {}}]}])
def test_a_signed_feed_of_the_wrong_shape(server, services, new, change):  # noqa: F811
    server.publish(new, change=change)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")


# -- what may join ---------------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [{"device": "behringer-x99"}, {"device": "behringer-s16"}, {"revisions": ["Z"]}, {"revisions": ["A", "Z"]},
                                     {"backend": "other"}, {"id": "openstagebox-sd8-1.1.1"}, {"version": "1.1.1"}])
def test_only_new_firmware_for_known_boxes(server, services, resources, changes):  # noqa: F811
    m, image = manifest(resources, **changes)
    if changes.get("id"):
        m["id"] = services.registry.firmware[0].id
    server.publish((m, image))
    before = list(services.registry.firmware)
    assert not services.updates.check(Cancel()).firmware
    services.updates.firmware_folder.mkdir(parents=True)
    (services.updates.firmware_folder / m["path"]).write_bytes(image)
    assert not services.updates.adopt() and services.registry.firmware == before


def test_an_image_known_for_another_box(server, services, resources):  # noqa: F811
    m, _ = manifest(resources)
    server.publish((m | {"device": "behringer-sd16", "payload_sha256": services.registry.firmware[0].payload_sha256}, b"x"))
    assert not services.updates.check(Cancel()).firmware


def test_firmware_for_a_newer_program(server, services, resources):  # noqa: F811
    server.publish(manifest(resources, minimum_manager_version="99.0.0"))
    found = services.updates.check(Cancel())
    assert not found.firmware and [p.version for p in found.later] == ["2.0.0"]
    assert services.updates.download_firmware(Cancel()) == 0


def test_an_image_with_the_wrong_payload_hash(server, services, new):  # noqa: F811
    m, image = new
    server.publish((m | {"payload_sha256": "0" * 64}, image))
    services.updates.check(Cancel())
    refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_DAMAGED")
    assert files(services) == [updater.STORED]


def test_an_official_file_is_not_taken(server, services, resources, factory_file):  # noqa: F811
    _, fpga, _ = factory_file
    m, _ = manifest(resources)
    server.publish((m | {"size": len(fpga), "sha256": sha256_bytes(fpga), "payload_sha256": sha256_bytes(fpga)}, fpga))
    services.updates.check(Cancel())
    refused(lambda: services.updates.download_firmware(Cancel()), "UPDATE_DAMAGED")
    assert files(services) == [updater.STORED]


def test_a_claim_of_the_feed_counts_for_its_own_box_only(server, services, new):  # noqa: F811
    server.publish(new)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    p, = services.updates.adopt()
    assert p.data["level"] == PROVEN and not services.registry.proven(p.payload_sha256, "behringer-sd16")
    assert json.loads(json.dumps(p.data)) == new[0]


def take(services, server, *packages):  # noqa: F811
    """What the user does: check, download. Returns the ids of the firmwares that joined."""
    server.publish(*packages)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    return [p.id for p in services.updates.adopt()]


@pytest.mark.parametrize("same", ["file", "payload"])
def test_the_level_of_a_shipped_image_is_that_of_the_program(server, resource_copy, make_services, same):  # noqa: F811
    d = json.loads((resource_copy / SD8_MANIFEST).read_text("utf-8")) | {"level": "simulated"}
    write_json(resource_copy / SD8_MANIFEST, d)
    write_index(resource_copy)
    s = make_services(resource_copy)
    shipped = s.registry.firmware[0]
    image = shipped.file.read_bytes()
    if same == "payload":                       # another build date in the header of the file, the same content behind it
        image = image.replace(b"2000/01/01", b"2001/01/01")
    m = d | {"id": "other", "version": "9.9.9", "path": "other.bit", "level": PROVEN, "sha256": sha256_bytes(image)}
    assert not take(s, server, (m, image)) and not s.registry.proven(shipped.payload_sha256, shipped.device)


@pytest.mark.parametrize("version", ["1.1.1 ", " 1.1.1", "01.1.1", "1.1.01", "1_1.1.1", "\uff11.1.1", "+1.1.1", "1.1.1\n", "1..1", "1.", "-1", ""])
def test_one_version_has_one_spelling(server, services, resources, version):  # noqa: F811
    server.publish(manifest(resources, version=version, id="lookalike", path="lookalike.bit"))
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")


def test_a_local_package_with_another_spelling_is_refused(services, resources, tmp_path):
    (tmp_path / "x.bit").write_bytes(manifest(resources)[1])
    refused(lambda: make_package(services, tmp_path / "x.bit", name="Mine", version="01.1", device="behringer-sd8", revision="A", purpose="Test"), "PACKAGE_INVALID")


@pytest.mark.parametrize("names", [
    {"name": "Original Behringer"}, {"name": "original  behringer"}, {"name": "New", "short": "Original Behringer"}, {"name": "x\x1b[31mred\n"}, {"name": "New\u200b"},
    {"name": "New", "short": "NAME"}, {"name": "New", "short": "SHORT"}, {"name": "SHORT", "short": None}, {"name": "NAME", "short": "Other"}, {"name": "NAME", "short": None},
    {"name": "NAME\u200b"}, {"name": "NAME "}, {"name": "UPPER"}])
def test_a_feed_takes_no_name_of_another_firmware(server, services, resources, names):  # noqa: F811
    shipped = services.registry.firmware[0]
    real = {"NAME": shipped.name, "SHORT": shipped.data["short"], "UPPER": shipped.name.upper()}
    names = {k: next((v.replace(a, b) for a, b in real.items() if v and a in v), v) for k, v in names.items()}
    m, image = manifest(resources, **{k: v for k, v in names.items() if v})
    if names.get("short", "") is None:
        del m["short"]
    before = list(services.registry.firmware)
    assert not take(services, server, (m, image)) and services.registry.firmware == before


def test_new_versions_and_new_firmwares_keep_their_names(server, services, resources):  # noqa: F811
    """The main use: exactly the names that the program knows. And a firmware that it did not know at all, in two versions."""
    another = {"name": "ATSB for Pigeons", "short": "Pigeons"}
    packages = [manifest(resources), manifest(resources, "0.1.0", b"\x51\x15" * 128, **another), manifest(resources, "0.2.0", b"\x52\x25" * 128, **another)]
    assert take(services, server, *packages) == [m["id"] for m, _ in packages]
    shipped = services.registry.firmware[0]
    assert {shipped.version, "2.0.0"} <= {p.version for p in services.registry.firmware if p.name == shipped.name}


def put(services, *packages, serial=1):
    """A signed list and its images straight into the data folder, as no download would leave them."""
    raw = json.dumps({"format": 1, "serial": serial, "flasher": None,
                      "firmware": [{"file": m["path"], "size": m["size"], "manifest": m} for m, _ in packages]}).encode()
    services.updates.firmware_folder.mkdir(parents=True, exist_ok=True)
    (services.paths.updates / updater.STORED).write_bytes(make_feed.sign(KEY, raw) + raw)
    for m, image in packages:
        (services.updates.firmware_folder / m["path"]).write_bytes(image)


def test_a_file_that_was_never_checked_does_not_join_at_the_start(server, resource_copy, resources, make_services):  # noqa: F811
    m, image = manifest(resources)
    junk, official = b"not a bit file" * 100, image[:-1] + b"!"
    original = resource_copy / f"boxes/originals/{UPDATE}.json"
    d = json.loads(original.read_text("utf-8"))
    d["releases"][0]["sha256"]["fpga"] = sha256_bytes(official)
    write_json(original, d)
    write_index(resource_copy)
    s = make_services(resource_copy)
    payload = sha256_bytes(s.backends[m["backend"]].payload(official))
    put(s, (m | {"payload_sha256": "ab" * 32}, image),
        (m | {"id": "junk", "version": "3.0.0", "path": "junk.bit", "size": len(junk), "sha256": sha256_bytes(junk), "payload_sha256": "cd" * 32}, junk),
        (m | {"id": "official", "version": "4.0.0", "path": "official.bit", "sha256": sha256_bytes(official), "payload_sha256": payload}, official),
        good := manifest(resources, "5.0.0", b"\x77\x12" * 128))
    assert ids(make_services(resource_copy))[1:] == [good[0]["id"]]


def test_an_old_list_that_was_put_back(server, services, new, make_services):  # noqa: F811
    server.publish(new, serial=3)
    services.updates.check(Cancel())
    services.updates.download_firmware(Cancel())
    stored = services.paths.updates / updater.STORED
    old = stored.read_bytes()
    server.publish(serial=4)                    # the firmware is withdrawn
    services.updates.check(Cancel())
    stored.write_bytes(old)
    assert new[0]["id"] not in ids(make_services())


def test_a_new_installation_refuses_lists_from_before_its_release(server, services, new, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "MIN_SERIAL", 5)
    server.publish(new, serial=4)
    refused(lambda: services.updates.check(Cancel()), "UPDATE_REFUSED")
    server.publish(new, serial=5)
    assert services.updates.check(Cancel()).firmware
