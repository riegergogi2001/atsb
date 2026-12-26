# PyInstaller recipe. Windows: one portable .exe. macOS: one .app.
import os
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
RESOURCES = Path(os.environ.get("ATSB_RESOURCES") or ROOT.parent / "build/staging/flasher/resources").resolve()
if not (RESOURCES / "resource-index.json").is_file():
    raise SystemExit(f"{RESOURCES} is not staged: run scripts/prepare_resources.py first")
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/atsb/__init__.py").read_text())[1]
WINDOWS = sys.platform == "win32"

a = Analysis(
    [str(ROOT / "src/atsb/__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(RESOURCES), "resources"), (str(ROOT.parent / "LICENSE"), "."), (str(ROOT.parent / "DISCLAIMER.md"), "."), (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
           (str(ROOT / "licenses"), "licenses"), (str(ROOT.parent / "LICENSES/Apache-2.0.txt"), "licenses"),
           (str(ROOT.parent / "LICENSES/Inferno-FPGA-NOTICE.txt"), "licenses"),
           (str(ROOT.parent / "LICENSES/OpenStagebox-THIRD_PARTY_NOTICES.md"), "licenses"),
           # What an S32 image needs beside it; the text of the GPL is in licenses/ already.
           (str(ROOT.parent / "boxes/behringer-s32/s32flex-plus/aoip/LICENSE.txt"), "licenses/s32-aoip"),
           (str(ROOT.parent / "boxes/behringer-s32/s32flex-plus/aoip/LICENSES/MIT-RadioFoundry.txt"), "licenses"), (str(ROOT / "docs/user-guide.md"), "docs"), (str(ROOT / "docs/original-firmware.md"), "docs")],
    hiddenimports=["hid"],
    excludes=["tkinter", "unittest", "pydoc", "PIL", "pytest", "setuptools", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvg", "PySide6.QtTest",
              "PySide6.QtDBus"],
)
# Qt parts the hooks add and a widgets-only program never loads.
DROP = re.compile(r"(Qt6?(Qml|QmlModels|QmlMeta|QmlWorkerScript|Quick|OpenGL|Pdf|Svg|VirtualKeyboard)\b"
                  r"|opengl32sw|/translations/|/(tls|networkinformation|generic|platforminputcontexts|iconengines)/"
                  r"|imageformats/(?!.*(qico|qjpeg)))", re.I)
keep = lambda toc: [t for t in toc if not DROP.search(t[0].replace("\\", "/"))]
a.binaries, a.datas = keep(a.binaries), keep(a.datas)
pyz = PYZ(a.pure)

if WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                     VarStruct, VSVersionInfo)
    n = tuple(int(x) for x in VERSION.split(".")) + (0,)
    info = VSVersionInfo(ffi=FixedFileInfo(filevers=n, prodvers=n), kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "ATSB project"), StringStruct("FileDescription", "ATSB Flasher"),
            StringStruct("FileVersion", VERSION), StringStruct("ProductName", "ATSB Flasher"),
            StringStruct("ProductVersion", VERSION), StringStruct("OriginalFilename", "ATSB-Flasher.exe")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="ATSB-Flasher", console=False, upx=False,
              icon=str(ROOT / "assets/icon.ico"), version=info, uac_admin=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ATSB-Flasher", console=False, upx=False,
              icon=str(ROOT / "assets/icon.icns"),
              codesign_identity=os.environ.get("ATSB_SIGN_IDENTITY") or None)       # none: signed for this Mac only
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="ATSB-Flasher")
    app = BUNDLE(coll, name="ATSB-Flasher.app", icon=str(ROOT / "assets/icon.icns"),
                 bundle_identifier="io.github.riegergogi2001.atsb-flasher", version=VERSION,
                 info_plist={"NSHighResolutionCapable": True, "CFBundleDisplayName": "ATSB Flasher",
                             "LSMinimumSystemVersion": "14.4",       # that of the packed Qt
                             "NSLocalNetworkUsageDescription": "Live reads the state of your stageboxes over the network."})
