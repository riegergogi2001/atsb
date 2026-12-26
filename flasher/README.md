# ATSB Flasher

Desktop application that writes a firmware, or the original one, to a supported stagebox over USB. It works offline; no Python and no
FPGA tool needed by the user. The released program holds every version of every
firmware in `boxes/`; the official update of a manufacturer is never inside.

![First page with an SD16](../docs/images/sd16.png)

More pictures, all with simulated boxes: [nothing connected](../docs/images/not-connected.png), [SD8](../docs/images/sd8.png), [several boxes](../docs/images/several.png), [an (i)](../docs/images/info.png),
[checks page of a firmware that is not proven](../docs/images/confirm.png), [writing](../docs/images/writing.png), [done](../docs/images/done.png),
[all boxes](../docs/images/all-boxes.png), [adding a firmware](../docs/images/add-firmware.png), [one running box](../docs/images/live.png), [all of them](../docs/images/live-all.png).

It is based on OpenStagebox Manager 0.9.0, extended and renamed, without the Waves LV1 driver. It has
its own data folder and never reads that of the Manager. Both share one lock, so that only one of them writes at a time.

| Read | For |
|---|---|
| [User guide](docs/user-guide.md), [troubleshooting](docs/troubleshooting.md) | sound technicians |
| [Validation](docs/validation.md) | what was tested, and **what was not** |
| [Changelog](CHANGELOG.md) | versions |
| [Third-party notices](THIRD_PARTY_NOTICES.md) | licences |

## Resources

From source, the program reads the box definitions and manifests in [`boxes/`](../boxes/README.md) of the repository. For a
build, `scripts/prepare_resources.py` copies them, the icons and the firmware images to `build/staging/flasher/resources` with an index of
their SHA-256. Any other file there stops the build.

**The images are not in the repository.** They come from a folder of the person who builds: `--images FOLDER` or `ATSB_IMAGES`. The script looks
for them by content, whatever their names, takes only a file whose size and SHA-256 a manifest in `boxes/` pins, and stops if one is missing. An official update, a part of one or an
archive with one stops it too, whatever a manifest says; `verify_release.py` looks once more in the finished program.
`--without-images` makes a program without any; the user then selects the files. A further firmware needs its manifest and its file, no
change of the program. `--mac-package FILE.pkg` (`make flasher MAC_PACKAGE=…`) adds the installer of [ATSB VSC](../mac-aoip/README.md), with a `.json` beside it that names
its version, size and SHA-256; without it the Install button on the page This Mac stays off. The texts that go with the images are packed too: `LICENSE` with both Required Notice lines, and in
`licenses/` those of WavesProtocol, Inferno-FPGA and the SD8 firmware.

## Build

Needs 64-bit Python 3.11 or newer, on the build machine only. The first run downloads the pinned packages of
`scripts/requirements-build.txt` into `.venv-build`. The build stops if a staged file is missing, changed or unknown, if a
test fails, or if the finished program does not pass its own self-test when copied alone to an empty folder.

**macOS**: `make flasher IMAGES=<folder>` at the root; without `IMAGES` the program contains no image. Result: `dist/ATSB-Flasher-macos.zip` (the `.app`), for the architecture of the
Python. An Intel version comes from Apple silicon too, with Rosetta and an x86_64 Python (`uv python install cpython-3.12-macos-x86_64-none`) as `PYTHON` and in an own checkout; rename its zip. For a release, set `ATSB_SIGN_IDENTITY` (a Developer ID Application certificate) and `ATSB_NOTARY_PROFILE` (a profile of
`xcrun notarytool store-credentials`), both in the login keychain of the build Mac. The releases from 0.12.0 on are made without them: macOS then opens the program on another Mac only after its
user allows it. Take a Python from python.org or `uv` for it: that of Homebrew is made for the macOS of the build Mac only, and an older one may not start
the program.

**Windows** 10 or 11 x64, not tried under this name yet:

```powershell
python scripts\prepare_resources.py --images <folder>
.\scripts\build.ps1 -Release
.\scripts\build.ps1 -Release -Python C:\path\python.exe -SignThumbprint <thumbprint>
```

Result in `dist\`: `ATSB-Flasher.exe`, `SHA256SUMS`, `release-manifest.json`. `-SignThumbprint` uses a certificate of the
Windows certificate store and needs `signtool.exe`. No key is ever read from the repository.

Offline build machine: set `PIP_NO_INDEX=1` and `PIP_FIND_LINKS=<folder of wheels>`. Outside a git checkout, set
`ATSB_COMMIT` so that the release manifest names its source.

## Develop

```bash
python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements-build.txt
PYTHONPATH=src .venv/bin/python -m atsb            # interface
PYTHONPATH=src .venv/bin/python -m atsb status     # command line
.venv/bin/python -m pytest -q --numprocesses auto  # simulated boxes, placeholder images
QT_SCALE_FACTOR=2 ATSB_SHOTS=../docs/images .venv/bin/python -m pytest -q tests/test_pictures.py   # pictures of the documents
```

| Folder of `src/atsb` | Role |
|---|---|
| `devices/` | box definitions (`boxes/<box>/box.json`): `schema.py` checks them, `base.py` identifies a connected box; `front.py`: the drawing of its front (`front.json`) |
| `flashing/` | `base.py`: the interface of a USB protocol; `backends/`: the protocols, listed in `BACKENDS`: `sdx_hid.py` (SD8, SD16) and `s32_hid.py` over their common `hid_blocks.py`, `s32_image.py` the [image file of the S32](../boxes/behringer-s32/docs/usb-image.md); `factory.py`: reader of the official updates |
| `packages/` | `manifest.py`: schema; `package.py`: files and SHA-256; `registry.py`: choice, compatibility, and what is proven; `levels.py`: the words; `local.py`: packages added on this computer |
| `operations/` | install and restore: `prepare()` changes nothing, `run()` executes. `choices.py`: the firmwares of a box; `package_maker.py`: takes a file into the local packages |
| `core/`, `platform/`, `diagnostics/` | errors, state, paths, logs, report; `platform/networks.py`: the networks of this computer; `core/terms.py`: the liability text, read from `DISCLAIMER.md` |
| `live/` | the running boxes, read only. `source.py`: what the page shows, and the interface for one more protocol; `web_api.py`: the two requests and the checks of every answer; `web_source.py`: finds and follows the boxes; `words.py`: from values to words |
| `updates/` | [new versions over the network](../docs/updates.md). `config.py`: address and public key; `ed25519.py`: checks a signature; `feed.py`: the signed list; `fetch.py`: the only downloads; `updater.py`: what is new, and what may join the list |
| `ui/`, `cli.py` | two front ends over the same operations; see below |

**An image only reaches the model it was made for.** The SD8 and the SD16 have the same USB identifiers and the same
FPGA: only the product string and the `device` of the manifest tell them apart. Every `Image` carries its (device,
revision) pairs, which the operations and the backend compare with the connected unit, and the registry refuses one
file pinned for two models. Right before a write, the SHA-256 of what will be sent is looked up once more, whatever the manifest
says of it. `tests/test_firmware_targets.py` checks this in both directions.

Simulated hardware exists only in `tests/simulated.py`. The application has no simulation mode.

## No box is built in

The program has no line for a certain box. It takes the USB identifiers, the words of the pages, the limits and the way back from
`box.json`, the firmwares from the manifests, and the protocol from the backend that `box.json` names. `tests/test_another_box.py`
and `tests/test_home.py` prove it with an invented box, an invented protocol and an invented image format that exist only in the tests.
The live side is the exception: it reads the web interface that the firmwares of the SD16 have (`live_status` in `box.json`).

What it does not do, on purpose:

- load or run code from a package: only its manifest and one image are read;
- write an unknown box, revision or controller version, or offer a way to force it;
- guess a model, take a box definition from the data folder, or raise a level because a local file says so;
- send anything about the computer or its user.

It downloads only [updates](../docs/updates.md), and only from the one address in `updates/config.py`. It is a release of the public repository, and GitHub hands the
files out from a host of its own. The live side talks to the stageboxes in the local network only.

## The window

| File of `ui/` | Role |
|---|---|
| `main.py`, `header.py` | window, menus; the top line with the box, the switch and the state |
| `home.py` | which box is on the first page; the front, and below it the firmware side or the live side |
| `firmware_panel.py`, `firmware_table.py`, `firmware_info.py` | which firmware and version is chosen and what the button does; the rows; their (i) |
| `write_bar.py`, `write_lines.py` | the line and the button at the bottom; its words in every state |
| `one_click.py`, `write_button.py` | when a click writes; the button that can write, and what keeps a key from pressing it |
| `operation.py` | checks, progress and result of a firmware that is not proven |
| `front_view.py`, `front_painter.py`, `socket_painter.py` | the front of a box from its data, with the levels on the live side; how each part of it looks |
| `mac_page.py` | This Mac: which version of ATSB VSC is installed, and the button that opens its installer (`platform/mac_software.py`) |
| `live_page.py`, `tiles.py` | the live side: one box, or all as tiles; the tiles also show several connected boxes on the firmware side |
| `journal.py`, `memory_map.py`, `details.py` | what happened, the blocks of the last write, everything else that can be looked up |
| `boxes_page.py`, `add_firmware.py`, `drop_area.py`, `guide_page.py`, `terms_window.py` | supported boxes; takes a file, also a dropped one; the user guide; the liability text |
| `update_control.py`, `update_notice.py`, `updates_page.py` | when updates are looked for and added, never during a write; the line on the first page; the page |
| `info_button.py`, `menu_button.py`, `switch.py`, `widgets.py`, `focus_ring.py`, `motion.py`, `theme.py` | shared controls; short movements; the ring around the control that has the keyboard; colours and sizes, light and dark after the system |

**One line.** In each state the first page has one line of visible text and one button. What is not needed at every look is behind an (i),
with two exceptions that always stand there: “Disconnect all XLRs, keep USB connected” beside every button that writes, and “Do not switch off” during a write. What the click
accepts and a known fault of the version (`fault` in its manifest) stand there too. The important word comes first, because the end of the line
gives way in a narrow window.

Amber is for the button that writes and for warnings, nothing else; the chosen row is grey, and a step that writes nothing, such as **Add**, is a light button. Red is for a fault. The font is that of the system.
A block is "confirmed" by the box: the page never says that the memory was checked or read, unless the backend reads it.

**Risk and liability.** The text is the marked part of [DISCLAIMER.md](../DISCLAIMER.md), nowhere else. Its version is made of its date and its
words, so a changed text is asked again. Whoever changes it changes the date in the mark too. `Operation.run` refuses to write without it, whatever page or command calls it (`tests/test_terms.py`).

## Firmwares and one click

Every box gets one row per firmware. The list is data: the names of the definition, every package made for the model, and the
official update of the manufacturer. A further firmware needs a package, no code. One button below the rows names what it does with the
chosen one.

**One click writes only what is proven** on the connected model, revision and controller version. `Registry.proven` decides it
by the SHA-256 of what is sent, and only a manifest in `boxes/` or one of a signed [update list](../docs/updates.md) counts. Any other firmware has the button **Check …**, which
opens the checks page. It says what to watch out for, and one press on its button confirms all of it; the button works after a second, so that a double click cannot write. The command line lists
the same statement, and `--yes` does not accept it. The operation asks for it itself, so no
page can leave it out (`tests/test_levels.py`).

`ui/one_click.py` decides when a click writes. Rules, each with a test in `tests/test_one_click.py`:

- One click gives at most one write. The operations and their checks are the usual ones. The two statements that every
  write needs are on the page, and the click accepts them; anything else a check asks for ends the click.
- What was written belongs to the box it was written to: the result ends when another box is connected, and an incomplete one says so.
- Without a stagebox the button is off. A click waits only if the stagebox went at the press, and “Write again” after a write that broke off, at
  most 5 minutes by the wall clock. It ends with Cancel, another page, a dialog, a
  hidden or minimised window, a computer that slept, two stageboxes, or a stagebox of another model or revision.
- No key writes by accident (`tests/test_one_click_keyboard.py`). A button that can write is a `WriteButton`: only Space
  presses it, and it gets the focus only from the Tab key. Qt would also give it the focus when another control is hidden
  or disabled, and with the arrow keys from the button beside it: `focus_guard` and `no_arrows` stop both.
- The button writes only the version it names of the chosen row, on the box that was there at the press, and only while “Unplug all XLRs,
  keep USB in” stands beside it and the firmware side is visible (`tests/test_look.py`, `tests/test_one_click_box_changed.py`). While “Write again” is offered, the row stays on the version of the failed click and its list is off; if
  that file changes or goes, the offer goes too (`tests/test_one_click_retry.py`).
- The arrow keys on the dot of a row only choose another row.
- A waiting click also ends when its package changes or a list of versions is opened.
- "Last written from this computer" in the (i) comes from the local record only: what another program wrote is not in it. It is empty from the start of a
  write to its end.

Some files stay on the computer of the user, in its data folder, and are checked again at every use. They must never
enter the repository, a test, a build or a release: an official update belongs to its manufacturer, and a local package can be a
private or untested image, for which a release would vouch. `prepare_resources.py` never looks into this folder.

| Folder | Content | Command |
|---|---|---|
| `firmware/` | local packages: `<id>.json`, with the schema of the manifests in `boxes/`, and its image | `add-firmware`, `make-package` |
| `original/` | copies of the official updates the user selected, `<id>.official-update` | `add-original` |
| `updates/` | the last accepted update list with its signature, `firmware/` with the downloaded images, `program/` with the newest ATSB Flasher | `updates --download` |

```bash
PYTHONPATH=src .venv/bin/python -m atsb make-package top.bit --name "My firmware" --version 0.1 \
    --device behringer-sd16 --revision A --controller 03.00 --purpose "For my mixer" --note "48 kHz only"
PYTHONPATH=src .venv/bin/python -m atsb add-original SD8_SD16_Firmware_3.1.zip
```

`make-package` applies the checks of a write to the image and prints its SHA-256. One version is one content:
other content under the same name and version is refused, unless `--replace` is given. Known and local packages with the same name, or with the short name of the known one, are one row; a local copy of an image that the program
holds is left out, by its content (`tests/test_packed_firmware.py`). With several versions, the version in
the row is a list, newest first; a click writes the version that the button names (`tests/test_one_click_versions.py`). The packages are
read again at every scan, when the page is shown and before a click, so a new one needs no restart.

A file comes in through **Add firmware…**, the button **Select file…**, or the commands above. Every package goes
through `package_maker._store`, which applies the checks of a write. An image without a manifest needs the words of the user; the page never
suggests a stagebox, because nothing in an image says for which one it was made.

With several stageboxes the user picks one in the menu at the top, by its serial number. Two with the same number cannot be picked.

## Live

The live side reads the [web interface](../boxes/behringer-sd16/soundgrid/docs/http-api.md) of the running boxes. No rights and no driver
are needed. Rules, each with a test:

- **Read only.** `live/web_api.py` is the only way to the network, and `Page` its whole list: `GET /s` and `GET /d`. The same interface
  changes gain and 48 V, so do not add to that list.
- One request at a time to a box, on a connection of its own, with a limit of 1.4 s: `/s` four times a second, twice for a firmware that names a
  `label`, `/d` once a second. That is 5 requests a second for each SoundGrid box, 3 for the other. Reading takes nothing from LV1. Only
  `reserve` starts again at each reading; the program does not show it.
- Nothing is asked while the live side is not visible.
- **Finding.** Every 10 s, every 30 s once a box is there, 16 at a time: the addresses that the user typed in; the two fixed addresses of the
  box and those of boxes seen before, if the computer is in their networks now; and every address of the networks on a cable with up to 254 of them. Wi-Fi and VPN only when the user chooses them in the menu, until
  the program ends. A larger network, such as 169.254.x.y without DHCP, is not searched: there the user adds the address.
- **Whoever answers may be anybody.** An answer has a limit in size and time, every value a type and a range, and only a page with the shape of
  the interface is a stagebox. Its identity is the MAC address in `/d`.
- What a box does not say is a dash. The interface names no version, so the page claims none.

The page knows no protocol: it shows the `LiveBox` of its sources. How a second protocol is added is in `live/source.py`.

## A new box or firmware

[docs/add-a-box-or-firmware.md](../docs/add-a-box-or-firmware.md). A firmware needs a manifest, no code.
