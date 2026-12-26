# Xilinx ISE 14.7

Runs ISE on a Linux computer reached by SSH, with the `ise/build.sh` of the firmware. ISE is not distributed here: install it with your own account and licence. Copy `local.env.example` to `local.env` (ignored by Git) and fill it in.

| File | Role |
|---|---|
| `build_remote.sh` | FPGA image of a firmware, chosen with `BOX` and `FIRMWARE` |
| `test_build_remote.sh` | test of the above with a false ISE computer |
| `remote.sh` | shared functions |

**The SD16 does not meet its timing with every cost table of place and route.** The program and gateware of de2822b do with table 3, by 0.120 ns at 100 MHz;
with 1, the default of ISE, and with 2 they miss it by some hundred ps, and the build then refuses the image. Give another one with `PAR_SEED`, 1 to 100:

```sh
PAR_SEED=3 BOX=behringer-sd16 FIRMWARE=soundgrid toolchains/xilinx-ise/build_remote.sh
```

After any change of the gateware or the program another table may be needed.

The work folder of the firmware on that computer, a sub-folder of `ISE_DIR`, is **deleted** at every build. Details:
[firmware build and test](../../boxes/behringer-sd16/soundgrid/docs/build-and-test.md).
