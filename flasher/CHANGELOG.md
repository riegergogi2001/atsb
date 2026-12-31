# Changelog of ATSB Flasher

## 0.14.5, 2026-12-31

- **Live draws every box as its own model.** An SD8 was shown with the front of an SD16 and 16 inputs ([issue 10](https://github.com/riegergogi2001/atsb/issues/10)). Only the drawing was wrong: Live reads and never changes a box. A box with AoIP that you renamed no longer says its model; it is drawn by its number of inputs.
- The firmware inside is the same as in 0.14.4.

## 0.14.4, 2026-12-31

- **CAUTION: gain and 48 V are unlocked on every box.** They were locked off, or never asked for, on the Behringer SD8 and SD16 of revision B, the S16, and the Midas DL8 and DL16. **ATSB for SoundGrid 1.7.2 and ATSB for AoIP 0.3.6** have them, simulated only. Measure before you connect anything: [three steps](../boxes/behringer-sd16/soundgrid/CHANGELOG.md).
- **Midas DL32 of revision B: the converters get their clock from our FPGA image.** A real one had no clock and no sound with AoIP 0.3.5 ([issue 8](https://github.com/riegergogi2001/atsb/issues/8)). Do not use 0.3.5 or 1.7.1 on it any more. An owner has sound with the same change in a build of their own; ours is simulated only.
- Revision A of the SD8, SD16, S32 and DL32, and the S32 of revision B, have the same firmware as before.

## 0.14.3, 2026-12-30

- **Eleven touring boxes of Midas are shown as Planned**, each with a drawing of its blue front: DL151 to DL155, DL231, DL251, DL252, DL351, DL431 and DL451. There is no firmware for them and no date, and nothing can be written to them: [plan](../docs/midas-touring-plan.md).
- A model without a firmware is marked **Planned** now, not "Not supported". That word stays for a revision without a firmware.
- The firmware inside is the same as in 0.14.2.

## 0.14.2, 2026-12-29

- **Every box of revision B but the S32 (Behringer SD8, SD16 and S16, Midas DL8, DL16 and DL32) gets ATSB for SoundGrid 1.7.1 and ATSB for AoIP 0.3.5, simulated only.** They take the place of 1.7.0 and 0.3.4, with which two real SD8 showed faults of ours: no link at port A, so no IP address and no
  web page, and inputs 1 to 8 at 9 to 16. Do not use those on revision B any more ([issue 7](https://github.com/riegergogi2001/atsb/issues/7)). Nobody has run the new ones on a real box yet: [what is new](../boxes/behringer-sd16/soundgrid/CHANGELOG.md), [test list](../boxes/behringer-sd8/docs/test-list-rev-b.md).
  Gain and 48 V are meant to be locked off on SD8, SD16 and DL8, not measured with these versions: measure before you connect anything.
- SD8 of revision B: the program says that two owners have written the original firmware to a real one, one after a firmware of ours and one after their own build, and that it works.
- Revision A of all boxes and the S32 of revision B have the same firmware as before.

## 0.14.1, 2026-12-29

- S32 with the Lattice FPGA: each write of ATSB for AoIP 0.4.0 puts a number of its own into its controller program, so that it forgets the settings of before with every write, also with that of the same file:
  [how](../boxes/behringer-s32/docs/usb-image.md). SoundGrid and the original go out as they are in their files, and all files and their SHA-256 stay as they are. Tested with a simulated S32 only. AoIP 0.4.0 asks for this version.

## 0.14.0, 2026-12-29

- **SAFETY, SoundGrid: an output can jump to full level at the moment of a patch in LV1, with every ATSB for SoundGrid before 1.7.0.** It was seen on a real Midas DL32 with 1.6.1. The likely cause was found and is closed in **ATSB for SoundGrid 1.7.0**: shown in the simulation, not on a box.
  So with 1.7.0 too: no loudspeakers and no earphones when you patch for the first time, and watch a meter. SoundGrid 1.4.0 of the SD16 stays inside because it has run on a real one, now with this warning beside its button. SoundGrid 1.5.0 is out.
- **ATSB for AoIP 0.3.4**: ends faults that begin after 24.86 days without a break, and hears port B while port A is flooded: [changelog](../boxes/behringer-sd16/aoip/CHANGELOG.md). AoIP 0.3.2 of the SD16, which has run on a real one, stays beside it; that of the SD8 is out.
- **New boxes, level Test, simulated only:** Behringer SD8 and SD16 revision B, S32 revision A, S16, and Midas DL8, DL16 and DL32, the DL16 and DL32 in both revisions. They get ATSB for SoundGrid 1.7.0 and ATSB for AoIP 0.3.4, up to 48 kHz, and their original firmware
  from the official update 3.1. The original goes to the box in the blocks that its official updater sends, ours in the same form: [how that is known](../docs/original-updates.md). None of them starts by itself after a write. **Which images are inside: [table](../boxes/README.md).** One that was not ready comes later as an update.
- **One real one of these was written, an older Midas DL32 (Xilinx):** an earlier version, SoundGrid 1.6.2, ran on it with LV1 at 48 kHz, inputs, outputs, gain and 48 V in order. **The original firmware came back after it**, written by its owner with ATSB Flasher. So a DL32 of that type no longer gets the warning
  that nobody has gone back, but for files larger than that one. What is inside now has not been on it.
- **Behringer S32 with the Lattice FPGA: SoundGrid 0.2.2 and AoIP 0.3.4, made for both kinds of this box.** With the versions of 0.13.0 and 0.13.1 one kind stays dark, or silent at the outputs. Simulated only, not on an S32 of either kind yet. The findings and changes come from Eq-Libre
  ([issue 3](https://github.com/riegergogi2001/atsb/issues/3)), with thanks: [what is known](../boxes/behringer-s32/README.md#two-kinds-of-the-new-revision).
- **The S32 version with SoundGrid and AoIP in one box is gone.** It was in 0.13.0 and 0.13.1. A part of it lies behind 116 KB of a flash whose size on the second kind is not known, and nothing tells the kinds apart before the write. **Do not write it with an older version either**: [why](../boxes/behringer-s32/README.md#why-the-combined-version-is-gone).
- **An image larger than the original firmware of its box says so before the write**: not tested, and you may not be able to go back. Command line: `--accept-larger`. The size that may be written is in `box.json`, `untested_pages`.
- **SoundGrid for all boxes: the outputs wait as long as LV1 asks for**, so that boxes play together.
- **ATSB VSC 0.3.0** for the Mac: quitting it now takes it off the network, and it no longer comes back by itself after a restart, unless you choose **Stay On without This App**. Its service `atsb-aoip` still waits in the background, off the network ([issue 5](https://github.com/riegergogi2001/atsb/issues/5)). [What on and off do](../mac-aoip/README.md#on-off-and-gone).
- **ATSB VSC, faults solved** (tested in software only): where it may lead the clock it no longer comes onto a network with a time of its own, which could interrupt every device there; if nobody else leads, its time goes on after Off and On without a step. With more than 16 multicast flows no two share an address any more.
  A Mac that is very busy is no longer taken for one that has slept, which cost 5 s of sound. Senders are searched for as soon as it is on the network, and not asked any more for a copy over a network B that was given up. A sample rate chosen while the channels change is kept.
  Other programs can no longer take all connections of its service, so that Off always gets through.
- A Lattice image that names another box in its head is refused, whatever its package says. Images for the Xilinx boxes carry no name.
- **SD8 and SD16 revision B and DL8: gain and 48 V are meant to be locked off, which was never measured.** Measure before you connect anything.
- The disclaimer has a paragraph on power over the network cable: **no PoE on the network sockets**, above all no passive PoE.
- After a write that broke off, an SD8 or SD16 says too why it must not be used before it is written again.
- Two types of a box can each have a file of the same firmware version. Before, one of them hid the other.
- After a write, an SD8 or SD16 gets start-up steps that hold for every firmware. Until now those of OpenStagebox were shown after ours too.
- **What to check at the start of the box stands on the page after every write**, such as whether 48 V is off. Before, it was only behind the (i).
- **What a firmware wants to be read first stands in its (i) and on the page of checks**, for example a level spike that was heard with it. Before, neither showed it.
- An original firmware is refused as a package of your own also with a few bytes in front of it or behind it, or with a manifest written by hand: it could go to another box with the same FPGA. Four images of ours for the older S32 and DL32 that were withdrawn are refused with the reason.
- An update list no longer offers a version that is older than the one inside.
- **A write that has begun is ended only by the stagebox itself.** Before, the command line stopped in the middle of it when the reader of its output ended, as with `| head`, and with Ctrl+C or a closed terminal: the box then held half a
  firmware. The exit code is that of the write, also when nobody reads the output any more. Simulated, and not possible for a console window that is closed on Windows.
- **A full disk is said as what it is.** If a write cannot be noted before it begins, nothing is sent, and the page names the data folder. If its end cannot be noted, the result stays the true one. Before, both were "possibly incomplete".
- A file of records or settings that cannot be read at this moment is no longer taken for a damaged one, which lost the history of the stageboxes. One that holds something else than records, or a record with a field that is no text, is kept aside instead of blocking every start.
- **Keep data next to the application** copies everything or nothing. A copy that broke off was used from the next start on, without the rest of the data.
- A version taken from the list of one model is no longer taken for the firmware of the same name of another model.
- The move into Applications is not offered while another copy writes, because it would replace the program files of that copy, and no copy begins to write until the program that moves has ended. "Not now" opens the program also when it cannot be noted.
- Checks that end with an unexpected fault say so. Before, the page of checks stayed empty.
- Old logs: one that was written to within a day is kept, because its window may still be open, and one that Windows does not give up no longer stops the start.
- A cut-off image for a Xilinx box is refused with a message. Before, the page said nothing.
- **Help > Original firmware** has a button for each maker, Behringer and Midas.
- **Help > Original firmware** names every box and type that this version writes. The SD8 and SD16 revision B still stood there as "not yet".
- The owner of an SD8 revision B read its USB numbers and checked the official update: both are as this program has them. For that type there is a [test list](../boxes/behringer-sd8/docs/test-list-rev-b.md).

## 0.13.1, 2026-12-27

- **A Proven firmware also warns when the way back is not known**: on a box where nobody has reported yet that the original firmware came back after an ATSB firmware, it is no longer written with one click. The page of checks says it first. This is the case on the SD8, not on
  the SD16. Command line: `--accept-way-back`.
- **AoIP 0.3.1 and 0.3.2 on the SD16 are Proven**: a night of music with 0.3.1, patches changed while music played with 0.3.2. Sound at the inputs, gain and 48 V have not been reported yet. On the SD8 they stay Test versions.
- **Only the newest firmware of each kind is inside**, and beside it the newest proven one: SoundGrid 1.4.0 and 1.5.0 and AoIP 0.3.2 for the SD16, SoundGrid 1.5.0, AoIP 0.3.2 and OpenStagebox 1.1.1 for the SD8. Older ones were taken out.
- The way back takes the image of the connected type, when one official file holds two, and that file is selected only once for both.
- A box can have a USB protocol for each revision. No new box yet.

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
