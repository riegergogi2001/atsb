# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Staging script: what a build gets, and what it must refuse."""
import importlib.util
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from atsb.core.fsutil import sha256_bytes, write_json
from atsb.packages.registry import Registry
from atsb.platform.paths import SOURCE
from simulated import factory_updater

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/prepare_resources.py"


@pytest.fixture
def staging():
    spec = importlib.util.spec_from_file_location("prepare_resources", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


IMAGES = {"one": b"\x01" * 700, "two": b"\x02" * 900}


@pytest.fixture
def pinned(staging, tmp_path, monkeypatch):
    """A repository whose two manifests of the SD16 pin small made-up files, and a folder that has them under other names."""
    repo = tmp_path / "repo"
    shutil.copytree(staging.REPO / "boxes", repo / "boxes", ignore=shutil.ignore_patterns("*.v", "*.c", "*.h", "tests", "sim", "rtl", "docs", "fw"))
    for f in [*repo.glob("boxes/behringer-sd16/*/*.json"), *repo.glob("boxes/behringer-sd8/*/*.json"),
              *repo.glob("boxes/behringer-s32/*/*.json")]:
        f.unlink()
    template = json.loads((staging.REPO / "boxes/behringer-sd16/soundgrid/1.4.0.json").read_text("utf-8"))
    folder = tmp_path / "images"
    folder.mkdir()
    for name, data in IMAGES.items():
        write_json(repo / f"boxes/behringer-sd16/{name}/1.0.json", template | {
            "id": name, "name": name, "path": f"{name}.bit", "size": len(data), "sha256": sha256_bytes(data), "payload_sha256": sha256_bytes(data + b"p")})
        (folder / f"download ({name}).bin").write_bytes(data)
    monkeypatch.setattr(staging, "REPO", repo)
    return folder


@pytest.fixture
def staged(staging, tmp_path):
    staging.stage(tmp_path / "resources", None)
    staging.check(tmp_path / "resources")
    return tmp_path / "resources"


def test_without_images_only_definitions_manifests_and_icons_are_staged(staged):
    assert {p.suffix for p in staged.rglob("*") if p.is_file()} == {".json", ".png"}


def test_images_are_found_by_their_content(staging, pinned, tmp_path, capsys):
    (pinned / "notes.txt").write_text("not asked for")
    staging.stage(res := tmp_path / "resources", pinned)
    staging.check(res)
    assert {p.name: p.read_bytes() for p in res.rglob("*.bit")} == {f"{n}.bit": d for n, d in IMAGES.items()}
    assert "2 images" in capsys.readouterr().out and not list(res.rglob("notes*"))
    r = Registry(res)
    for p in r.firmware:
        p.verify()
    assert not r.verify_index()


@pytest.mark.parametrize("damage", ["missing", "one byte", "longer"])
def test_a_missing_or_other_image_stops_the_build(staging, pinned, tmp_path, damage):
    f = pinned / "download (two).bin"
    data = f.read_bytes()
    f.unlink() if damage == "missing" else f.write_bytes(data[:-1] + b"x" if damage == "one byte" else data + b"x")
    with pytest.raises(SystemExit, match="two"):
        staging.stage(tmp_path / "resources", pinned)
    assert not (tmp_path / "resources").exists(), "nothing half finished"


def test_an_image_that_changes_or_goes_after_staging_stops_the_build(staging, pinned, tmp_path):
    staging.stage(res := tmp_path / "resources", pinned)
    image = next(res.rglob("one.bit"))
    image.write_bytes(IMAGES["two"])
    with pytest.raises(SystemExit, match="not the image that its manifest pins"):
        staging.check(res)
    image.unlink()
    with pytest.raises(SystemExit, match="missing"):
        staging.check(res)


def test_a_manufacturer_file_is_refused_even_with_a_manifest(staging, pinned, tmp_path, monkeypatch):
    """Whatever a manifest says: the content of an official update is never packed."""
    update = next((staging.REPO / "boxes/originals").glob("*.json"))
    d = json.loads(update.read_text("utf-8"))
    d["releases"][0]["sha256"]["fpga"] = sha256_bytes(IMAGES["one"])
    write_json(update, d)
    staging.stage(res := tmp_path / "resources", pinned)
    with pytest.raises(SystemExit, match="must not be distributed"):
        staging.check(res)


def updater():
    """A made-up official updater, and the hashes of its payloads."""
    fpga, controller = b"\x11" * 510716, b"\x22" * 12288
    return factory_updater(fpga, controller), {"fpga": sha256_bytes(fpga), "controller": sha256_bytes(controller)}


def zipped(data):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("folder/updater.exe", data)
    return out.getvalue()


@pytest.mark.parametrize("wrap", [bytes, zipped, lambda d: d + b"one more"], ids=["the program", "in an archive", "changed a little"])
def test_a_whole_official_updater_is_refused_too(staging, pinned, tmp_path, wrap):
    """Not only its payloads: a manifest that pins the file of the manufacturer as it is downloaded does not get it into the program."""
    data, hashes = updater()
    data = wrap(data)
    f = next((staging.REPO / "boxes/originals").glob("*.json"))
    d = json.loads(f.read_text("utf-8"))
    d["releases"][0]["sha256"] = hashes
    write_json(f, d)
    manifest = staging.REPO / "boxes/behringer-sd16/one/1.0.json"
    write_json(manifest, json.loads(manifest.read_text("utf-8")) | {"size": len(data), "sha256": sha256_bytes(data)})
    (pinned / "download.exe").write_bytes(data)
    staging.stage(res := tmp_path / "resources", pinned)
    with pytest.raises(SystemExit, match="must not be distributed"):
        staging.check(res)


def test_the_finished_program_is_searched_the_same_way(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("verify_release", SCRIPT.with_name("verify_release.py"))
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    data, hashes = updater()
    app = tmp_path / "X.app"
    app.mkdir()
    (app / "harmless.zip").write_bytes(zipped(b"x"))
    assert verify.no_manufacturer_content(app) == 1
    real = Registry(SOURCE)
    next(iter(real.originals.values())).releases[0]["sha256"] = hashes
    monkeypatch.setattr(verify, "Registry", lambda _: real)
    (app / "harmless.zip").write_bytes(zipped(data))
    with pytest.raises(SystemExit, match="manufacturer"):
        verify.no_manufacturer_content(app)


def test_an_image_in_a_sub_folder_is_refused_with_a_message(staging, pinned, tmp_path):
    manifest = staging.REPO / "boxes/behringer-sd16/one/1.0.json"
    write_json(manifest, json.loads(manifest.read_text("utf-8")) | {"path": "images/one.bit"})
    with pytest.raises(SystemExit, match="lies beside its manifest, not in a sub-folder: one: images/one.bit"):
        staging.stage(tmp_path / "resources", pinned)


def test_the_builder_says_where_the_images_are(staging, tmp_path, monkeypatch):
    monkeypatch.delenv("ATSB_IMAGES", raising=False)
    monkeypatch.setattr("sys.argv", ["prepare_resources.py", "--stage", str(tmp_path / "resources")])
    with pytest.raises(SystemExit, match="--without-images"):
        staging.main()
    assert not (tmp_path / "resources").exists()


@pytest.mark.parametrize("name", ["boxes/behringer-sd16/soundgrid/image.bit", "boxes/new-box/box.json"])
def test_any_other_file_stops_the_build(staging, staged, name):
    (staged / name).parent.mkdir(parents=True, exist_ok=True)
    (staged / name).write_bytes((staged / "boxes/behringer-sd8/box.json").read_bytes())
    with pytest.raises(SystemExit, match="not on the allowlist"):
        staging.check(staged)


def test_a_changed_file_stops_the_build(staging, staged):
    f = staged / "boxes/behringer-sd8/openstagebox/1.1.1.json"
    f.write_text(f.read_text("utf-8").replace("SD8", "SD8 "), "utf-8")
    with pytest.raises(SystemExit, match="differs from the repository"):
        staging.check(staged)


def test_a_folder_with_other_content_is_not_replaced(staging, tmp_path):
    (tmp_path / "mine.txt").write_text("x")
    with pytest.raises(SystemExit, match="refusing"):
        staging.stage(tmp_path, None)
    assert (tmp_path / "mine.txt").exists()
