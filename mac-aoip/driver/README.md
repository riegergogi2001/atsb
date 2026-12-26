# ATSB VSC: the Core Audio driver

The sound card that programs see: an AudioServerPlugIn in C. It copies samples between Core Audio and a memory that it shares with the service, and gives Core Audio the time
that the service writes there. No network, no files. The contract with the service is [interfaces.md](../interfaces.md), section 1.

Runs in Core Audio on one Mac (macOS 26, Apple processor), also when it is only signed ad hoc.

## Files

| File | Is |
|---|---|
| `shared.h` | the shared memory: layout with fixed offsets, the seqlock of the clock, the line of time |
| `driver.h` | what the driver's files share: object numbers, the numbers chosen, its one state |
| `plugin.c` | the entry: factory, driver interface, the four property calls |
| `properties.c` | the objects and their properties, one table |
| `io.c` | StartIO, StopIO, zero time stamps, ReadInput and WriteMix |
| `connection.c` | finds the service, maps its memory, brings changes into force through the host |
| `service_side.h`, `.c` | what the service links: makes the memory and hands it over XPC |
| `Info.plist` | the bundle: factory, and the one Mach service the sandbox lets the driver reach |
| `com.riegergeri.atsb.aoip.plist` | the launch daemon of the service |
| `tests/` | the test host (`host.c`), its service (`service.c`), and the tests |

## Build and test

    make            build/ATSB VSC.driver, arm64 and x86_64, signed ad hoc
    make SIGN="Developer ID Application: NAME (TEAM)"      hardened runtime and timestamp
    make service    build/libatsb_service.a
    make -j4 test   its four parts side by side, 10 seconds; nothing of it touches Core Audio

## Numbers

| | Value | Why |
|---|---|---|
| Formats | 48000 and 96000 Hz; 1 to 64 channels in each direction, 32-bit float, interleaved | the service sets channels and rate; alone the driver is 2 channels at 48000 Hz |
| Channel layout | left, right, then numbered channels; stereo is 1 and 2 | a stereo program plays on the first two, nothing takes 4 channels for surround |
| Zero time stamp period | 12000 frames: 250 ms at 48000 Hz, 125 ms at 96000 Hz | Apple's header allows no less than 10923; near the floor each stamp carries a fresh slope |
| Clock algorithm | raw | the stamps are computed from the service's line, already smooth; the host should not filter them again |
| Latency of device and streams | 0 | frame `t` is in the memory at time `t`. What service and network add is not known to the driver |
| Output safety offset | 1 ms (48 or 96 frames) | room between the end of a write and the service taking the frame |
| Input safety offset | 3 ms (144 or 288 frames) | the service writes a frame up to 2 ms late (contract) |
| Service away | beat older than 1 s, or its connection broke | the contract; a broken connection silenced the input 0.6 ms later in the test |
| Look for the service | once a second, 100 ms leeway | with a service that is there and unchanged it loads a few words |
| Old memory | unmapped 1 s after another came into force | another comes into force only while the host has stopped IO |

The IO thread loads atomic words and copies: a cycle is one `memcpy`, two at the end of the ring.

## Tested (Software)

`make test` loads the bundle through its CFPlugIn factory with a stand-in for Core Audio's host: once with the address and undefined-behaviour sanitizers, once with the thread
sanitizer, once optimized, and the release build itself (which has no test hook, so only what needs no service). The service is the real `service_side.c` in the same process, over real XPC
with a listener without a name.

- Every object and property: the four property calls agree; short buffers, unknown selectors and unknown objects give errors.
- Every sample out and in, from 1 to 64 channels and with other counts out than in, cycles of 1 to 16384 frames, five times around the ring; silence where the service has written nothing yet.
- Silence in and nothing written while the beat is old, the generation is another, or the service is dead.
- Zero time stamps one period apart, never backwards, never in the future, while the line gets a slope of +-100 parts in 10^6 2000 times a second.
- With an IO thread running: another generation; the service dies (the driver goes on with its own mapping) and comes back with a new memory, found by the look once a second.
- A rate chosen by a program: handed to the service as `wanted_rate`; without a service, changed by the driver itself.
- Speed on an Apple M-series Mac, optimized build, 512 frames of 64 channels: WriteMix 1.2 to 2.1 µs, ReadInput 2.0 to 5.0 µs (median), GetZeroTimeStamp 0.02 µs.
- The thread sanitizer is told to leave out three variables of the connection (`tests/tsan.txt`): it does not know that XPC runs handlers on the queue it was given.
- `make SIGN=...` signed with a Developer ID, hardened runtime and timestamp, and `codesign --verify --strict` accepted it.

## Pending (in Core Audio itself)

- More than 16 channels, and other counts in than out.
- The numbers above with real programs: gaps over an hour, the output safety offset, the raw clock algorithm, the period.
- That the host really stops IO around a change of the configuration, as Apple's header says; the driver relies on it.
- x86_64: built, never run. Notarization: not done.
- Up to a second passes before another generation is in force (the look), during which there is silence.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors
