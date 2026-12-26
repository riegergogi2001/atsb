# ATSB Flasher: user guide

ATSB Flasher installs firmware on supported digital stageboxes over USB and restores the original firmware. It is part
of ATSB, All The Stage Boxes. Supported today: the Behringer SD16 and SD8, hardware revision A. New, and simulated only: the [Behringer S32](#behringer-s32).

> This is version 0.13.0, in development. See [validation](validation.md) for what has been tested on real hardware. Test your own system thoroughly
> before relying on it.

ATSB is an independent project for noncommercial use. It is not affiliated with Behringer, Music Tribe or Waves Audio.
Installing alternative firmware may void the warranty of the stagebox. ATSB is based on OpenStagebox.

## What you need

- A Behringer SD16 or SD8, hardware revision A, or an S32 with the Lattice FPGA. ATSB Flasher verifies this and rejects anything else.
- A USB cable between the stagebox and the computer.
- No firmware files: every ATSB version is included in the release. Builds without images ask for the file.
- An isolated network for SoundGrid, with a switch that accepts 100 Mb/s devices.
- To restore the original firmware: the official Behringer update for your model, SD8/SD16 or S32, version 3.1. Download it from Behringer
  **before** you start. It is the property of Behringer and therefore not included.

No installation is required: copy the program to any location and open it. It works without the internet: only
[updates](#updates) use it, from the project on GitHub. Verify every download
against `SHA256SUMS`: from 0.12.0 on, the Mac version carries no signature of an Apple developer, so macOS cannot tell who made it.

### First start on a Mac

macOS blocks a program without that signature once, and again after an update:

1. Open it. macOS says that it could not check it. Click **Done**, not the button that moves it to the Trash.
2. Open **System Settings > Privacy & Security** and scroll down to **Security**.
3. Click **Open Anyway** beside the name of the program and enter the password of the Mac.

Do this only for a file from the release page of ATSB whose SHA-256 is right. A Mac managed by a company may not allow it.

## Before any firmware change

1. Mute and switch off amplifiers and powered speakers.
2. Switch off 48 V and unplug all microphones and sources.
3. Use a reliable power source, and a laptop with its charger connected.

## Connect the stagebox

1. Switch the stagebox off.
2. Connect its USB port to the computer.
3. Switch it on **with the cable connected**. The LED of port A lights red. This is its
   update mode: it carries no audio and no network.

These steps apply to the SD16 and the SD8. The **(i)** at the bottom left shows the steps for the selected model.

The stagebox is detected automatically: its name appears at the top, **Connected** at the right. In normal use, always power it on **without** USB.

The name at the top is a menu with the connected stageboxes, their serial numbers and all known models. For a model marked
**Not supported**, the page shows its front only: no firmware is available yet, and nothing can be written.

On a Mac, the last line of the menu is **This Mac**: the place for [ATSB VSC](../../mac-aoip/README.md), a virtual sound card on the audio network. It is in development.
**Install…** opens its package in the Installer of macOS, which asks for the password of the Mac. **All sound of the Mac stops for a moment**, so close programs that play or
record first. The package has no signature of an Apple developer either; if macOS refuses to open it, allow it [in the same way](#first-start-on-a-mac). To remove it, open
**Remove ATSB VSC** in the folder `/Library/Application Support/ATSB AoIP`. The page shows the installed version, and the button says **Update…** if this program holds a newer one.

- **Several stageboxes in update mode** are shown side by side with their serial numbers. Click the one to work on; nothing can be written before
  that. The serial number of the selected stagebox is shown at the top right.
- **None connected**: every model and every firmware can be viewed. As soon as a matching stagebox is connected, its page opens, a firmware that
  fits its model, revision and FPGA is selected, and the button is enabled.
- **Help > Supported stageboxes** lists every known stagebox with the level of each firmware.

An **(i)** provides details on the item beside it. Click it or hover over it.

## Before the first write

The disclaimer is shown on first start. Writing is disabled until it has been accepted. Acceptance is requested again when the text
changes. It remains available under **Help > Shortcuts and disclaimer**.

## Write a firmware

Each firmware has one row, including the original firmware. Clicking a row only selects it. The button at the
bottom right shows the action for the selected version:

| Button | When | What it does |
|---|---|---|
| **Write** … (amber) | the firmware is **Proven**: exactly this file was written to a real unit of this model, revision and controller version, and ran there | one click writes it |
| **Check** …**…** | it is a **Test**: not proven, or from an unverified source, such as a custom build | opens a page with what to watch out for and the write button, which works after a second |
| **Select file…** | its file is not on this computer | selects the file. Nothing is written |

Proven is not a statement of suitability for live events. The (i) of the row shows the details.

**Last written** beside a firmware and in its (i) is the version this program last wrote to the stagebox. It cannot be read over USB, so what another computer or
another program, such as OpenStagebox Manager, wrote since is not known.

To write a proven firmware or the original one:

1. **Unplug all XLRs.** The page reminds you, and says beside the button what else to know before the click: a known fault of this version,
   that it is older than the last one, or that the controller is updated too.
2. Connect the stagebox in update mode, see above. Before that the button is grey.
3. Choose the firmware and click the amber button. One click writes it: there is no second question.
4. **Do not switch off** until **written** is shown, then follow the instructions. The remaining time is shown after two seconds. Disconnect USB before power cycling: with USB
   connected the stagebox starts in update mode.

With several versions of a firmware, its version is a list: click it to take another one. The newest **proven** one is shown first, or the newest if none is proven; Test versions are in the list. The button writes
exactly the version it names, also an older one than the last written: the page then says that it is older.

A package that you add appears within a few seconds, without a restart. **The line moves to a newer version by itself**, unless you took a
version from the list or the mouse is on the line or on the button. Read the version on the button before you click. Your choice from the
list is forgotten when you close the program.

**Original Behringer** also updates the controller when it has an older version. The page says so before the click.

If writing is interrupted, the page says that the version is incomplete. The update mode always remains available: click **Write again** and
bring the box into it. The program waits for it for 5 minutes; the click ends earlier with **Cancel**, on another page, when the window is
hidden or minimised, and when the computer sleeps.

### Keys

**Tab** goes from one control to the next; the ring shows where you are, and **Space** presses it. On the dot of the chosen line, the
arrow keys choose another one. **Return** never writes. **Esc** closes an (i), cancels a waiting click and goes back.

### Add a firmware file

**File > Add firmware…** takes a file, and so does the window when you drop one on it. It is checked and copied; nothing is written to a stagebox. You can select:

- **a package**: a `.json` file with its image in the same folder;
- **an image that ATSB Flasher knows**, such as the `.bit` file of SoundGrid for the SD8. It is recognised by its SHA-256;
- **an image that you built yourself**: the page then asks which stagebox it was made for, and for a name, a version and a purpose.
  **Be sure about the stagebox**: the SD8 and the SD16 have the same FPGA, so a wrong answer is not noticed and can damage it.
  Give it a version of its own, such as 1.4.0.1: a name and version that the program knows already is refused for other content;
- **the official update of the manufacturer**, once. ATSB Flasher checks it and keeps a copy.

**Select file…** does the same for the chosen firmware. A file that the program has inside is shown once, whatever it is called.

### Going back, and other models

- **Going back**: the official 3.1 file is the same for the SD8 and the SD16, and another one for the S32. On a real SD16 its owner did this after a
  SoundGrid firmware, and it works.
- An image for one model is never offered or accepted for the other.

**Tools > Details and log** shows the blocks of the last write in the order they were sent, the whole log, the identification, the known firmware and the data
folder.

## Behringer S32

> **ATSB Flasher has never written a real S32.** Everything about it was tested with a simulated one.

- Only **revision B** (Lattice FPGA). The page shows the revision; revision A (Xilinx FPGA) is named and refused. A Midas DL32 is another box and is not detected.
- Three firmwares: SoundGrid, AoIP, and **SoundGrid and AoIP** in one box. In the last one, holding **MUTE ALL** at power-on starts AoIP; otherwise SoundGrid starts. Do not switch off while it changes from
  one to the other. The **original** one is written from the official S32 update 3.1.
- **Our firmware needs that official file too.** The button says **Select file…** until you have chosen it once: `Behringer_S32_Firmware_3_1.zip`, as downloaded from Behringer. [Why](../../boxes/behringer-s32/docs/usb-image.md#no-key-and-no-program-of-the-manufacturer-in-our-files).
- **Before the first ATSB firmware, write the official update once and check that the box works.** It shows that ATSB Flasher can write this unit and that the unit works after a complete write of the original. It does not show the return from our firmware.
- **Unplug everything before a write**, and check that 48 V is off at every input before you connect sources again.
- It does not restart by itself. When **written** is shown, **disconnect USB, then switch it off and on**. After a write that broke off, **write it again before you use the box**: without USB it may start with a part of the firmware. ATSB Flasher does not write to the update mode, so this can be repeated.
- If your S32 reports no serial number on USB, the program remembers what it wrote only until you unplug it: it could not tell the next S32 from this one.

## After writing

The stagebox confirms every block it receives, but its memory cannot be read back over USB. The real check is that it
starts: unplug USB, switch it off and on, and follow what the page says. What the firmware does with the ports, the OUT
switch and the LEDs is in its own guide.

## Live

**Live** at the top shows the running SD16 boxes of your network: the level at every socket, gain and 48 V of the inputs, sample rate, clock,
port and lost packets. It is read only: nothing can be changed from here. The network is used only while this side is open.

1. Connect the computer by cable to the network of the box. It needs an IP address there, as for the
   [web page](../../boxes/behringer-sd16/soundgrid/docs/web-page.md) of the box.
2. Switch the box on **without** the USB cable, and click **Live**.

The highest segment of a meter stays lit for a moment. One box is shown large at once. Several stand side by side, as large as the window
allows; click one to see it large, and **All stageboxes** to go back. A box that falls silent
stays at its place as **lost** until it is back.

- The program searches the networks on a cable that have up to 254 addresses, and remembers the boxes it found. It asks
  for them again only in the network where it found them. In a larger one, such as
  `169.254.x.y` without a DHCP server, choose **Add address…** in the menu at the top once.
- Wi-Fi and VPN are searched only when you choose them in that menu, until you close the program.
- **Remove address** in the menu forgets a box. It is not looked for again until you start the program again or add its address.
- **Rename…** in the menu gives it a name on this computer. Nothing is written to the box.
- It needs SoundGrid 1.2.0 or newer, or AoIP. The SD8 is not shown there yet.
- **48 V** is what was asked for. The voltage is not measured.
- **Lost packets**: with SoundGrid the box counts them only while LV1 asks for them, so without LV1 there is a dash. What a box does not tell is
  always a dash.
- macOS asks once whether ATSB Flasher may look for devices in the local network: allow it.

Reading takes nothing away from LV1: its meters stay right.

The stagebox carries no audio during an update.

## 48 V and first sound

> **48 V can damage equipment that is not made for it**, such as some ribbon microphones, unbalanced sources and line
> outputs. It also makes a loud noise when it is switched on or off.

- **An LV1 session contains gains and 48 V. When you open it, LV1 sends them to the stagebox.** Check the 48 V buttons
  before you connect sources.
- Mute the channel, set 48 V, wait a few seconds, then open the channel.
- Never connect an output of the stagebox to an input that has 48 V.
- Closing LV1 or unplugging the network is not a safe way to remove 48 V. Switch it off in LV1 first.
- Start with low levels, and check every input and output you plan to use.

## Updates

ATSB Flasher checks for updates at every start, in the [project on GitHub](https://github.com/riegergogi2001/atsb/releases). Without the internet it works as before. If there are any, a line below the title names them; **Show** opens the page
**Updates**, **Later** hides the line until the next start. **When there is a newer ATSB Flasher, install it first**: the page opens by itself, and an older version no longer writes ATSB firmware, because in this
early stage every version mends something. It still writes the original firmware, and completes a write that broke off. **Help > Check for updates** checks at any time.

- **Download firmware** downloads all new firmware versions. They appear in the version list of their firmware. The version shown stays selected until you
  choose another or restart the program. Nothing is written to a stagebox.
- **Update and restart** beside ATSB Flasher does it all on a Mac: it downloads the new version, tries it, puts it in the place of this one and opens it. If it does not work on your computer, the present one stays.
  For this it has to be in **Applications**: started from somewhere else, it offers once to move there. **Move** copies it there and opens it again. Where it may not replace itself, and on Windows, the button is **Download**, then **Show in Finder** or **Show in Explorer**; close the program and open the new version.

Every file is verified before it is used. During a write nothing is checked or downloaded. No data about you or your computer is sent; GitHub
sees the network address of the connection.

## If something goes wrong

- **The stagebox is not found.** Switch it off, connect USB, then switch it on. Try another cable and a direct USB port.
- **Programming was interrupted.** The stagebox does not start, or an S32 perhaps with a part of the firmware: do not use it. Switch it off, then on with
  USB connected, and run the operation again.
- **It does not start after the update.** Check that the USB cable is unplugged. Then write the firmware again, or restore
  the original firmware.
- **The original firmware must be updated first.** Write the official 3.1 file: it updates the controller. Then
  install the firmware.
- **The firmware file is missing or was changed.** Use the button **Select file…** to select it again.
- **The stagebox is in use by another program.** Close other update tools. ATSB Flasher and OpenStagebox Manager never write
  at the same time.

Every error has a code and says whether anything was modified. To ask for help: **File > Save diagnostic report** (or **Details and log**). Nothing
is sent automatically. The report contains the stagebox serial, versions and paths, and the names, versions and SHA-256 of the firmware
packages you added, without your user name. Read it before you send it if one of them is private.

## Where your data is

`%LOCALAPPDATA%\ATSB` on Windows, `~/Library/Application Support/ATSB` on macOS: logs, added and downloaded firmware files, the copy of the official update and the history of each stagebox. To keep it next to the program, for example on a USB stick, create a folder named
`ATSB-Data` beside the executable.

## Command line

```sh
ATSB-Flasher status
ATSB-Flasher install-firmware --check-only
ATSB-Flasher add-firmware openstagebox-sd8-1.1.1.bit
ATSB-Flasher install-firmware --package openstagebox-sd8-1.1.1
ATSB-Flasher restore-factory SD8_SD16_update.zip
ATSB-Flasher updates --download
ATSB-Flasher make-package my-image.bit --name "My firmware" --version 0.1 --device behringer-sd16 --revision A \
    --controller 03.00 --purpose "For my mixer"
ATSB-Flasher install-firmware --package my-firmware-behringer-sd16-0.1
```

On macOS the program is `ATSB-Flasher.app/Contents/MacOS/ATSB-Flasher`. `status` lists the ids of the firmwares.
`add-firmware` takes a package, or an image that the program knows; `make-package` takes one that you built yourself. Without `--package`, the
newest proven version of the main firmware is written, the newest if none is proven, never one from elsewhere with the same name.

`updates` lists new versions, `--download` also downloads the firmware.

Nothing is written before the disclaimer is accepted: in the window, or with `--accept-terms <version>` for one run.
`terms` shows the text and its version.

Every write shows its statements and asks for a confirmation. `--yes` answers for the two of every write, the XLRs and the power. A firmware
that is not proven also needs `--accept-unproven`, an older version `--accept-downgrade`. `--check-only` never changes anything.
