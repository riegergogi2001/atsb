# Restoring the original firmware

For the Behringer SD8 and SD16; the [S32](#s32) has a section of its own. The USB update mode is stored in the original controller, and no firmware of this
repository writes to it, so you can always try to go back.

## What you need

- An SD8 or an SD16, hardware revision A. One official update serves both.
- The **official Behringer SD8/SD16 update, version 3.1**, downloaded by you from Behringer. Select the `.zip` or the
  `.exe` it contains.
- ATSB Flasher and a USB cable.

ATSB does not contain or distribute any Behringer firmware. ATSB Flasher knows only the SHA-256 of the official
content, and refuses a modified file or another version, including 3.0. It reads the update; it does not run it.

Before you start, switch off amplifiers and 48 V, and unplug all sources.

## USB update mode

1. Switch the stagebox off.
2. Connect USB to the computer.
3. Switch it on with the cable connected.

The stagebox stays in this mode until the next power cycle, with no audio and no network. If the cable is still connected at
the next start, it enters the update mode again. This is the most common reason for a stagebox that "does not start".

## Restore

1. Put the stagebox in update mode and open ATSB Flasher.
2. Choose **Original Behringer** and select the official file once with **Select file…**.
3. Unplug every XLR, then click **Write Original Behringer**. Keep power and USB connected until the end.
4. Switch the stagebox off, **unplug USB**, then switch it on.
5. Connect an AES50 console to port A. The LED of port A turns green. Without a connection, both LEDs flash red.

From the command line:

```sh
ATSB-Flasher restore-factory SD8_SD16_update.zip
```

The program writes the audio/network part every time, and the controller part only if the stagebox has another controller
version.

## Interrupted programming

If USB or power fails during programming, the memory is only partly written and the stagebox does not start normally.

1. Switch it off.
2. Connect USB, then switch it on.
3. Run the same operation again, or restore the original firmware.

| Situation | Status |
|---|---|
| An image that did not start was replaced over USB | **Verified** several times with the development tools |
| Programming cut half-way, then repeated | Simulated only |
| Power lost while the **controller** part is being written | Not tried. The update mode is in a separate area that is not rewritten, so recovery is expected (**Inferred**) |

## If the stagebox is not detected

- Switch it off for a few seconds and repeat the update-mode steps in order.
- Try another cable and a direct USB port, without a hub.
- Close other update tools.
- Try the official Behringer updater on Windows. If it does not see the stagebox either, the problem is not caused by the
  installed firmware: suspect the cable, the port or the hardware.

## Status of this method

Tried with OpenStagebox Manager and its development tool, from which ATSB Flasher comes. ATSB Flasher itself has done it only
with simulated boxes: [validation](../flasher/docs/validation.md). Revision B is refused.

### SD8

The official 3.1 audio/network part was written back several times and the controller part once, on one revision A SD8, from
macOS, and once with the Manager from Windows 11 (**Verified**).

### SD16

On one revision A SD16, the complete official 3.1 update was written from macOS, before the first SoundGrid image
(**Verified**); it was not seen running with a console. Several SoundGrid images were then written one over the other, also over one that did not answer on the
network (**Verified**). **The owner of that unit then went back to the original firmware from a SoundGrid image, and it works**
(**Verified**, his word; the version he came from is not noted).

### S32

**Simulated only: ATSB Flasher has never written a real S32.** The updater of Behringer for Windows does the same and is the safer choice until somebody has tried it.

1. You need an S32 with the **Lattice** FPGA; the program shows the type and refuses the other one. And the official **S32 Firmware 3.1** from Behringer, not that of the SD8/SD16 and not that of the Midas DL32: both are refused.
2. Unplug every XLR and switch 48 V off. Switch the box off, connect USB, switch it on.
3. Choose **Original Behringer**, select the file, click **Check 3.1…**, read, then **Write**. The controller is always written too.
4. **Disconnect USB, then switch the box off and on.** Unlike the SD8 and SD16, it does not restart by itself.

**Do this once before the first ATSB firmware**, and check that the box works with your console. It shows that ATSB Flasher can write this unit and that the unit works after a complete write of the original. It does not show the return from our firmware.
After a write that broke off, do not use the box: it may start with a part of the firmware. Bring it into the update mode again and repeat. What is not known yet: [open questions](../boxes/behringer-s32/docs/usb-image.md#open-questions-for-somebody-with-a-real-s32).

Developers can find the memory layout in [flash memory](../boxes/behringer-sd8/docs/flash-memory.md).
