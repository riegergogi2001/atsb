# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The script that makes the feed: what it builds is what the program accepts, and what it refuses to build or to read."""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from conftest import UPDATE
from atsb.core.fsutil import sha256_bytes, write_json
from atsb.updates import ed25519
from simulated_updates import KEY, PUBLIC, make_feed, manifest

import prepare_resources  # noqa: E402 - last: make_feed.py puts its folder on the path


@pytest.fixture
def made(tmp_path, resource_copy, monkeypatch):
    """A repository with one firmware, its image under another name, a release file, and the key. Returns a function that runs the
    script with further arguments and gives the feed."""
    monkeypatch.setattr(prepare_resources, "REPO", resource_copy)
    monkeypatch.setattr(make_feed, "REPO", resource_copy)
    m, image = manifest(resource_copy, "3.0.0")
    folder = tmp_path / "images"
    folder.mkdir()
    (folder / "some name.bin").write_bytes(image)
    for old in resource_copy.glob("boxes/*/*/*.json"):
        old.unlink()
    (resource_copy / "boxes/behringer-sd8/openstagebox/3.0.0.json").write_text(json.dumps(m), "utf-8")
    (tmp_path / "ATSB-Flasher.zip").write_bytes(b"program")
    key = tmp_path / "key"
    key.write_text(KEY.hex())
    key.chmod(0o600)

    def run(*more):
        monkeypatch.setattr(sys, "argv", ["make_feed.py", "--key", str(key), "--images", str(folder), "--out", str(tmp_path / "feed"), *more])
        make_feed.main()
        return make_feed.check(tmp_path / "feed", PUBLIC)
    return run


def test_a_feed_that_the_program_accepts(made, tmp_path):
    feed = made("--program", f"macos-arm64={tmp_path / 'ATSB-Flasher.zip'}", "--version", "9.0.0", "--note", "New.")
    assert (feed.serial, feed.program.version, feed.program.notes) == (1, "9.0.0", ("New.",))
    assert feed.program.files["macos-arm64"].sha256 == sha256_bytes(b"program")
    assert sorted(p.name for p in (tmp_path / "feed").iterdir()) == ["ATSB-Flasher.zip", "feed.json", "feed.json.sig", "update-sd8-3.0.0.bit"]
    assert ed25519.verify(PUBLIC, (tmp_path / "feed/feed.json.sig").read_bytes(), (tmp_path / "feed/feed.json").read_bytes())
    assert KEY.hex() not in (tmp_path / "feed/feed.json").read_text("utf-8")
    assert made().serial == 2 and made("--serial", "9").serial == 9


@pytest.mark.parametrize("more, words", [(["--serial", "1"], "higher than 1"), (["--note", "x" * 200, "--program", "macos-arm64=ZIP"], "refuses this feed"),
                                         (["--program", "amiga=ZIP"], "macos-arm64"), (["--program", "macos-arm64=none.zip"], "and a file")])
def test_what_it_refuses_leaves_the_last_feed(made, tmp_path, more, words):
    made()
    with pytest.raises(SystemExit, match=words):
        made(*(x.replace("ZIP", str(tmp_path / "ATSB-Flasher.zip")) for x in more))
    assert make_feed.check(tmp_path / "feed", PUBLIC).serial == 1


def test_a_web_server_can_read_everything(made, tmp_path):
    before = os.umask(0o077)
    try:
        made("--program", f"macos-arm64={tmp_path / 'ATSB-Flasher.zip'}")
    finally:
        os.umask(before)
    if sys.platform != "win32":
        assert {p.stat().st_mode & 0o777 for p in (tmp_path / "feed").iterdir()} == {0o644} and (tmp_path / "feed").stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize("change", [{"payload_sha256": "cd" * 32}, {"revisions": ["Z"]}, {"controller_versions": ["09.00"]}])
def test_a_package_that_the_program_would_refuse(made, tmp_path, resource_copy, change):
    path = resource_copy / "boxes/behringer-sd8/openstagebox/3.0.0.json"
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | change), "utf-8")
    with pytest.raises(SystemExit, match="refuses update-sd8-3.0.0.bit"):
        made()
    assert not (tmp_path / "feed").exists()


def test_there_is_always_a_feed(made, tmp_path, monkeypatch):
    """Files are replaced one by one, the list after them, and old files go last."""
    zip_ = tmp_path / "ATSB-Flasher.zip"
    made("--program", f"macos-arm64={zip_}")
    order, real = [], os.replace

    def replace(a, b):
        real(a, b)
        if Path(b).parent == tmp_path / "feed":
            order.append(Path(b).name)
            assert (tmp_path / "feed/feed.json").is_file() and (tmp_path / "feed/ATSB-Flasher.zip").is_file()
    monkeypatch.setattr(make_feed.os, "replace", replace)
    made()
    assert order == ["update-sd8-3.0.0.bit", "feed.json", "feed.json.sig"] and not (tmp_path / "feed/ATSB-Flasher.zip").exists()
    made("--program", f"macos-arm64={zip_}")
    zip_.write_bytes(b"another")
    with pytest.raises(SystemExit, match="another name"):
        made("--program", f"macos-arm64={zip_}")


def test_it_deletes_no_other_folder(made, tmp_path):
    made()
    (tmp_path / "feed/notes.txt").write_text("mine")
    with pytest.raises(SystemExit, match="notes.txt"):
        made()
    (tmp_path / "feed/feed.json").unlink()
    with pytest.raises(SystemExit, match="other files"):
        made()
    assert (tmp_path / "feed/notes.txt").read_text() == "mine"


def test_no_official_file_as_release(made, tmp_path, resource_copy):
    update = resource_copy / f"boxes/originals/{UPDATE}.json"
    d = json.loads(update.read_text("utf-8"))
    d["releases"][0]["sha256"] = {"fpga": sha256_bytes(b"f" * 1000), "controller": sha256_bytes(b"c" * 1000)}
    write_json(update, d)
    (tmp_path / "ATSB-Flasher.zip").write_bytes(b"f" * 1000)
    with pytest.raises(SystemExit, match="must not be distributed"):
        made("--program", f"macos-arm64={tmp_path / 'ATSB-Flasher.zip'}")
    assert not (tmp_path / "feed").exists()


def test_the_private_key(tmp_path, resource_copy, monkeypatch, capsys):
    monkeypatch.setattr(make_feed, "REPO", resource_copy)
    key = tmp_path / "key"
    key.write_text(KEY.hex() + "\n")
    key.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["make_feed.py", "--key", str(key), "--public"])
    make_feed.main()
    assert capsys.readouterr().out.strip() == PUBLIC.hex()
    if sys.platform != "win32":
        key.chmod(0o644)
        with pytest.raises(SystemExit, match="others can read"):
            make_feed.read_key(key)
        key.chmod(0o600)
    inside = shutil.copy(key, resource_copy / "key")
    with pytest.raises(SystemExit, match="repository"):
        make_feed.read_key(inside)
    key.write_text("short")
    with pytest.raises(SystemExit, match="64 hexadecimal"):
        make_feed.read_key(key)
