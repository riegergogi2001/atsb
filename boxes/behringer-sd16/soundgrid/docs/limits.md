# Known limits of the SoundGrid firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

What was tested, and how: [validation](validation.md). Nothing here is ready for a show.

## Audio

> [!IMPORTANT]
> **Up to 1.3.0, a packet that arrives almost too late can, in rare cases, give one loud click, up to full scale, on an output.** This was
> found by reading the gateware, not heard. In 1.4.0 the cause is gone in the simulation: such a sample is left out, a short gap. 1.4.0 runs on a real SD16, but so rare a fault cannot be shown to be gone there.
> **Do not use any version on a large system**, keep amplifiers low, and wear no headphones or in-ear monitors. A network
> of its own and a larger network buffer in LV1 make such packets less likely: the *reserve* on the [web page](web-page.md#what-it-shows) shows how much time is left.

- The quality of the recovered clock, noise and distortion have not been measured. The longest run watched was one hour, with 1.2.0.
- Outputs 9 to 12 are not to be used yet. **Nothing may be plugged into the ULTRANET sockets**: see below.

## 48 V

- The voltage at the inputs has not been measured with a meter: that 48 V is off when the firmware says so is not proven.
- An LV1 session restores its saved 48 V when it opens. Check it before you connect sources.

## Network and control

- AES50 does not work while this firmware is installed.
- Use a dedicated network, 100 Mb/s. Port B is a [backup of port A](user-guide.md#port-b-the-backup-of-port-a):
  with a short gap, and not when the switch hangs with its lights on.
- **No login or encryption: whoever reaches the SD16 over the network can change gain and switch on 48 V**, with a browser or one line of a
  script. Keep guests and public Wi-Fi out of that network. Safe mode (OUT switch on 17-24) is the only lock.
- Requests that use a name instead of an address in digits are refused, so that a web site open in a browser of the network cannot control the
  unit through a name of its own (DNS rebinding).
- LV1 is not told what the web changes, so gain and 48 V on are refused there while LV1 uses the SD16. One that works with it
  without having claimed it is noticed by its requests, which has not been tried with a real one: [next to LV1](web-page.md#together-with-lv1).
- One connection at a time. Somebody on the network can keep the page from others; SoundGrid and the audio go on. All readers share the *reserve*
  figure, which starts again at each reading.
- No name on the network (mDNS), no IPv6, and an address given by DHCP is used without asking first whether another device has it.
- The fixed address of the OUT position 9-16 is the same in every SD16: [one box at a time](user-guide.md#operating-modes).
- **Nothing may be plugged into the ULTRANET sockets**: they carry a supply that nobody has [measured](../../docs/ultranet-measurements.md).

## Writing and going back

- The firmware in the box cannot be read, backed up or verified over USB. Keep the official Behringer file.
- Going back to the original firmware worked on a real SD16 after an earlier version, and has not been tried from 1.4.0: [the way
  back](../../../../docs/restore-original.md#sd16).
