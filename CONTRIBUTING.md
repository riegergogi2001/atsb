# Contributing

Firmware for any digital stagebox is welcome, and so are test reports and corrections. How to add a box or a firmware:
[docs/add-a-box-or-firmware.md](docs/add-a-box-or-firmware.md), with a template to copy. The rules in [AGENTS.md](AGENTS.md) apply to people too.
Say what was tested on hardware and what was not. "Not tested" is a valid answer.

**How it goes:** fork, change, pull request. Only the maintainer, Rieger Gergő, merges to `main` and makes releases.

Before a pull request run `make check test-flasher`. It needs Python 3.11 or newer, and the network once, to download the packages of the program.
If you change the SD16 firmware or its build scripts, run `make test`: it also builds that firmware and needs a RISC-V GCC 16, on a Mac
`brew install riscv64-elf-gcc`. The one of Ubuntu 24.04 is too old: its program does not fit.

You can help without writing code: a [test on your own box](https://github.com/riegergogi2001/atsb/issues/new/choose), a fact about a box that is not here yet, or a
correction of the documents. Your name stays with your work: in the file, in the README of the firmware and in its manifest.

## Proof from a real box

The maintainer does not own every box. So a change of a firmware, or of how a box is written, is merged and released as proven only with proof that it ran on a real unit. Send with the pull request:

1. **Which box**: model, revision and controller version, as ATSB Flasher shows them.
2. **Which file**: version and SHA-256 of the exact image you tested. A new build needs a new test.
3. **That it runs**: a photo or short video of the box with the firmware, and a screenshot of its web page, or of the box in LV1 or in the controller of the network.
4. **What you tested**: sound at the inputs and outputs, sample rates, how long, and what you did **not** test.
5. **48 V**, if the change touches it: the voltage you measured on that input and on the others, on and off. Only if you know how to do it safely.
6. **The way back**: that the original firmware could be written again.

Cover serial numbers, network addresses and faces. Do not open the box for a picture.

Without a real box, open the pull request as a **draft** and say "simulated only". It can be merged at the level **Test** when the maintainer decides so, and stays there until somebody sends proof.
Changes of documents, and of the program where they touch no box, need no proof.

## Licence of your contribution

You keep your copyright. Your contribution comes under the licence of the folder you change. A new box folder may
have its own licence from the list in [LICENSES/README.md](LICENSES/README.md); without one it is PolyForm Noncommercial 1.0.0.
Code taken from another folder keeps its licence and notices.

Sign every commit with `git commit -s`. With that line you state:

1. I wrote this, or I have the right to submit it under the licence named for these files.
2. I named every source I used, with its licence, and kept its notices.
3. It contains nothing from the list "Refused".
4. I know that my name, the address in the sign-off and the contribution may become public and stay so.

You may use the noreply address of your GitHub account. For code written with the help of an AI you make the same four
statements.

## Describe behaviour, do not copy

Write down what a box or a program does in your own words, and how you know it: measured, seen on your own network,
from a public data sheet, from a named project, or assumed. Write code from that description. Do not paste
decompiled or disassembled code, also not translated or renamed. Follow the law and the contracts that apply to you.

## Refused

- firmware, updaters, flash dumps, manuals, schematics, logos or pictures of a manufacturer
- decompiled code, leaked or confidential documents, anything under an NDA
- keys, passwords, licence files, or code that removes a protection or a licence check
- vendor SDK files or generated cores without a licence that allows sharing
- built images and programs in Git; captures; real MAC addresses, serial numbers and other personal data
- code without a licence, or with one that does not fit the part it is linked with
- a protocol whose owner requires a licence, unless you show the permission

## A new box needs

Model and revision; licence and authors; origin of borrowed code; the proven way back to the original firmware;
48 V and output behaviour at start and on faults; what was tested on hardware and what was only simulated.
