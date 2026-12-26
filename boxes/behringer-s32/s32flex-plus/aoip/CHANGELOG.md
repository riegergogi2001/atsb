# Changelog of the AoIP mode

Copyright (c) 2026 S32 AoIP port contributors.

## 0.3.2

Not on an S32 yet. The fix of the SD16 0.3.2: a sender that refuses to change a running flow plays on after another patch.

## 0.3.1

Not on an S32 yet. What to test: [docs/hardware-test.md](docs/hardware-test.md).

- Two networks: the same audio on ports A and B, either cable may go. No frame of it has gone through port B yet; `PORT_B=0` builds it without.
- The Latency tab of Dante Controller, and every fix of the SD16 firmware from 0.2.0 to 0.3.1.
- Built from the sources of the SD16 in `boxes/behringer-sd16/aoip`; the copy of 0.2.0 is gone. The page is the common one.
- The maker is `ATSB`, as with the other boxes; it was `OpenStbx`.
- A change of the sample rate no longer moves the time by 10 or 20 ms.
- LED of port B shows the state of network B when it has a cable. Without one, and port A always, as before.
- MUTE ALL: the outputs are silent while the red button is held.
- A crash cuts the outputs, switches 48 V off and starts the program again. It ended in a loop before, with everything left as it was.
- At a change of the rate the outputs are muted before the converters go into reset, not after.
- Console: `s` says more (network B, reason of the last reset, crashes, MUTE ALL, time since the start), `g` shows the pins of the processor.
- Tests: start and rate change of the whole program, the finished program between two networks, gateware from pin to pin with all channels.
- Documents named by subject: `PHASE2_REVIEW.md` is `docs/review-0.2.0.md`, `PHASE3_BRINGUP.md` is `docs/bring-up.md`.

## 0.2.0

- First public source package of the S32Flex+ AoIP port for the Behringer S32.
- Gateware: 32 inputs, 16 analog outputs, Port A RMII, SPI register bridge,
  CS2000 clock setup and 48/96 kHz converter support.
- Firmware: 32 inputs and 16 outputs, gain and 48 V control on all 32 inputs,
  safe start for inputs 17-32, packed web page and USB diagnostic console.
- SoundGrid-style port LEDs: port A shows link, port B pulses on traffic,
  identify lights all four LEDs.
- Pure converter command table with host tests for single/dual speed and
  500 ms / 250 ms delays.
- Cleanup: removed console debug commands `w`, `i` and `0..3`, removed the
  ADC capture override and dead MCLK override.
- Hardware tests on one S32 unit at 96 kHz, 48 kHz and back to 96 kHz passed.
  No image or manifest is in the repository and ATSB Flasher does not support
  this box.
