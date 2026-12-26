# ATSB VSC: the AoIP sound card for the Mac

A sound card for the Mac whose other side is the audio network, on two networks at once. Compatible with Dante devices. In development, for hobby use, not for paid shows.

1 to 64 channels in each direction, 48 and 96 kHz, multicast, a test tone. Four parts, and what they say to each other is in [interfaces.md](interfaces.md):

| Folder | Is |
|---|---|
| `driver/` | the device "ATSB VSC" that programs see, in C |
| `src/` | the service `atsb-aoip`, which does the network, in Rust |
| `window/` | the app "ATSB VSC", which shows and sets what the service does, in Swift |
| `package/` | the installer |

## Install

**Without building anything:** it is inside the released [ATSB Flasher](https://github.com/riegergogi2001/atsb/releases) for the Mac. Click the name of the box at the top, choose **This Mac**, then the button that installs it.

From the sources:

    rustup target add aarch64-apple-darwin x86_64-apple-darwin
    make -C package

makes `package/build/ATSB-VSC.pkg` for macOS 14 and later. Open it in the Finder. **All sound of the Mac stops for a moment at the end.** Not signed with a certificate of Apple, so macOS warns of it.
An earlier version is replaced and its settings are kept. To remove it, open `Remove ATSB VSC` in `/Library/Application Support/ATSB AoIP`, where the licences are too.

Then choose "ATSB VSC" as the output of the Mac, choose the two interfaces in the window, and patch `ATSB-MAC` in the controller.

## Without the driver

    cargo build --release
    target/release/atsb-aoip --interfaces en7 en21

runs the network part alone in a terminal, for tests. B may be left out. Orders on standard input: `tone 1 on`, `tone all off`, `hz 1000`, `level -40`, `sine`, `pink`, `channels OUT IN`, `input VB-Cable`,
`mac on`, `output BlackHole 2ch`, `patch 1 01@SD16-1`, `rate 48000`, `name STAGE-1`, `quit`. The tone is off after every start, begins at -40 dBFS and goes up to -6 at most.

## The clock

It runs beside Dante Virtual Soundcard: its ports are its own (24440, 24456, 24700, 24800) and are announced. It follows the clock of the network (`lead never`, as at the first start). `lead auto`: it leads while no other device does; `lead prefer`, also "preferred leader" in a controller: before
all others. **Only with a Thunderbolt or built-in Ethernet port on network A:** an SD16 wants a clock that is even to some 5 us. Over a Thunderbolt adapter it locked after 10 s, over a USB adapter never, so with one
on network A leading is refused. The window also warns of every USB adapter in use: packets come late over it when the Mac is busy.

## The sound of the Mac without the driver

`input VB-Cable` and `mac on`, then choose VB-Cable as the output of the Mac: whatever plays goes out over both networks, left on outputs 1 and 3, right on 2 and 4, about 28 ms later. The
two crystals never agree, so the sound is changed to the speed of the network; what that adds lies 99 dB below a sine (Software). macOS may ask whether the program that started this one may use
the microphone: without that a loopback device gives silence.

## Inputs

Patched in the controller, or with `patch`. Every sample goes to its date and the first copy counts, so either network may go. The latency is that of the controller, 5 ms at first. `output NAME`
plays inputs 1 and 2 into that device (as many as it has channels), some 30 ms later: into a loopback device, and any program can record them. What is patched is kept by the service in
`/Library/Application Support/ATSB AoIP/`, and at a terminal in the same folder of the user. Not told to a controller yet: the flows to us (0x3200) and their delay.

## Multicast

Made and ended in the controller, as with any other device; kept for the next start. Inputs take a multicast flow by themselves if the channel is in one.

## Addresses

A controller can change the addresses of the two interfaces in use, if an administrator of the Mac allows it, in the menu Network of the window; it is off at first, because nobody on the audio network has to give a password.
Addresses that cannot be, or lie in the network of another interface of the Mac, are refused.

## What the status line says

| | |
|---|---|
| `A and B`, `A only` | what the receiver asked for |
| `sent`, `failed` | packets on A/B. Failed: the system did not take them |
| `early`, `late` | left sooner than 0.2 ms or later than 1.5 ms after the date of their first sample |
| `skipped` | never sent, because the Mac was away |
| `in 1 from ... A and B`, `received`, `gaps` | over which networks an input comes; packets on A/B; samples that neither has brought |
| `breaks` | the sound of the Mac came too late or stopped, and began anew |

## Tests

`make test-mac-aoip` in the folder above. Memory and loopback only, nothing reaches a network. The answers to a controller are compared with those of the SD16 firmware, byte for byte.

## What was tested

| | |
|---|---|
| Messages, clock, flows, sending on time over both networks | Software |
| Dante Controller lists it and patches its outputs, Dante Virtual Soundcard installed but not playing | Hardware, 2026-12-26 |
| An SD16 (AoIP 0.3.0) asks for both networks and plays on when either cable is pulled: A twice, B once, 1 kHz at 96 kHz, heard by the owner, level the same, no gap counted | Hardware, 2026-12-26 |
| The sound of the Mac on an SD16, with cables pulled in turns, after both networks were asked for | Hardware, 2026-12-26 |
| Inputs: search, subscription, both networks, a sender that restarts | Software |
| Inputs from an SD16 (AoIP 0.3.0 and 0.3.1), over both networks, found again after its restart | Hardware, 2026-12-26 |
| Leading the clock, taking over from a leader that dies without a lost sample, giving way | Software |
| The driver in Core Audio: the sound of a film from the Mac to an SD16 over both networks, 4 x 4 at 96 kHz | Hardware, 2026-12-26 |
| An address of network B set by a controller's message (sent by a script): fixed, back to automatic, refused while off and for the network of A | Hardware, 2026-12-26 |
| The same from Dante Controller itself | Pending |
| The window of 0.1.0 against the running service | Hardware, 2026-12-26 |
| Version 0.2.0: separate counts of inputs and outputs, up to 64 x 64, every sample the same, also with all cores busy; silence without a leader; the new window | Software |
| Version 0.2.1: the window and the menu say who developed it, nothing else is new; not installed on a Mac yet | Software |
| The package of 0.2.0 installed over 0.1.0 with `installer`, settings kept; Core Audio loads the driver, which is only signed ad hoc | Hardware, 2026-12-26 |
| Version 0.2.0 with an SD16 (0.3.1), 16 x 16 at 96 kHz over both networks: no gap in 20 s, 12,000 packets a second from it on each network in place of 24,000; 28 % of a core, 30 % with 0.1.0 just before, most of it the system's work for each packet | Hardware, 2026-12-26 |
| More than 16 channels, or other counts in than out, with real units; the package opened in the Finder; its removal | Pending |
| All 18 cores busy, 16 x 16, network B on a USB adapter: 5,761 packets late over USB, 15 over Thunderbolt, 12 samples missing in 22 s. This program had sent them all in time | Hardware, 2026-12-26 |
| 16 x 16 at 96 kHz with an SD16, 16 inputs over both networks; 14 to 22 % of a core with 0.1.0 | Hardware, 2026-12-26 |
| 48 kHz, changed while it runs, and back | Hardware, 2026-12-26 |
| A multicast flow of ours, played by an SD16 over both networks; back to unicast when it ends | Hardware, 2026-12-26 |
| Leading the clock for an SD16 (0.3.1), network A on a Thunderbolt adapter: locked after 10 s, within some 6 us, no gap in a minute | Hardware, 2026-12-26 |
| The same with network A on a USB adapter | **Failed**, 2026-12-26: never locked |
| Beside Dante Virtual Soundcard while that plays | Pending |
| Any redundant device of another maker | Pending |

Copyright (c) 2026 Rieger Gergő and the ATSB contributors
