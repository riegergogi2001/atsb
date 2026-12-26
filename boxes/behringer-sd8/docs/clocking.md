# SD8 revision A: clocking

Labels are defined in the [hardware overview](hardware.md). Simulation results are marked as such.

## Clock tree

```mermaid
flowchart LR
  OSC[16 MHz oscillator] --> CPU[16 MHz domain<br/>processor, controller bus]
  OSC --> DCM[DCM x25/4] --> ETH[100 MHz domain<br/>Ethernet MAC]
  ETH -- "/2" --> RMII[50 MHz RMII clocks]
  CPU --> NCO[Numeric oscillator<br/>rate + trim]
  NCO --> CNT[Sample counter]
  NCO -- word clock, P8 --> PLL[Audio PLL x512]
  OSC -- reference --> PLL
  PLL -- R9 --> TDM[Converter domain<br/>MCLK and BCLK = 256 x Fs]
```

The 16 MHz domain does not depend on the DCM. The converter domain runs at 22.5792 or 24.576 MHz (512 x Fs).

Receive data is sampled at one of four instants per RMII bit: `RXPHASE` 0, 1, 2, 3 is 10, 5, 0, 15 ns after the edge of
the 100 MHz clock that raises the RMII clock inside the FPGA. The PHY sees that clock 6 to 11 ns later, by the delay of
the output, and its data sheet only promises the data from 14 to 23 ns after the edge at its own pin.

| `RXPHASE` | Seen from the PHY, clock flip-flop in its pad | |
|---|---|---|
| 1 | 14.5 to 18.5 ns | inside the window, default of the SD16 target |
| 3 | 4.5 to 8.5 ns | outside, relies on a PHY that is better than its data sheet; default of the SD8 target |

All four worked on the tested SD8 (**Verified**), and 1 and 3 on port A of one SD16 (**Verified**; with 1 no wrong check sequence was counted). Margin on other
units is **Unknown**. On the SD16 target the phase is a register (`0x74`): the program tries 3, 0 and 2 in turn, 2 s each,
when frames start and none has a right check sequence (**Simulated**).

## Word clock and PLL

[`sample_clock.v`](https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/firmware/targets/sd8/rtl/audio/sample_clock.v) is a phase accumulator clocked at 16
MHz. Its frequency is `rate + trim / 16384` Hz, a resolution of 0.0013 ppm at 48 kHz. It drives both the network
sample counter and the PLL input, so the two cannot drift apart.

| Property | Value | Status |
|---|---|---|
| PLL ratio | 512, configured by the original controller | **Verified** |
| Word clock jitter at the FPGA output | one 16 MHz period, 62.5 ns | by design |
| Jitter after the PLL | | **Unknown**, never measured |
| Settling after power-up | about 1 s before the measured rate is stable | **Verified** |

The FPGA forwards the controller's peripheral bus to the PLL while register `0x0B` is 0. At other times the PLL
control clock and data stay low.

[`pll_mon.v`](https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/firmware/targets/sd8/rtl/audio/pll_mon.v) divides the PLL output by 512 and compares it with
the word clock. `sd8_read.py` shows the recovered rate and an edge difference. A constant difference between two reads
means that the PLL is locked.

## Master mode

`trim` is 0 and the 16 MHz oscillator is the network reference.

**Verified**: 48,000 Hz measured at each one-second reading over 18 s with a constant edge difference; audio of the
SD8 and of another SoundGrid device received together by the host; 44.1 and 48 kHz.

## Slave mode

The firmware follows the beacons of the elected master, 10 per second
([`servo.c`](https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/firmware/targets/sd8/fw/servo.c)):

1. It compares the sample count in each beacon with the local counter.
2. Network delay can only reduce the measured difference, so it keeps the largest of the last 8 measurements.
3. A proportional-integral loop (0.2 rad/s, damping 1) adjusts `trim`, limited to +/-12 Hz (250 ppm at 48 kHz).
4. A jump of more than 64 samples is treated as a new master: the reference restarts and the frequency is kept.

On the SD16 target, only a jump upwards, or a whole window of 8 low differences, is one for the time base: a single late
beacon is ignored and the lock is kept (**Simulated**).

The time base used to date audio packets is corrected separately, by a two-way exchange with the master once per
second after lock.

**Verified** with a hardware SoundGrid master: lock, trim stable near +2.4 ppm with isolated +/-9 ppm excursions, PLL
at 48,000 Hz, audio in the host without a rising error count, repeated changes between master and slave, and 44.1 kHz.
One earlier 44.1 kHz slave run had no audio and reported errors. It did not happen again and its cause is **Unknown**.

**Simulated**, RMS frequency residual after the first minute: 1.0 ppm without network jitter, 1.4 to 1.7 ppm with 20 us,
2.9 ppm with 50 us, 8.9 ppm with 200 us and 41 ppm with 1 ms. A software master with millisecond jitter is therefore
not expected to work as a clock source.

## Sample rates

| Rate | Clock and control | Audio |
|---|---|---|
| 44.1 and 48 kHz | yes | yes |
| 88.2 and 96 kHz | follows the network, word clock divided by 2 | **muted in both directions** |

Only 44.1 and 48 kHz are announced by default. The tested host still shows the stagebox as healthy, without audio, at
88.2 and 96 kHz (**Verified**).

## Unknown

- Audio performance of the recovered clock, and lock over several hours or with other master devices.
- How commercial SoundGrid devices recover their clock; the method above is our own.
