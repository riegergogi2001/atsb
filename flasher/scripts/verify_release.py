#!/usr/bin/env python3
"""Verify a packaged build, then write SHA256SUMS and release-manifest.json next to it.

The program is copied alone to an empty folder and started with a minimal environment, so that a
dependency on this repository or on Python would show up.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from atsb import APP_NAME, __version__  # noqa: E402
from atsb.core.fsutil import sha256_file, write_json  # noqa: E402
from atsb.flashing.factory import holds_manufacturer_content  # noqa: E402
from atsb.packages.registry import Registry  # noqa: E402
from atsb.platform.paths import resource_root  # noqa: E402


def self_test(program: Path) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        alone = Path(tmp) / "usb drive é" / program.name          # a path with spaces and accents
        alone.parent.mkdir()
        if program.is_dir():
            shutil.copytree(program, alone, symlinks=True)
            exe = alone / "Contents/MacOS/ATSB-Flasher"
        else:
            exe = Path(shutil.copyfile(program, alone))
        keep = ("SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "HOME", "PROGRAMDATA",
                "PROGRAMFILES", "PROGRAMFILES(X86)", "WINDIR", "TMPDIR")
        env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        env["PATH"] = os.path.join(os.environ.get("SYSTEMROOT", ""), "System32") if os.name == "nt" else "/usr/bin:/bin"
        out = Path(tmp) / "result.json"
        r = subprocess.run([str(exe), "self-test", "--output", str(out)], env=env, cwd=tmp, timeout=180,
                           capture_output=True)
        if not out.exists():
            sys.exit(f"ERROR: the packaged program did not run (code {r.returncode}): {r.stderr.decode(errors='replace')}")
        result = json.loads(out.read_text("utf-8"))
        if r.returncode or result["result"] != "passed" or not result["packaged"] or result["version"] != __version__:
            sys.exit("ERROR: self-test failed\n" + json.dumps(result, indent=2))
        return result


def content(program: Path) -> list[str]:
    """Names of everything that was packaged."""
    if program.is_dir():
        return [p.relative_to(program).as_posix() for p in program.rglob("*") if p.is_file()]
    from PyInstaller.archive.readers import CArchiveReader
    return [n.replace("\\", "/") for n in CArchiveReader(str(program)).toc]


def no_manufacturer_content(program: Path) -> int:
    """No packaged file may be an official update, a part of one, or an archive with one."""
    updates = Registry(resource_root()).originals.values()
    if program.is_dir():
        blobs = [p.read_bytes() for p in program.rglob("*") if p.is_file()]
    else:
        from PyInstaller.archive.readers import CArchiveReader
        arc = CArchiveReader(str(program))
        blobs = [b for n in arc.toc if (b := arc.extract(n))]
    if any(holds_manufacturer_content(b, updates) for b in blobs if isinstance(b, bytes)):
        sys.exit("ERROR: manufacturer firmware found in the package")
    return len(blobs)


def main() -> None:
    program = Path(sys.argv[1]).resolve()
    result = self_test(program)
    names = content(program)
    # What has to go with the images: the licence with its Required Notice lines, the texts of WavesProtocol and
    # Inferno-FPGA, the notices of the SD8 firmware, the licences of the S32 firmwares.
    for wanted in ("LICENSE", "DISCLAIMER.md", "THIRD_PARTY_NOTICES.md", "resource-index.json", "WavesProtocol-MIT.txt",
                   "Apache-2.0.txt", "Inferno-FPGA-NOTICE.txt", "user-guide.md", "original-firmware.md", "OpenStagebox-THIRD_PARTY_NOTICES.md", "GPL-3.0.txt", "s32-aoip/LICENSE.txt",
                   "MIT-RadioFoundry.txt"):
        if not any(n.endswith(wanted) for n in names):
            sys.exit(f"ERROR: {wanted} is not in the package")
    checked = no_manufacturer_content(program)
    reg = Registry(resource_root())
    images = [p.id for p in reg.firmware if any(n.endswith(p.data["path"]) for n in names)]
    published = program if program.is_file() else program.parent / "ATSB-Flasher-macos.zip"
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True) \
        if shutil.which("git") else None
    write_json(program.parent / "release-manifest.json", {
        "application": APP_NAME, "version": __version__,
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_commit": os.environ.get("ATSB_COMMIT") or (commit.stdout.strip() if commit else None) or None,
        "build_system": platform.platform(), "python": platform.python_version(),
        "file": {"name": published.name, "size": published.stat().st_size, "sha256": sha256_file(published)},
        "known_firmware": [{"id": p.id, "version": p.version, "sha256": p.sha256} for p in reg.firmware],
        "images_inside": images, "self_test": result["checks"]})
    files = [published, program.parent / "release-manifest.json"]
    (program.parent / "SHA256SUMS").write_bytes("".join(f"{sha256_file(f)}  {f.name}\n" for f in files).encode())
    print(json.dumps(result["checks"], indent=2))
    print(f"ok  {published.name}: {published.stat().st_size / 1e6:.1f} MB, {checked} packaged files checked, {len(images)} firmware images inside")


if __name__ == "__main__":
    main()
