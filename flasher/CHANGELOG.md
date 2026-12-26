# Changelog of ATSB Flasher

## 0.13.0, 2026-12-26

- **New: the Behringer S32 with the Lattice FPGA, simulated only.** The program recognises it in update mode and writes the original firmware from the official S32 update 3.1, level Test. **It has never written a real S32.** The type with the
  Xilinx FPGA is named and refused, the Midas DL32 is not touched.
- **Three firmwares for the S32, level Test**: SoundGrid and AoIP in one box 0.3.2, SoundGrid 0.2.0, AoIP 0.3.2. The (i) of the first says how to change between the two. Each is [one image file](../boxes/behringer-s32/docs/usb-image.md) that is checked strictly before anything is sent.
- A damaged official update is refused with a message. Before, some kinds of damage were only noted in the log.
- **Every Test version says before the write what is not known**: not proven on this model, whether the way back to the original was ever tried, and that flashing is at your own risk.
- **Our S32 files hold no key and no program of Behringer.** The box takes a program only in a form that needs something out of the official update, so the program asks once for that file, the same one that brings the original back, and makes that form on the computer of the user: [how](../boxes/behringer-s32/docs/usb-image.md#no-key-and-no-program-of-the-manufacturer-in-our-files).
- After a write that broke off, the S32 page says to write again before the box is used, because it may start with a part of the firmware.
- A box that reports no serial number is remembered only until it is unplugged, so it never shows what happened to another one.
- A box can be known by its USB identifiers alone, if what it calls itself is not known.
- **Help > Original firmware**: which revision a box is, where to download the original firmware, and how to write it back.
- **Rev A and Rev B stand at the top right.** That of the connected box is on, the other one is grey. Without a box, each can be looked at. Only the firmwares for that revision are listed.

## 0.12.1, 2026-12-26

- **Updates over the network.** At its start the program looks for a newer version and for new firmware in the project on GitHub, and downloads both when asked. On a Mac one click, **Update and restart**, puts the new program in the place of the old one and opens it; it is tried first, and if it does not work the old one stays. Started from the downloads, it offers to move to Applications, where this works. Only files that are signed with the
  key of the project are used, whatever the server sends. **A newer ATSB Flasher has to be installed first**: an older one still writes the original firmware and completes a write that broke off, but no other firmware. Without the internet it works as before. It never checks or downloads during a write.
- **The newest proven version is shown first**, no longer the newest of all: a Test version is written only by somebody who chose it from the list. The command line does the same.
- **New: SoundGrid 1.5.0 for the SD16 and SD8**, level Test: at 88.2 and 96 kHz a recorder beside LV1 gets the channels that still fit on the line. SoundGrid 1.4.0 stays the first choice of the SD16.
- **New: AoIP 0.3.2 for the SD16 and SD8**, level Test: outputs no longer cut in and out after a patch was changed, if the sender refuses to change a running stream.
- An Intel version of the program for the Mac, not tried on a real Intel Mac yet.

## 0.12.0, 2026-12-26

- **Prepared: updates over the network.** The program can check for a newer version and for new firmware, and download both, from one signed
  [update list](../docs/updates.md). New firmware appears in the version list; the shown version stays. It never checks or downloads during a write. The new program is downloaded
  and shown, not installed. Also as the command `updates`. **There is no server yet**: without an address the program contacts nobody and shows nothing of this.
- A version is written in one way only: numbers and dots, without leading zeros. An added firmware file with another spelling, such as 1.01, is refused.
- **Several boxes in update mode stand side by side**, each with its front and its serial number: a click chooses one, and its number
  stays at the top right. Two of one model are no
  longer shown as that model before one is chosen.
- **A firmware file can be dropped on the window**, on any page and never while a write runs. It is taken as with File > Add firmware.
- On a Mac the menu ends with **This Mac**: it shows which version of ATSB VSC, the virtual sound card, is installed, and installs or updates it with the Installer of macOS. In development.
- **Easier to write a Test firmware**: no more ticks. The page says what to watch out for, and one press confirms it. The button works after a second, so that a
  double click on “Check” cannot write.
- The menu at the top lists every known model. Those without a firmware (S16, S32, DL8, DL16, DL32) are marked **Not supported**.
- The bar of a write also says how long it still takes.
- The line of a firmware says **last written** when this program wrote it last to the box.
- **The firmware is matched when a box is connected**: its page opens and one that fits its model, revision and controller is chosen. The **(i)** of a
  firmware names the revision and FPGA it is made for. Without a box, everything can be viewed.
- **New for the SD8: ATSB for SoundGrid 1.4.0**, the first choice there, not yet run on a real SD8. OpenStagebox 1.1.1 is called **SoundGrid 48 kHz**. Its authors stand under About.
- **New for the SD16: AoIP 0.3.1**, level Test: port B is the secondary network. AoIP 0.2.0 stays in the list as the way back.
- **The fronts look more like the real boxes**: round sockets with their screws, shaded metal, knobs and displays. The SD16 is drawn after a real unit: black, with the grey plate of its ULTRANET sockets; the SD8 and DL8 follow it. The rows of sockets of these four stand where they are on a DL16 and a DL32.
- **New for the SD8: ATSB for AoIP 0.3.1**, compatible with Dante, two networks. Not yet run on a real SD8.
- A box that fell silent on the live side is drawn faintly.
- Live: the highest segment of a meter stays for a moment. All boxes together are as large as the window allows. The answer to a wrong
  address stays for eight seconds; it was gone after a tenth of a second, and beside several boxes it was never seen.
- Supported boxes uses the marks and words of the first page. The user guide is set for reading. The map of the blocks stands only
  beside the log. Every page has its title at the same height.
- The line below the mouse is lighter, the field of a switch glides to its place (not if the system asks for less movement), and on the
  Mac the title bar is part of the page.
- The window opens as large as it was left.
- **All texts revised** for one consistent, professional style. The disclaimer was reworded too, so its acceptance is requested once more.
- Names of people appear only under About: the developer, and everybody whose work is in the included firmware.
- The tests run in parallel: half a minute instead of the 35 minutes they took in the build of 0.11.0.

## 0.11.0, 2026-12-25

- First release as a program: for macOS 14.4 or newer on Apple silicon, signed with a Developer ID and notarized.
- **Simpler window.** One box: its name is a menu, its front the main thing, below it the firmwares as one table, one line and one button.
  Everything that is not needed at every look is behind an **(i)**. The list at the left, the tabs and the log on the first page are gone; the
  log and the details are in the menu Tools, all known boxes under Help.
- Without a box in update mode the button is grey. The program waits for a box only after a write that broke off, or if the box went at the
  press.
- **Every version is inside the program**: SoundGrid 1.2.0, 1.3.0 and 1.4.0 and AoIP 0.2.0 for the SD16, OpenStagebox 1.1.1 for the SD8. The
  official update of Behringer is not: the user selects it. A file that was added before and is inside now is shown once.
- **Live**: all running boxes of the network at once, or one large, with levels, gain and 48 V. It reads the web interface of the boxes, so it
  needs no rights, no libpcap and no Npcap, and works next to LV1 on any computer. It needs SoundGrid 1.2.0 or newer, or AoIP, and an IP
  address in the network of the box; the live status over SoundGrid frames, which did without both, is gone.
- The front of the SD16 is drawn after a real unit: the network sockets for ULTRANET at the left, AES50 and USB are at the back.
- Every known box has a drawing of its front: SD8, S16, S32, DL8, DL16 and DL32 are new. Help > Supported boxes shows them.
- A result stays on the page when another page is opened.
- A known fault of the chosen version stands beside the button, for SoundGrid 1.2.0 and 1.3.0 the rare loud click. The line comes from the
  manifest (`fault`).
- A result ends when another box is connected, so that it never stands beside the wrong one.
- The arrow keys choose a firmware, no longer the number keys.
- A manifest can bring a short name and a few facts for the table: `short`, `facts`. A box can bring its two short lines: `connect_line`,
  `done_line`.

## 0.10.0, not released

Continues OpenStagebox Manager 0.9.0; local firmware packages made for it still load.

- **New window.** The boxes at the left, with their level; the page of one box with the drawing of its front, tabs for firmware, live
  status and details; one table of firmwares and one button that names what it does. Light and dark after the system. The page with one
  card per firmware is gone.
- **Risk and liability**: a text to accept before the first write, asked again when it changes; on the command line `--accept-terms`. Nothing is
  written without it.
- The drawing of a box is data, `boxes/<box>/front.json`. The live status shows the levels at its sockets.
- Names of any length: a long one is shortened in the middle, and two that would still read the same are shown in full. Words from a package
  or a box are always plain text.
- The connected box is a part of what a press of the button means: if it changes before the release, nothing is written.
- Details: the blocks of the last write as a map. The last events stand below the firmwares.
- New name, own data folder (`ATSB`, portable: `ATSB-Data`), own command `atsb`. The lock against two writes at once is
  shared with OpenStagebox Manager.
- **For any box.** The program has no line for a certain model any more. Every box gets its own cards, steps and words from
  `boxes/<box>/box.json`; another USB protocol is one file and one name in a list. The page with two large buttons is gone.
- **Levels of support**: Proven, Simulated, Known only. One click writes only what is proven on the connected model, revision and
  controller version. Everything else goes through a checks page with a third statement to tick; the command line lists it too. A
  package cannot call itself proven.
- New pages: **All boxes**, and **Add firmware…** for packages, known images, own images and official updates.
- Several stageboxes: the first page lists them and the user picks one. Without a stagebox, the model can be chosen.
- Refused: a unit that two box definitions claim, a package with the id of a known firmware, an image that its manifest gives to another box
  than the known one, and with the USB protocol of the SD8 and SD16 every board on which it was not measured.
- Command line: `--yes` no longer accepts a firmware that is not proven, or an older one: `--accept-unproven`, `--accept-downgrade`. Without
  `--package`, a package from elsewhere never takes the place of the known firmware. New: `add-firmware`.
- The card says "Last written here": what is in the stagebox cannot be read. No scan while another program writes.
- New icon.
- An identical build of a known firmware is recognised although the header of its file differs.
- Command line: `install-firmware --package <id>`; `make-package` no longer needs `--controller`.
- The explanation of the port LEDs on the result page is gone: it was only right for one firmware.
- The level Simulated is explained as "not proven on a real unit": it also covers a firmware that had only a first short run.
- Box definitions and manifests are checked strictly: a misspelt field stops the program instead of being ignored.
- No firmware image inside. The program knows firmware by its manifest, and the user selects the file. The SD8 therefore gets
  the page with one card per firmware, like the SD16.
- Removed: installation of the Waves LV1 driver for the SD8, with its backups, and the picture of the SD8.
- Box definitions and manifests come from `boxes/` of the repository.
- About shows the authors, the licence and the Required Notice lines; the licence is packed with the program.

Before the change of name, in the copy of the Manager that ATSB started from:

- One page with one card per firmware for the SD16, one click to write, several versions of each, local packages.
- Live status of a running SD16 over SoundGrid, read only.
- The SD16, revision A, is recognised, and its original firmware can be written.
