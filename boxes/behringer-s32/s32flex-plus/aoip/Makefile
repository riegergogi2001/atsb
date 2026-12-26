# Copyright (c) 2026 S32 AoIP port contributors
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# AoIP for the Behringer S32: gateware, program, simulations. `make help` lists the commands. The tools are installed by the user; nothing here writes to a box.
AOIP := ../../../behringer-sd16/aoip
PYTHON ?= python3
B ?= build
# 1: port B sends and receives. No frame of this gateware has gone through its pins yet: README.md. 0 is the way back if it does not work.
PORT_B ?= 1
# The seed of the placement. Another one may miss 100 MHz.
SEED ?= 1
OUT := $(B)/gateware$(if $(filter 0,$(PORT_B)),-a)

# What the board needs, and the network from the SD16.
OWN_RTL := $(addprefix rtl/,s32_top.v s32_pll.v s32_network.v s32_regs.v s32_whole.v s32_spi.v s32_clock.v s32_mdio_poll.v s32_mdio_init.v s32_rmii_in.v adda_s32.v audio_s32.v input_ring.v output_ring.v eth_txq.v)
SHARED_RTL := $(addprefix $(AOIP)/rtl/,eth/eth_rx.v eth/rx_filter.v eth/rx_front.v eth/eth_rxq.v eth/rx_queues.v eth/rx_memory.v \
                audio/audio_rx.v audio/packet_in.v audio/packet_memory.v audio/flow_delay.v audio/audio_tx.v audio/tx_head_b.v audio/net_time.v) \
              $(addprefix $(AOIP)/base/sd16/rtl/audio/,level.v meter.v sample_clock.v pll_mon.v)
RTL := $(OWN_RTL) $(SHARED_RTL)

## make synth              gateware with both ports: build/gateware/top.bit
## make synth PORT_B=0     gateware, port A alone: build/gateware-a/top.bit
synth: $(OUT)/top.bit
	@grep -hE 'Max frequency for clock.*(PASS|FAIL)|TRELLIS_(FF|COMB):|DP16KD:' $(OUT)/route.log | tail -8

# The pins are those of the SoundGrid gateware, GPL-3.0-only: read from its folder when somebody builds, never copied into this one. Without the timing of AES50, which is not in this gateware.
PINS := ../fpga/board.txt
$(OUT)/top.bit: $(RTL) $(PINS) Makefile
	@mkdir -p $(OUT)
	grep -vE '^(CLOCK_TO_OUT|INPUT_SETUP) PORT "aes50[ab]_' $(PINS) > $(OUT)/pins.lpf
	yosys -q -l $(OUT)/yosys.log -p 'read_verilog -DSYNTHESIS -I$(AOIP)/rtl/eth $(RTL); chparam -set PORT_B $(PORT_B) top; synth_ecp5 -top top -json $(OUT)/top.json; stat'
	nextpnr-ecp5 --25k --package CABGA381 --speed 8 --freq 50 --seed $(SEED) --router router2 --json $(OUT)/top.json --lpf $(OUT)/pins.lpf \
	  --textcfg $(OUT)/top.config --report $(OUT)/timing.json > $(OUT)/route.log 2>&1
	ecppack --compress $(OUT)/top.config $@

## make fw                 program of the GD32, alone in the box: build/fw/fw.bin. SLOT=shared: behind the SoundGrid program, build/fw-shared/fw.bin
fw:
	$(MAKE) -C fw fw

## make fw-pack MCU_KEY=<key>      the same, packed for the bootloader with your own key
fw-pack:
	$(MAKE) -C fw fw-pack

clean:
	rm -rf $(B)

help:
	@sed -n 's/^## //p' $(MAKEFILE_LIST)

include sim/sim.mk.txt

.PHONY: synth fw fw-pack clean help
