# Glossary

Words that have a special meaning in the sources and documents. Where one has several, the text should say which.

| Word | Meaning |
|---|---|
| **beacon** | broadcast of the clock master, 10 times a second, with its sample counter |
| **cell** | one bit time of the converter frame, 0 to 255: 81 ns at 48 kHz, 41 ns at 96 kHz |
| **clock stream** | stream without channels: its packets carry only a date |
| **controller**, **MCU** | the original microcontroller of the stagebox, with the firmware of the manufacturer. Some older texts also say "controller" for the host |
| **date** | value of the sample counter of the clock master at which a sample was taken. Everybody plays it the same time later |
| **frame** | (1) Ethernet frame; (2) converter frame: 256 cells, one sample of 8 channels; (3) AES3 frame: one sample of 2 channels |
| **gap** | samples that did not arrive in time for an output that was playing |
| **host** | the program that claims and commands the stagebox: Waves LV1 |
| **key** | `PRE_KEY`, the word with which the program releases gain and 48 V |
| **mailbox** | 16 words in the FPGA from which the controller takes gain and 48 V |
| **master**, **slave** | who gives the sample clock of the network, and who follows. The host decides |
| **mode** | normal or safe, chosen with the OUT switch at power-on |
| **normal operation** | what the FPGA reports to the controller when its clocks run. The controller then opens the analogue outputs |
| **phase** (receive phase) | one of four instants at which the FPGA takes the data of an Ethernet port |
| **port in use** | port A or B, whichever carries the network now |
| **round** | one pass over the four transmitted streams, every 8 samples |
| **samples per packet**, FPP | 8, 16 or 32, set by the host for each stream |
| **seat** | to move the converter frame so that samples are handed over half a sample away from its critical points |
| **settled** | said of a received stream that has run for 3 s without a fault |
| **slot** | (1) place of one sample in the jitter buffer; (2) one of the 4 received or transmitted streams; (3) 32-bit place of a channel in the converter frame |
| **spare**, reserve | how long before it was needed a sample arrived |
| **step** | position of the gain relays, 0 to 19, 2.5 dB each, from -2.5 dB |
| **stream** | numbered flow of audio packets from one device to another, up to 4 each way |
| **token** | 32-bit number that the host gives to a routing configuration. Every audio packet carries it |
| **trim** | (1) digital gain after the relays; (2) fine setting of the sample rate, in 1/16384 Hz |

Marks for how something is known: [validation status](../boxes/behringer-sd16/soundgrid/docs/validation.md) (**Hardware**, **Software**, **Simulated**, **Pending**) and [hardware documents](../boxes/behringer-sd8/docs/hardware.md)
(**Verified**, **External**, **Inferred**, **Unknown**).

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
