# Adding a box or a firmware

First read [CONTRIBUTING.md](../CONTRIBUTING.md): what may come in, and under which licence.

Which FPGA and which USB numbers each known box has: [what the official updates say](original-updates.md).

| You add | You need |
|---|---|
| a firmware for a box that is here | a folder `boxes/<box>/<firmware>/`. No change of the program |
| a box that is updated with a protocol the program knows | `boxes/<box>/box.json`, a `README.md`, a row in [boxes/README.md](../boxes/README.md) |
| a box with another USB protocol | the same, one file in [`flasher/src/atsb/flashing/backends/`](../flasher/src/atsb/flashing/backends/sdx_hid.py), its name in `BACKENDS` beside it, and its simulated box in the tests |

[`flasher/tests/invented.py`](../flasher/tests/invented.py) is a complete example of the last row, for a box that does not exist:
definition, manifests, official update and backend. `test_another_box.py` shows that nothing else is needed.

A box that takes our own sources for the SD16 needs only a description and a board: [lineup](lineup.md).

Boxes that are not updated over USB are out of scope for now.

**Start from the [template](box-template/README.md)**, which passes the checks as it is:

```sh
cp -R docs/box-template/firmware boxes/behringer-sd16/my-firmware     # a firmware for a box that is here
cp -R docs/box-template boxes/maker-model && rm -r boxes/maker-model/firmware     # a box
make check                                                            # rules, links, authors
make test-flasher                                                     # definitions, manifests, tables
```

A new box also needs its row in [boxes/README.md](../boxes/README.md): without it `make test-flasher` stops at `test_table_of_the_boxes`. A box that is not enabled cannot have a manifest yet.
Then open a pull request; its form asks for what a reviewer needs. No hardware is needed to send one, only an honest word on what was not
tried.

## A firmware

1. **Folder.** `boxes/<box>/<firmware>/` with sources, tests, `README.md` and `CHANGELOG.md`; [the SoundGrid firmware of the
   SD16](../boxes/behringer-sd16/soundgrid/README.md) is the example. A firmware whose sources live elsewhere has only its
   manifest, like [that of the SD8](../boxes/behringer-sd8/openstagebox/1.1.1.json). Directly in this folder, only manifests may end in
   `.json`: the program reads every one there and does not start with a wrong one. In sub-folders any name is fine.
2. **Licence.** The README names the SPDX id, the authors and the origin of borrowed code. If the licence is not PolyForm
   Noncommercial 1.0.0, put a `LICENSE` file into the folder.
3. **Try it as a local package**: **Add firmware…** in ATSB Flasher, or `make-package` on the [command line](../flasher/README.md#firmwares-and-one-click).
4. **Manifest**, `<version>.json`, for the exact image that was tested. The image itself never goes into the repository.

| Field | Value |
|---|---|
| `kind` | `firmware` |
| `id`, `name`, `version` | unique id; name on the button, the same for all versions; numbers and dots |
| `purpose`, `note` | optional, for its row: one line on what it is for, one short limit |
| `level` | `proven` if exactly this payload ran on a real unit of every revision and controller version named here, else `simulated`: [levels](../boxes/README.md) |
| `device`, `revisions`, `controller_versions` | the box it was made for, for example `behringer-sd16`, `["A"]`, `["03.00"]`. This keeps the image away from other boxes: check it twice |
| `format`, `backend` | as in `box.json` of the box, or of its revision: `xilinx-bit`, `sdx-usb-hid` for the Xilinx FPGA, `lattice-bit`, `lattice-usb-hid` for the Lattice one. For the S32 with the Lattice FPGA `atsb-s32-image`, `s32-usb-hid`: [a script](../boxes/behringer-s32/docs/usb-image.md#bringing-a-firmware-into-the-program) makes the file and a draft of its manifest |
| `path` | file name of the image |
| `size`, `sha256` | of the exact file that was tested |
| `payload_sha256` | of what is sent, for a `.bit` without its header. ISE writes the build time into the header, so this lets somebody's own identical build count as this firmware |
| `authors`, `licence`, `source` | who made it, its SPDX id, where to get or build the image |
| `build` | `name`, `commit` and `date` of that file |
| `minimum_manager_version` | first version of ATSB Flasher that can write it, `0.10.0` |
| `short` | optional, only of a firmware of the program: its name in the table, where the box is already named, such as `AoIP` |
| `facts` | optional, up to six short names and values for the (i) of its row, in this order: `Sample rate`, `Redundancy`, `Live use` |
| `fault` | optional: a known fault that a newer version does not have, `{"text": "Rare loud click", "fixed_in": "1.4.0"}`. It stands beside the button that writes. The text has up to 24 letters |
| `limitations` | short sentences, for the checks page and the documents |
| `redistribution` | what somebody who passes the image on must add |
| `validation` | only what was really tried, with that exact file |

## A USB protocol

Only when no protocol in [`backends/`](../flasher/src/atsb/flashing/backends/sdx_hid.py) speaks to the box.

1. Write one file there with a class that has what `FlashBackend` in [`base.py`](../flasher/src/atsb/flashing/base.py) asks for:

   | Member | Does |
   |---|---|
   | `id`, `image_format`, `image_suffix` | the names that `box.json` and the manifests use, and the suffix of the image file |
   | `needs_official` | `False`, or `True` if a firmware can be written only with the official update on this computer, as for the S32 with the Lattice FPGA |
   | `larger_than_proven(device, image)` | is it larger than any image known to be right on this type of box? The program asks this before every write, and warns |
   | `scan()` | lists the connected boxes, only those with the USB identifiers it was given |
   | `payload(data)` | what is sent of a file, without a header; refuses what is no image |
   | `validate(device, image)` | refuses a wrong image before anything is sent |
   | `program(device, image, progress)` | writes it and reports blocks and retries. To return means that everything is written: if the box can be read back and differs, raise `ManagerError("VERIFY_FAILED")`. `read_back=False` in the report only says that the box cannot be read back |

2. Add the class to `BACKENDS` in [`backends/__init__.py`](../flasher/src/atsb/flashing/backends/__init__.py).
3. Write a simulated box for the tests, with its errors: a refused block, an unplugged cable, a second box.
4. Say where the protocol comes from: measured, or from which project under which licence. A GPL backend cannot be part of this
   program: [which licence fits where](../LICENSES/README.md#which-licence-fits-where). No keys and no signatures of a manufacturer.

Call `image.require_target(device)` in `validate`: it is what keeps an image away from the wrong model.

## A box

### 1. Establish the hardware facts

Do this before writing any gateware. Record each answer with its label: **Verified**, **External**, **Inferred** or
**Unknown**.

| Question | Why it matters |
|---|---|
| Exact board revision and FPGA part | an image is valid for one FPGA only; revisions may share a product name |
| Recovery path | the original state must be restorable after a bad image, **proven on a real unit before any new image** |
| Programming method, image format and size limits | large images may expose behaviour that small ones hide |
| FPGA pinout, with the direction of every ball | a wrong output can damage the board |
| Lines that are dangerous when floating | 48 V, relays, mute, converter reset |
| Clocks: oscillators, PLL, Ethernet reference clock | decides whether a network clock can be followed |
| Converter format and channel order | confirmed with a signal, channel by channel |
| Path of gain and 48 V | original controller, shift chain or bus |
| What the original controller checks at start-up | it may reject an unknown image |
| Ethernet speed | the channel count must fit; 100 Mb/s was enough for 8 x 8 |

Useful methods: continuity checks with power off, JTAG boundary-scan sampling while the original image runs, recording
bus traffic, and reading component datasheets. Disconnect converter and preamplifier boards before any test that
releases the FPGA outputs.

Do not add manufacturer firmware, service documents, schematics or flash dumps to the repository: see [what is refused](../CONTRIBUTING.md#refused).

### 2. Bring up the target in small steps

1. A passive image with no active output, then the return to the original image.
2. Clocks, Ethernet link and status over JTAG.
3. The dialogue with the original controller, if it is kept.
4. The network control plane, without audio.
5. The audio clock, as master and then as slave.
6. Converters, with the preamplifiers disabled in logic.
7. Gain, then 48 V on one channel with nothing connected.

Each step needs a simulation test first and a recorded hardware result afterwards.

### 3. Add the definition, disabled

Create `boxes/<maker>-<model>/box.json` with `"enabled": false` and `"supported": false` for every revision. A disabled entry
lets the program name the box and refuse it, which is safer than not recognising it: the SD16, for example, shares its USB
identifiers and its FPGA with the SD8.

| Field | Content |
|---|---|
| `id`, `manufacturer`, `model` | the name of the folder, and the display names |
| `enabled` | `false` until the box is validated |
| `backend`, `usb_vid`, `product_pattern` | programming interface and exact match; `null` when unknown. In an enabled box, `null` as pattern means that its USB identifiers alone tell the model, as for the S32. The pattern has the groups `major` and `minor` if the product name contains the version of the original controller firmware |
| `controller_versions` | original controller versions known to work; `null` when the box does not tell its version |
| `revisions[]` | per revision: `id`, `name`, `supported`, `usb_pid`; optional `backend` (if it is not that of the box), `fpga`, `fpga_idcode`, `max_pages` (largest image known to be right: proven, the size of the original, or that of one that ran on a real unit and from which the original came back), `untested_pages` (larger images up to this size may be written, after the user has read that this is not tested and that the original may not come back), `note` |
| `revisions[].original` | only if the way back was tried: `update` (file in `boxes/originals/`), `level`, `validation`; optional `caution`, `note`, `startup_checks`, and `after_atsb`: `true` only if somebody has put it back on a real unit after a firmware of ours, else the program warns before every firmware, also a proven one |
| `firmware_choices` | optional: firmwares with a row of their own even without a package, `[{"name", "purpose"}]`, main one first |
| `update_mode` | the steps into the USB update mode, at most four |
| `after_write` | what to do or to know when everything is written |
| `recovery` | optional: one sentence on why an interrupted write can be repeated |
| `interrupted` | optional: said after an interrupted write in place of `recovery` and “will not start normally”, for a box of which that is not certain |
| `startup_checks` | what the user checks after an installation |
| `limitations` | short sentences |
| `live_status` | `true` only if its firmware has the [web interface](../boxes/behringer-sd16/soundgrid/docs/http-api.md) that the live side reads |
| `connect_line`, `done_line` | optional, up to 48 letters: the update mode and what comes after a write, as the one line beside the button |

Every word the program shows about a box comes from this file. An unknown or misspelt field stops the program:
`flasher/src/atsb/devices/schema.py`.

Leave unknown values `null` or the list empty. Never fill them with a guess.

**Optional: a drawing of the front**, `boxes/<box>/front.json`. Without it the box is a plain outline with its name. Draw it yourself, from a unit, a photo
or a product picture: you may measure on it where things are, and the `note` of the file says so. Never put the picture itself, a logo or the lettering of a manufacturer into it. `width` and `height` give the units, `parts` holds:

| `kind` | `at` | More |
|---|---|---|
| `case`, `panel` | x, y, width, height | the housing and the front plate. `round`; `tone`: black, grey, blue, or light for a plate with dark words (their `tone`: black) |
| `grille`, `label` | x, y, width, height | a field of round holes, a strip to write on. `round`; of a grille: how far its corners are cut off |
| `rect`, `display` | x, y, width, height | an outline, a dark window. `round`; `tone`: cream for an outline, blue for a lit display |
| `handle` | x, y, height | `align`: left or right, its side of the box; `tone`: black |
| `hole` | x, y of the middle | of a rack ear |
| `socket` | x, y of the middle | `male`: an output; `latch`: an input for XLR only; `bare`: round, held by two screws, without a square plate; `pin_up`: an output with its single pin above the other two; `text`: before its number; `size`: its width, 32 without it; `channel`: `in` or `out`, for its level on the live side, only at the usual size |
| `network`, `usb`, `jack` | x, y of the middle | sockets without a number. `turned`: a network socket on its side |
| `button`, `knob` | x, y of the middle | `tone` of a button: red; `size` of a knob |
| `lamp`, `power` | x, y of the middle | a lamp and the sign of the power lamp. `size` of a lamp |
| `text` | x, y of the base line | `text`, `size`, `bold`, `turned`, `align`: left, right or center; `tone`: black or cream |

`lit`: `power`, for a lamp that lights up while the box is connected. `repeat`: `{"count", "step": [x, y], "first"}` draws
a part several times; sockets are numbered from `first`. The program refuses a drawing with an unknown field, a
front that is not 1.5 to 20 times as wide as high, a part outside of it, more than 500 parts, a text longer than 60 letters or a `size` outside
2 to 60.

An official update is described once in `boxes/originals/<id>.json`, for every box that uses it: `name` and `purpose` for its row,
`manufacturer`, `title` (what the user looks for on its website), `files` (suffixes), `payloads` and `releases` with the SHA-256 of
every payload. A payload with a `symbol` is found by the symbol table of a Windows updater; without one, the file itself is the payload.

### 4. Enable it

Set `supported` and `enabled` only when all of the following were done on a real unit of that revision:

- programming, interruption and repetition of the programming, return to the original image;
- audio on every input and output, at every announced rate;
- gain over the whole range and 48 V on every channel;
- clock master and slave, and changes between the two;
- a run of several hours without errors.

Then add what a unit calls itself on USB to `PRODUCTS` in [`test_boxes.py`](../flasher/tests/test_boxes.py). The test checks that no
other definition matches it: a unit that two definitions claim is refused. Each backend writes only the boards that it names itself, by USB vendor and product; a box that is
missing there ends as `UNSUPPORTED_DEVICE`, whatever its `box.json` says:

- Xilinx: `MEASURED`, the boards whose memory was measured, and `FROM_THE_UPDATERS`, those known from their official updater, in [`sdx_hid.py`](../flasher/src/atsb/flashing/backends/sdx_hid.py);
- Lattice: `BOARDS` in [`lattice_hid.py`](../flasher/src/atsb/flashing/backends/lattice_hid.py), which also says for each whether the length goes in front of its image (`length_in_front`);
- the S32 with the Lattice FPGA: only that type.

A protocol with the same blocks shares
their transport, [`hid_blocks.py`](../flasher/src/atsb/flashing/backends/hid_blocks.py).

A box may be enabled earlier so that its original firmware can be written, as long as no manifest offers an untested image as
tested.

State what was tested, with which host version, in the validation document of the firmware.

## Sharing code

Start by copying what you need from another box of a fitting licence, with its notices. Do **not** create shared modules in
advance: move a file to a shared place when two working firmwares use it unchanged, and only with tests for both.
