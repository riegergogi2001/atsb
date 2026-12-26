# Troubleshooting

What the LEDs of the ports mean depends on the firmware: [SD16 SoundGrid](../../boxes/behringer-sd16/soundgrid/docs/user-guide.md#leds-of-ports-a-and-b).
With the original one, a port without a console flashes red.

## Stagebox and USB

| Problem | Solution |
|---|---|
| ATSB Flasher does not find the stagebox | Switch it off, connect USB, **then** switch it on. One that was switched on before the cable is connected is not visible. Try another cable and a direct USB port |
| The stagebox has no network, no audio and no link | The USB cable was connected at power-on, so it is in update mode. Unplug it, then switch off and on |
| Programming was interrupted | Repeat it: see [interrupted programming](../../docs/restore-original.md#interrupted-programming) |
| It does not start after an update | Check that USB is unplugged. Then write the firmware again, or [restore the original](../../docs/restore-original.md) |
| "The original firmware must be updated first" | Write the official 3.1 file, then install the firmware |
| The button says **Check** instead of **Write** | The firmware is not proven on this model, revision and controller version: [levels](user-guide.md#write-a-firmware) |
| "duplicate serial number" in the menu | Two connected stageboxes have the same serial number: disconnect one |
| "This stagebox is not supported" | Revision B, an S32 with the Xilinx FPGA, or another model: see [boxes](../../boxes/README.md) |
| Live finds no running box | The computer needs a cable to the network of the box and an address in it. Try the [web page](../../boxes/behringer-sd16/soundgrid/docs/web-page.md) of the box in a browser: if it opens, add its address in the menu at the top. macOS: System Settings > Privacy & Security > Local Network |
| "The stagebox is in use by another program" | Close the Behringer updater, OpenStagebox Manager or a second window |
| "The update server cannot be reached" | Check the internet connection, then try again later. Everything except updates works without it |
| "The update list was refused" or "A downloaded file is not correct" | Nothing of it was used. Try again later. If it stays, report it |

## 48 V

- No 48 V on an input: check its button in LV1. The original controller switches inputs on one after the other.
- Unexpected 48 V: a session was opened with 48 V saved. Switch it off in LV1, then save the session.
- To be certain that 48 V is off, switch it off in LV1 and measure, or switch off the stagebox and wait before you
  connect sensitive equipment.

## Ask for help

Use **File > Save diagnostic report** (or **Tools > Details and log**). Nothing is sent automatically. The report contains the stagebox
serial, versions and paths, without your user name.
Remove serials and network addresses before you publish it.
