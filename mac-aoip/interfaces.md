# The parts of ATSB VSC, and what they say to each other

Binding for whoever builds one of them. A change here is made in all parts at once.

| Part | Folder | Language | Runs as |
|---|---|---|---|
| Driver | `driver/` | C | `/Library/Audio/Plug-Ins/HAL/ATSB VSC.driver`, in Apple's sandbox, as `_coreaudiod` |
| Service | `src/` | Rust | a launch daemon, `atsb-aoip --service` |
| Window | `window/` | Swift, SwiftUI | an app with a menu bar icon, as the user |

## 1. Driver and service: shared memory

The one definition is `driver/shared.h`; `src/shared.rs` mirrors it and a test compares size and every offset. Made by the service, given to the driver over XPC (Mach service `com.riegergeri.atsb.aoip`,
named in `AudioServerPlugIn_MachServices` of the driver's Info.plist and in `MachServices` of the daemon's plist). All fields are atomics; neither side ever waits for the other.

| Field | Written by | Meaning |
|---|---|---|
| `magic` u32 `0x41545342`, `version` u32 2, `size` u32 | service, once | others: the driver takes no notice of the memory |
| `generation` u32 | service | another number: channels, rate or time are others now, all begins again. Odd while they change |
| `channels_out`, `channels_in` u32 | service | 1 to 64 each |
| `rate` u32 | service | 48000 or 96000 |
| `clock_seq` u32, `anchor_host` u64, `anchor_sample` u64, `ticks_per_frame` f64 | service | the clock of the device as a line, a seqlock (odd while it is written): sample `anchor_sample` begins at `anchor_host` (mach_absolute_time). Renewed about 10 times a second; the line never jumps within a generation, its slope changes by a few parts in 10^6 |
| `service_beat` u64 | service | mach_absolute_time, 10 times a second. Older than 1 s: the service is away |
| `wanted_rate` u32 | driver | the rate that somebody chose in Audio MIDI Setup; 0: none. The service takes it and sets it back to 0 |
| `in_until` u64 | service | recorded sound is in the memory for the samples before this one; the driver records silence from there on. 0: none |
| `driver_beat` u64 | driver | mach_absolute_time, once a second, while it has this memory in force. Older than 3 s: the driver is away |
| `running` u32 | driver | IO runs |
| `out`, `in`: RING x 64 f32 each, RING = 16384 frames | driver writes `out`, service writes `in` | frames lie close together: channel `c` of the frame with sample time `t` is at `(t % RING) * channels + c`, with the channels of that direction |

- **Out:** the driver writes the mix of all programs for sample time `t` before `t` has come. The service takes it once, when `t` is over, and sets it to 0: a program that stops is silence, not a repeat. Without a time of the network nothing is taken and nothing kept: when the time is back, or `running` begins, what lay there before is thrown away.
- **In:** the service writes frame `t` at the time `t`, at most 2 ms late. The driver reads it no sooner than that: input safety offset 3 ms. Without a time of the network `in_until` stands still, and programs record silence.
- **Service away, or no memory yet:** the driver goes on with its last line, or a clock of its own at 48000 Hz and 2 channels each way, plays into nothing and records silence. The device is always there and never hangs
  a program. It looks for the service once a second, not in the IO thread.
- **Another generation:** the driver asks the host for a change of the configuration (`RequestDeviceConfigurationChange`) and takes the new channels, rate and line in `PerformDeviceConfigurationChange`.
- Name of the device `ATSB VSC`, maker `ATSB`, UID `com.riegergeri.atsb.aoip.device`. Streams: one in, one out, 32-bit float, interleaved. No volume control: levels belong to the programs.
- IO thread of the driver: copies, nothing else. No lock, no allocation, no log, no call of the system.

`driver/service_side.h` is what the service links: `atsb_shared *atsb_share_create(void)` (page-aligned, zeroed, header filled) and `int atsb_share_serve(atsb_shared *)`, which answers the driver's
connections on queues of its own and returns at once; 0 or an errno. A second process on the same Mac service name is refused by the system.

## 2. Window and service: a socket

Unix socket `/var/run/atsb-aoip/control.sock` (another path with `--control PATH`), mode 0666, on this Mac only. Lines of JSON, UTF-8, ended by a newline, at most 64 KB. A client gets a state line at
once and then 10 a second. It may send orders at any time, one a line; an order that cannot be carried out gives `{"error":"text for people"}` to that client.

State:

    {"version":"0.2.0","on":true,"name":"ATSB-MAC","rate":96000,"channels_out":1,"channels_in":2,"transmit":true,"receive":true,"latency_ms":5,
     "clock":"locked","lead":"auto","remote_address":false,"leader":"02:53:3d:3d:fc:96","driver":"running",
     "networks":[{"interface":"en7","label":"USB 10/100/1000 LAN","usb":true,"ip":"192.0.2.10","speed":1000,"state":"in use","out_mbps":10.4,"in_mbps":10.4},
                 {"interface":"en21","label":"Ethernet Adapter","usb":false,"ip":"","speed":0,"state":"no address","out_mbps":0,"in_mbps":0}],
     "interfaces":[{"interface":"en7","label":"USB 10/100/1000 LAN","ip":"192.0.2.10"}],
     "outputs":[{"source":"mac","peak_db":-18.2,"to":[{"unit":"192.0.2.20","ways":"A and B"}]}],
     "inputs":[{"peak_db":-61.0,"from":{"channel":"01","unit":"SD16-1"},"state":"A and B"},{"peak_db":-120,"from":null,"state":""}],
     "tone":{"kind":"sine","hz":1000,"dbfs":-40},
     "gaps":0,"late":0,"lost":0,"since":"01:38:30"}

| Field | Values |
|---|---|
| `clock` | `locked`, `leading` (we are the leader), `heard`, `none` |
| `lead` | `never`; `auto`: while nobody else leads; `prefer`: before all that are not preferred too. The last two are refused while network A is a USB adapter, and have no effect then if they were set before |
| `driver` | `running` (a program uses the device), `ready`, `away`: not installed, not loaded by Core Audio, or of another version |
| `usb` | the interface is a USB adapter: it holds packets up while the Mac is busy, and is too uneven to lead the clock over |
| `remote_address` | a controller may change the addresses of the two interfaces; off at first |
| `state` of a network | `in use`, `no address`, `not used` |
| `state` of an input | `A and B`, `A only`, `B only`, `asked for`, `not found`, `other rate`, `no connection`, `refused`, empty: not patched |
| `source` of an output | `mac`, `tone`, `off` |
| `transmit`, `receive` | a direction that is off has no channels for the network, so the unit is 0 x 4 or 4 x 0 (receives x sends); its lists keep their entries. Both off is refused |
| `channels_out`, `channels_in` | 1 to 64 each. `outputs` and `inputs` have so many entries |

Orders (`channels_out` and `channels_in` also alone; `networks` only with names out of `interfaces`):

    {"on":false}                          {"name":"STAGE-1"}               {"rate":48000}
    {"transmit":false}                    {"receive":true}
    {"channels_out":8,"channels_in":32}   {"latency_ms":2}                 {"networks":["en7","en21"]}      second one "" for none
    {"output":1,"source":"tone"}          {"output":0,"source":"off"}      0: all outputs
    {"lead":"prefer"}                     {"remote_address":true}
    {"tone":{"kind":"pink","hz":440,"dbfs":-30}}
    {"input":1,"from":{"channel":"01","unit":"SD16-1"}}                    {"input":1,"from":null}
    {"reset_counts":true}

`remote_address` is taken only from an administrator of this Mac. The tone is never on after a start; `dbfs` above -6 is taken as -6. What is set is kept by the service in `/Library/Application Support/ATSB AoIP/settings.json`.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors
