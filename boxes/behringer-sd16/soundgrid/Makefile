# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
# SD16 firmware target: tests, simulations and embedded firmware. `make help` lists the commands.
# The bitstream itself needs ISE 14.7: `make firmware BOX=behringer-sd16 FIRMWARE=soundgrid` at the repository root.
B := build
plus1 = $(if $(filter 0,$1),1,$(if $(filter 1,$1),2,3))
REPO := ../../..
PYTHON ?= python3

help:
	@echo "make test             every test below (host and simulation)"
	@echo "make test-mac        Ethernet MAC bench"
	@echo "make test-rxq        receive queue at wire speed: limits of the ring, then random frames"
	@echo "make test-ports      change-over between ports A and B: when, and no frame of ours cut or on both"
	@echo "make test-level      digital level: trims, +18 / +24, ramps, saturation, gaps, lock"
	@echo "make test-meter      peak meters: no peak lost, whatever the cycle of the read"
	@echo "make test-aes3       AES3 transmitter of outputs 9 to 12, against a receiver"
	@echo "make test-aes-lines  outputs 9 to 12 in the audio block, with 1 to 8 beside them"
	@echo "make test-audio      audio block: packets both ways, at 8, 16 and 32 samples per packet and at 96 kHz"
	@echo "make test-cuts       digital silence inside good packets: what counts as a cut"
	@echo "make test-late       packets that come after their date: nothing old is played"
	@echo "make test-rxstat     packets lost and gaps of each received stream"
	@echo "make test-sg         SoundGrid control plane in C against the reference in tests/host/sg_reference.py"
	@echo "make test-fuzz       random traffic under the address and undefined behaviour sanitizers"
	@echo "make test-net        address, ping, web page and its requests"
	@echo "make test-rom        program memory: program and web page come out intact"
	@echo "make test-audioswitch configuration switch of the audio block: nothing cut before the switch date"
	@echo "make test-tunnel     IONIC 16 gain, 48 V, output levels, meters against the model in tests/host/test_tunnel.py"
	@echo "make test-status     the tool that asks for the status record, against the control plane in C"
	@echo "make test-gain       input gain: accuracy of every value, relays and trim in order"
	@echo "make test-mute       48 V: that input silent for 1 s, and nothing else changes"
	@echo "make test-settle     wait before a received stream is heard: what begins it, what does not"
	@echo "make test-outputs    when the outputs open: not before the converter frame sits right"
	@echo "make test-tables     losses of the received streams as LV1 reads them"
	@echo "make test-preamp     message with gain and 48 V for the original controller"
	@echo "make test-audioprog  what a set_config makes of the registers of the audio block"
	@echo "make test-servo      following the rate of the clock master"
	@echo "make test-mcu        register bus of the original controller, preamp latch"
	@echo "make test-dacspeed   speed of the DAC at 88.2 and 96 kHz"
	@echo "make test-dna        reading of the Device DNA"
	@echo "make test-mode       start-up, address from the Device DNA, LED patterns"
	@echo "make test-rxphase    fallback of the Ethernet sampling phase"
	@echo "make test-cpu        processor self-test: host signature = simulated signature"
	@echo "make test-rvc        compressed instructions: every code against the disassembler, then each form on the processor"
	@echo "make test-top        complete simulated system: gateware + firmware against a simulated controller"
	@echo "make test-top-sd8    the image of an SD8: 8 inputs, their gain, 48 V and locks"
	@echo "make test-top-no-net the image with NET=0 and AES_PINS=0, in one scenario"
	@echo "make test-adda       converter link: timing, capture instants, hand-over at every phase of the PLL (test-adda-seat alone: about 6 minutes)"
	@echo "make test-same       MDIO, both queues and the audio path beside those of the commit REF, cycle by cycle (about 10 minutes)"
	@echo "make test-conflict   packets that come in the moment in which their samples are played, with a block RAM that then gives any value"
	@echo "make test-tx-switch  transmitted streams switched off while a packet starts"
	@echo "make test-build      checks that an ISE build must pass, on excerpts of reports"
	@echo "make loop-time       cycles of the main loop and of the answers in the complete system (TIME_SCENARIO=ionic)"
	@echo "make fw              embedded firmware only (IDENTITY=D: test image; NET=0: without the web page)"
	@echo "make clean           remove build/"

test: test-sg test-net test-fuzz test-tunnel test-status test-gain test-mute test-settle test-outputs test-tables test-mode test-rxphase test-preamp test-audioprog test-audioswitch test-servo test-mac test-rxq test-ports test-level test-meter test-cuts test-rxstat test-late test-conflict test-tx-switch test-audio test-adda test-aes3 test-aes-lines test-mcu test-dacspeed test-dna test-cpu test-rom test-rvc test-build test-top test-top-sd8 test-top-no-net

test-preamp:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/preamptest tests/host/preamptest.c $(HOSTFW)
	$(PYTHON) tests/host/test_preamp.py $(B)/host/preamptest

# Programming of the audio block at the limits of the hardware (4 x 4), which are also the announced ones.
test-audioprog:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -DSG_MAX_TX=4 -DSG_MAX_RX=4 -o $(B)/host/audioprog tests/host/audioprog.c $(HOSTFW)
	$(PYTHON) tests/host/test_audioprog.py $(B)/host/audioprog

# Configuration switch of the audio block (github.com/normanalie/OpenStagebox/issues/5): every register write with its sample time.
test-audioswitch:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/audioswitch tests/host/audioswitch.c fw/audio.c $(HOSTFW)
	$(PYTHON) tests/host/test_audioswitch.py $(B)/host/audioswitch

test-servo:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/servotest tests/host/servotest.c fw/servo.c -lm
	$(PYTHON) tests/host/test_servo.py $(B)/host/servotest

test-mac:
	@mkdir -p $(B)/sim
	@for lw in 9 8; do \
	  iverilog -g2005 -DRXLW=$$lw -o $(B)/sim/tb_mac_$$lw.vvp sim/tb_mac.v rtl/eth/eth_rxq.v rtl/eth/eth_txq.v || exit 1; \
	  vvp -n $(B)/sim/tb_mac_$$lw.vvp | tee $(B)/sim/tb_mac_$$lw.log; \
	  grep -q '^OK' $(B)/sim/tb_mac_$$lw.log || exit 1; \
	done

# Same queue parameters as rtl/top.v, without and with NET (IPv4 for the web page).
test-rxq:
	@mkdir -p $(B)/rxq
	@for net in 0 1; do \
	  iverilog -g2005 -DNET=$$net -o $(B)/rxq/tb$$net.vvp sim/tb_rxq.v rtl/eth/eth_rxq.v || exit 1; \
	  (cd $(B)/rxq && vvp -n tb$$net.vvp | tee tb$$net.log); \
	  grep -q '^OK' $(B)/rxq/tb$$net.log || exit 1; \
	done

# Gateware rebuilt for speed beside that of the commit REF, on the same random and damaged traffic: each output the same in each cycle.
# REF: the commit with the sources of 1.3.0. Not part of `make test`: it needs the history, and an intended change makes it fail.
REF ?= a5c347b
SAME := $(B)/same
SAME_AUDIO := rtl/audio/play_bank.v rtl/audio/jitter_ram.v rtl/audio/cut_watch.v rtl/audio/level.v rtl/audio/meter.v rtl/audio/rx_stat.v rtl/eth/eth_rxq.v
test-same: test-same-mdio_poll test-same-eth_rxq test-same-eth_txq test-same-audio
test-same-%:
	@mkdir -p $(SAME)
	@f=$$(ls rtl/*/$*.v); git show $(REF):./$$f | sed 's/^module $*/module old_$*/' > $(SAME)/old_$*.v; \
	case $* in audio) sets="1:-DDIV=363 2:-DDIV=333 3:-DDIV=181 4:-DDIV=167"; more="$(SAME_AUDIO)";; \
	  eth_rxq) sets="1: 2:-Ptb_eth_rxq_same.NET=0 3:-Ptb_eth_rxq_same.LW=9";; eth_txq) sets="1: 2: 3:";; *) sets="1:";; esac; \
	for v in $$sets; do o=$(SAME)/$*$${v%%:*}; \
	  iverilog -g2005 -DSIM -DSEED=$${v%%:*} -DFRAMES=1500 $${v#*:} -o $$o.vvp sim/same/tb_$*.v $(SAME)/old_$*.v $$f $$more || exit 1; \
	  vvp -n $$o.vvp > $$o.log & done; wait; \
	for v in $$sets; do cat $(SAME)/$*$${v%%:*}.log; grep -q '^OK' $(SAME)/$*$${v%%:*}.log || exit 1; done

# Choice of the port, A or B: when, in which network, and no frame of ours cut or on both.
test-ports:
	@mkdir -p $(B)/ports
	iverilog -g2005 -DSIM -o $(B)/ports/tb.vvp sim/tb_port_select.v rtl/eth/port_select.v rtl/eth/sg_listen.v
	cd $(B)/ports && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/ports/tb.log

# Digital level and loss counters, each alone.
test-level:
	@mkdir -p $(B)/level
	iverilog -g2005 -DSIM -o $(B)/level/tb.vvp sim/tb_level.v rtl/audio/level.v
	cd $(B)/level && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/level/tb.log

test-rxstat:
	@mkdir -p $(B)/rxstat
	iverilog -g2005 -DSIM -o $(B)/rxstat/tb.vvp sim/tb_rx_stat.v rtl/audio/rx_stat.v
	cd $(B)/rxstat && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/rxstat/tb.log

test-cuts:
	@mkdir -p $(B)/cuts
	iverilog -g2005 -DSIM -o $(B)/cuts/tb.vvp sim/tb_cut_watch.v rtl/audio/cut_watch.v
	cd $(B)/cuts && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/cuts/tb.log

test-meter:
	@mkdir -p $(B)/meter
	iverilog -g2005 -DSIM -o $(B)/meter/tb.vvp sim/tb_meter.v rtl/audio/meter.v
	cd $(B)/meter && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/meter/tb.log

# Jitter buffer: packets after their date, dates that are not multiples of the packet size.
test-late:
	@mkdir -p $(B)/late
	iverilog -g2005 -DSIM -o $(B)/late/tb.vvp sim/tb_late.v $(AUDIO) rtl/eth/eth_rxq.v
	cd $(B)/late && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/late/tb.log

# Packets that come while their samples are played or their slots emptied, with a memory that then gives any value; HARSH: also in what was read before.
test-conflict:
	@mkdir -p $(B)/conflict
	@for h in SOFT HARSH; do o=$(B)/conflict/$$h; \
	  iverilog -g2005 -DSIM -D$$h -DTIMES=160 -o $$o.vvp sim/tb_conflict.v $(filter-out rtl/audio/jitter_ram.v,$(AUDIO)) sim/jitter_ram_conflict.v || exit 1; \
	  vvp -n $$o.vvp | tee $$o.log; grep -q '^OK' $$o.log || exit 1; done

# Transmitted streams switched off in the cycle in which a packet starts, the settings arriving bit by bit.
test-tx-switch:
	@mkdir -p $(B)/txswitch
	iverilog -g2005 -DSIM -o $(B)/txswitch/tb.vvp sim/tb_tx_switch.v $(AUDIO) 2>/dev/null
	cd $(B)/txswitch && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/txswitch/tb.log

AUDIO := rtl/audio/audio.v rtl/audio/play_bank.v rtl/audio/jitter_ram.v rtl/audio/cut_watch.v rtl/audio/level.v rtl/audio/meter.v rtl/audio/rx_stat.v
# Audio bench at 8, 16 and 32 samples per packet (LG = 0, 1, 2), then with sizes mixed per stream
# (stream 0 and reception at 16 or 8, the other transmitted streams at other sizes).
test-audio: test-audio-0 test-audio-1 test-audio-2 test-audio-mix test-audio-96k
# 96 kHz: everything at 8, 16 or 32, then the clock stream at 8 beside packets of 32 (rounds queue up).
test-audio-96k:
	@set -e; for v in "0 0" "1 1" "2 2" "2 0"; do set -- $$v; d=$(B)/audio96_$$1$$2; mkdir -p $$d; \
	  iverilog -g2005 -DSIM -DK96 -DLG=$$1 -DLG3=$$2 -o $$d/tb.vvp sim/tb_audio.v $(AUDIO) rtl/eth/eth_rxq.v; \
	  (cd $$d && vvp -n tb.vvp > /dev/null); \
	  a=$$((8 << $$1)); echo "--- 96 kHz, $$a samples, clock stream $$((8 << $$2))"; \
	  $(PYTHON) tests/sim/test_audio.py $$d $$a,$$a,$$a,$$((8 << $$2)) 96; done
test-audio-mix:
	@mkdir -p $(B)/audiomix1 $(B)/audiomix2
	iverilog -g2005 -DSIM -DLG=1 -DLG1=2 -DLG2=0 -DLG3=2 -o $(B)/audiomix1/tb.vvp sim/tb_audio.v $(AUDIO) rtl/eth/eth_rxq.v
	cd $(B)/audiomix1 && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audiomix1 16,32,8,32
	iverilog -g2005 -DSIM -DLG=0 -DLG1=2 -DLG2=2 -DLG3=2 -o $(B)/audiomix2/tb.vvp sim/tb_audio.v $(AUDIO) rtl/eth/eth_rxq.v
	cd $(B)/audiomix2 && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audiomix2 8,32,32,32
test-audio-%:
	@mkdir -p $(B)/audio$*
	iverilog -g2005 -DSIM -DLG=$* -o $(B)/audio$*/tb.vvp sim/tb_audio.v $(AUDIO) rtl/eth/eth_rxq.v
	cd $(B)/audio$* && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audio$* $(word $(call plus1,$*),8 16 32)

test-adda:
	@mkdir -p $(B)/adda
	iverilog -g2005 -DSIM -o $(B)/adda/tb.vvp sim/tb_adda.v sim/converters.v rtl/audio/adda.v
	cd $(B)/adda && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/adda/tb.log
	$(MAKE) test-adda-seat

# Seat of the converter frame, for every phase of the PLL: rate, step of the phase in ns; then with a PLL that wanders.
# With -DNOSEAT the bench shows what happens without a request.
test-adda-seat:
	@mkdir -p $(B)/seat
	@set -e; for v in "48000 20" "96000 20" "44100 40" "88200 40" "48000 100 -DWANDER" "96000 100 -DWANDER" \
	                  "44100 200 -DWANDER" "88200 200 -DWANDER"; do set -- $$v; o=$(B)/seat/$$1$$3; \
	  iverilog -g2005 -DSIM -DFS=$$1 -DSTEP=$$2 $$3 -o $$o.vvp sim/tb_adda_seat.v sim/converters.v rtl/audio/adda.v rtl/audio/sample_clock.v; \
	  echo "--- $$1 Hz, steps of $$2 ns $$3"; vvp -n $$o.vvp | tee $$o.log; grep -q '^OK' $$o.log; done

# AES3 transmitter of outputs 9 to 12, at every rate, with a receiver that only gets the times of the edges.
# Then the samples announced at every awkward moment of the frame, and a change of rate in the middle.
test-aes3:
	@set -e; run() { d=$(B)/aes3_$$1_$$2_$$3; mkdir -p $$d; echo "--- AES3 at $$1 Hz, then $$2, samples at cycle $$3 of the frame"; \
	  iverilog -g2005 -DSIM -DRATE=$$1 -DNEWRATE=$$2 -DPHASE=$$3 -o $$d/tb.vvp sim/tb_aes3.v rtl/audio/aes3_tx.v; \
	  (cd $$d && vvp -n tb.vvp | tee tb.log); grep -q '^OK' $$d/tb.log; $(PYTHON) tests/sim/test_aes3.py $$d $$1 $$2; }; \
	for r in 44100 48000 88200 96000; do run $$r $$r 100; done; \
	for p in 0 3 255 260 480 505 510; do run 48000 48000 $$p; run 96000 96000 $$p; done; \
	run 48000 96000 100; run 88200 44100 100

# Outputs 9 to 12 through the audio block, with streams of 10 + 2 and of 12 channels.
test-aes-lines:
	@mkdir -p $(B)/aeslines
	@set -e; for v in "-DLG=2" "-DLG=1" "-DLG=2 -DHI" "-DLG=1 -DHI"; do d=$(B)/aeslines; echo "--- $$v"; \
	  iverilog -g2005 -DSIM $$v -o $$d/tb.vvp sim/tb_aes_lines.v $(AUDIO) rtl/eth/eth_rxq.v; \
	  (cd $$d && vvp -n tb.vvp | tee tb.log); grep -q '^OK' $$d/tb.log; done

test-mcu:
	@mkdir -p $(B)/mcu
	@set -e; for n in 144 72; do echo "--- chain of $$n bits"; \
	  iverilog -g2005 -DSIM -DCHAIN=$$n -o $(B)/mcu/tb.vvp sim/tb_mcu.v rtl/mcu/mcu_bus.v; \
	  (cd $(B)/mcu && vvp -n tb.vvp | tee tb.log); grep -q '^OK' $(B)/mcu/tb.log; done

# Speed mode of the DAC: the SPI frames bit by bit, when they are sent and when they are not.
test-dacspeed:
	@mkdir -p $(B)/dacspeed
	iverilog -g2005 -DSIM -o $(B)/dacspeed/tb.vvp sim/tb_dac_speed.v sim/converters.v rtl/mcu/dac_speed.v
	cd $(B)/dacspeed && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/dacspeed/tb.log

test-dna:
	@mkdir -p $(B)/dna
	iverilog -g2005 -DSIM -o $(B)/dna/tb.vvp sim/tb_dna.v rtl/dna.v
	cd $(B)/dna && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/dna/tb.log

CPU := rtl/cpu/rv32i.v rtl/cpu/rvc_expand.v rtl/cpu/prog_rom.v
test-cpu:
	@mkdir -p $(B)/cputest
	$(MAKE) -s -C fw B=../$(B)/cputest NET=0 SRC=../tests/cpu/cputest.c
	cc -O1 -o $(B)/cputest/host tests/cpu/cputest.c
	cd $(B)/cputest && iverilog -g2005 -o tb.vvp ../../sim/tb_cpu.v ../../rtl/soc.v ../../rtl/audio/sample_clock.v $(addprefix ../../,$(CPU))
	@h=$$($(B)/cputest/host); c=$$(cd $(B)/cputest && vvp -n tb.vvp | grep -E '^[0-9a-f]{8}$$'); \
	 echo "host signature $$h, simulated core $$c"; [ "$$h" = "$$c" ]
	@# The same program in the last 2 KB of the memory, code and constants.
	@mkdir -p $(B)/cputop
	$(MAKE) -s -C fw B=../$(B)/cputop NET=0 START=../tests/cpu/start_top.S SRC=../tests/cpu/cputest.c
	@h=$$($(B)/cputest/host); c=$$(cd $(B)/cputop && vvp -n ../cputest/tb.vvp | grep -E '^[0-9a-f]{8}$$'); \
	 echo "in the last 2 KB: host signature $$h, simulated core $$c"; [ "$$h" = "$$c" ]

# The program and the web page out of the memory that holds both.
test-rom:
	@mkdir -p $(B)/rom
	$(MAKE) -s -C fw B=../$(B)/rom NET=1
	iverilog -g2005 -o $(B)/rom/tb.vvp sim/tb_prog_rom.v rtl/cpu/prog_rom.v
	cd $(B)/rom && vvp -n tb.vvp
	$(PYTHON) tests/sim/prog_rom.py $(B)/rom

# Every compressed code through the expander, then a program that uses each form, at every place in a word, on the processor:
# it says OK, C.EBREAK stops it, and the bench has seen every way of fetching an instruction.
test-rvc:
	@mkdir -p $(B)/rvc
	iverilog -g2005 -o $(B)/rvc/expand.vvp sim/tb_rvc_expand.v rtl/cpu/rvc_expand.v
	cd $(B)/rvc && vvp -n expand.vvp
	cross=$$($(MAKE) -s --no-print-directory -C fw cross) && $(PYTHON) tests/cpu/test_rvc_expand.py $(B)/rvc/expanded.txt $$cross
	$(MAKE) -s -C fw B=../$(B)/rvc NET=0 START=../tests/cpu/rvctest.S SRC=
	iverilog -g2005 -o $(B)/rvc/tb.vvp sim/tb_cpu.v rtl/soc.v rtl/audio/sample_clock.v $(CPU)
	cd $(B)/rvc && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK processor stopped, .*ir=00100073$$' $(B)/rvc/tb.log && grep -q '^fetches 11111111$$' $(B)/rvc/tb.log

# The option NET: on if nothing is said, only the value 1 keeps it on, and the two programs are not taken for each other.
test-build:
	@for v in 0 no ''; do $(MAKE) -n -B -C fw NET=$$v | awk '/DNET/ { on = 1 } /build\/fw-no-net\/fw.elf/ { own = 1 } END { exit on || !own }' || \
	  { echo "NET=$$v: not off, or not in its folder"; exit 1; }; done
	@env -u NET $(MAKE) -n -B -C fw | grep -q 'DNET.*build/fw/fw.elf' || { echo "NET is not on by default"; exit 1; }
	sh ise/test_check_reports.sh

SEEDS ?= 1 2 3 4 5
HOSTFW := fw/sg.c fw/sg_config.c fw/sg_tables.c fw/sg_preamp.c fw/sg_gain.c fw/sg_mute.c fw/sg_status.c fw/identity.c fw/servo.c fw/util.c
test-sg:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	@for id in D IONIC; do \
	  for s in $(SEEDS); do $(PYTHON) tests/host/test_sg.py $(B)/host/sgtest $$id $$s || exit 1; done; \
	done
	$(PYTHON) tests/host/test_rate_change.py $(B)/host/sgtest
	cc -O1 -Wall -Wextra -Werror -Ifw -DSG_MAX_TX=1 -DSG_MAX_RX=1 -o $(B)/host/sgtest_1x1 tests/host/sgtest.c $(HOSTFW) -lm
	@for s in $(SEEDS); do SG_MAX_TX=1 SG_MAX_RX=1 $(PYTHON) tests/host/test_sg.py $(B)/host/sgtest_1x1 IONIC $$s || exit 1; done

# Every gain of the panel, with relays that move late: accuracy, and no level above both gains on the way.
test-gain:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/gaintest tests/host/gaintest.c fw/sg_gain.c fw/sg_mute.c -lm
	$(B)/host/gaintest

# Silence of an input around a switch of its 48 V: the same commands with and without it.
test-mute:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	$(PYTHON) tests/host/test_mute.py $(B)/host/sgtest

# Wait before a received stream is heard: what begins it, what does not, and that it ends.
test-settle:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/settletest tests/host/settletest.c fw/settle.c
	$(B)/host/settletest

# When the outputs open: not before the converter frame sits right, at power-up too.
test-outputs:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/outputstest tests/host/outputstest.c fw/settle.c
	$(B)/host/outputstest

# Losses of each received stream in stream.get_rx_status, byte by byte.
test-tables:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	$(PYTHON) tests/host/test_tables.py $(B)/host/sgtest

# IONIC gateways against the model of tests/host/test_tunnel.py; rates and build string of the operating modes.
test-tunnel:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	$(PYTHON) tests/host/test_tunnel.py $(B)/host/sgtest
	cc -O1 -Wall -Wextra -Werror -Ifw -DBOX_SD8 -o $(B)/host/sgtest_sd8 tests/host/sgtest.c $(HOSTFW) -lm
	INPUTS=8 $(PYTHON) tests/host/test_tunnel.py $(B)/host/sgtest_sd8

# tools/diagnostics/sd16_status.py asks this firmware for its record; no network.
test-status:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	$(PYTHON) tests/host/test_status.py $(B)/host/sgtest

# Random traffic under the sanitizers: nothing read or written out of place, no frame too long, every call returns.
FUZZ_SEEDS ?= 1 2 3
test-fuzz:
	@mkdir -p $(B)/host
	cc -g -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -Ifw -o $(B)/host/fuzz tests/host/fuzz.c fw/audio.c $(HOSTFW) -lm
	@for s in $(FUZZ_SEEDS); do $(B)/host/fuzz $$s 300000 || exit 1; done

# Web page and the IPv4 under it: wrong and cut frames, DHCP, losses and repetitions, random frames, all under the sanitizers.
NETFW := fw/peaks.c fw/events.c fw/event_watch.c fw/net.c fw/net_arp.c fw/net_dhcp.c fw/net_linklocal.c fw/net_choice.c fw/net_tcp.c fw/web.c fw/web_api.c fw/web_state.c fw/web_number.c fw/crc32.c
test-net:
	@mkdir -p $(B)/net
	$(PYTHON) ../web/test_deflate.py
	$(PYTHON) ../web/test_pack_page.py
	$(PYTHON) ../web/test_hold.py fw/web/soundgrid.txt
	$(PYTHON) ../web/pack_page.py fw/web/soundgrid.txt $(B)/net/web_page.h $(B)/net/web_page.bin
	cc -g -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -DNET -Ifw -I$(B)/net -o $(B)/net/nettest tests/host/nettest.c $(NETFW) $(HOSTFW) -lm
	$(PYTHON) tests/host/test_net.py $(B)/net/nettest
	$(PYTHON) tests/host/test_net_choice.py $(B)/net/nettest
	$(PYTHON) tests/host/test_web.py $(B)/net/nettest
	$(PYTHON) tests/host/test_web_api.py $(B)/net/nettest
	$(PYTHON) tests/host/test_events.py $(B)/net/nettest
	cc -g -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -DBOX_SD8 -DNET -Ifw -I$(B)/net -o $(B)/net/nettest_sd8 tests/host/nettest.c $(NETFW) $(HOSTFW) -lm
	$(PYTHON) tests/host/test_inputs.py $(B)/net/nettest_sd8

# Operating mode from the start-up, address from the Device DNA, LED patterns.
test-mode:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/fwtest tests/host/fwtest.c fw/mode.c fw/crc32.c fw/led.c fw/rxphase.c $(HOSTFW)
	$(PYTHON) tests/host/test_mode.py $(B)/host/fwtest

# Sampling phase of the Ethernet reception, when nothing is heard with the first one.
test-rxphase:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/fwtest_rx tests/host/fwtest.c fw/mode.c fw/crc32.c fw/led.c fw/rxphase.c $(HOSTFW)
	$(PYTHON) tests/host/test_rxphase.py $(B)/host/fwtest_rx

RTL := rtl/top.v rtl/soc.v $(CPU) rtl/eth/rmii_in.v rtl/eth/port_select.v rtl/eth/sg_listen.v rtl/eth/eth_rxq.v rtl/eth/eth_txq.v rtl/eth/mdio_poll.v \
       rtl/mcu/mcu_bus.v rtl/mcu/dac_speed.v rtl/mcu/uart_log.v rtl/dna.v rtl/audio/sample_clock.v rtl/audio/pll_mon.v $(AUDIO) rtl/audio/adda.v rtl/audio/aes3_tx.v
TOPSIM := sim/tb_top.v sim/two_ports.v sim/converters.v sim/phy_model.v
# PHY_NS=6.5: another delay of the RMII clock to the PHY, 8.3 ns if not given. TOP_DEFS: more definitions for the bench.
# BOX=sd8: program and gateware of an SD8, 8 inputs and a chain of 72 bits; not for the scenarios of web.py and ports.py, which name inputs above 8.
# NET=0: program and gateware without the web page, and without its scenarios. AES_PINS=0: without the pads of the digital outputs.
NET ?= 1
AES_PINS ?= 1
override NET := $(filter 1,$(NET))
BOX ?= sd16
INPUTS := $(if $(filter sd8,$(BOX)),8,16)
TOP := top$(if $(filter sd8,$(BOX)),-sd8)$(if $(NET),,-no-net)
TOP_SCENARIOS ?= $(if $(NET),web web-far setup) ionic ionic-9-16 locked late-safe late-1-8 late-9-16 moved-safe bumped switch-safe controller-silent no-dna phases hears-nothing drift ports ports-settle ports-slave ports-safe ports-foreign ports-b config-switch role restart clock-stream resume rates recorder aes
# Delays shortened for the simulation: controller silent, switch stable, flashes of the mode, activation, mute
# around a change of rate, wait before a stream is heard (longer than from a change of rate
# to the configuration that follows it, as on the unit) and the stop that begins it, nothing received (shown first, then another sampling phase), silence of an input whose 48 V
# is switched (the ramp to zero takes 11 ms).
TOP_FWDEFS := -DMCU_TIMEOUT_MS=6 -DSEL_STABLE_MS=2 -DMODE_FLASH_MS=2 -DACTIVATE_LEAD=512 -DPAUSE_MS=4 -DSEAT_STILL_MS=4 -DSEAT_MAX_MS=12 -DSETTLE_MS=24 -DSTOP_MS=8 -DDEAF_MS=40 -DRXPHASE_MS=90 -DMUTE_MS=14
test-top: $(if $(NET),test-net)
	@mkdir -p $(B)/$(TOP) $(B)/host
	$(MAKE) -s -C fw BOX=$(BOX) B=../$(B)/$(TOP) FWDEFS="$(TOP_FWDEFS)$(if $(NET), -DNET_SECOND_MS=2)" NET=$(NET)
	cc -O1 -Ifw $(if $(filter sd8,$(BOX)),-DBOX_SD8) -o $(B)/host/sgtest_top tests/host/sgtest.c $(HOSTFW) -lm
	@for sc in $(TOP_SCENARIOS); do \
	  echo "--- scenario $$sc"; \
	  mkdir -p $(B)/$(TOP)/$$sc && cp $(B)/$(TOP)/fw.hex $(B)/$(TOP)/fw1.hex $(B)/$(TOP)/fw2.hex $(B)/$(TOP)/fw3.hex $(B)/$(TOP)/$$sc/ || exit 1; \
	  INPUTS=$(INPUTS) $(PYTHON) tests/sim/test_top.py prepare $(B)/$(TOP)/$$sc $$sc || exit 1; \
	  iverilog -g2005 -DSIM -DNET=$(if $(NET),1,0) -DINPUTS=$(INPUTS) $(if $(filter 0,$(AES_PINS)),-DAES_PINS_OFF) $(if $(PHY_NS),-DPHY_NS=$(PHY_NS)) $(TOP_DEFS) $$($(PYTHON) tests/sim/test_top.py defines $$sc) -s tb_top -o $(B)/$(TOP)/$$sc/tb.vvp $(TOPSIM) $(RTL) || exit 1; \
	  (cd $(B)/$(TOP)/$$sc && vvp -n tb.vvp) || exit 1; \
	  INPUTS=$(INPUTS) NET=$(NET) AES_PINS=$(AES_PINS) $(PYTHON) tests/sim/test_top.py check $(B)/$(TOP)/$$sc $$sc $(B)/host/sgtest_top || exit 1; \
	done

# The image without the web page and without the pads of the digital outputs still builds, and answers as before.
test-top-no-net:
	$(MAKE) test-top NET=0 AES_PINS=0 TOP_SCENARIOS=ionic

# The SD8: every scenario in which its inputs, its preamps or their locks play a part, and the digital outputs.
test-top-sd8:
	$(MAKE) test-top BOX=sd8 TOP_SCENARIOS="ionic ionic-9-16 locked switch-safe late-safe moved-safe bumped rates recorder aes"

# Not a test: cycles of the main loop and of the answers, to compare two versions. One scenario of test-top.
TIME_SCENARIO ?= ionic
loop-time:
	$(MAKE) test-top TOP_SCENARIOS=$(TIME_SCENARIO)
	iverilog -g2005 -DSIM -DNET=$(if $(NET),1,0) $$($(PYTHON) tests/sim/test_top.py defines $(TIME_SCENARIO)) -s tb_top -s loop_time \
	  -o $(B)/$(TOP)/$(TIME_SCENARIO)/time.vvp sim/loop_time.v $(TOPSIM) $(RTL)
	cd $(B)/$(TOP)/$(TIME_SCENARIO) && vvp -n time.vvp && sort -k1,1 -k2n times.txt | awk ' \
	  function show() { if (n) printf "%s: %d, cycles min %d, median %d, mean %d, max %d\n", kind, n, t[1], t[int((n + 1) / 2)], sum / n, t[n] } \
	  $$1 != kind { show(); kind = $$1; n = sum = 0 } { t[++n] = $$2; sum += $$2 } END { show() }'

fw:
	$(MAKE) -C fw

clean:
	rm -rf build

.PHONY: test-top-sd8 help test test-audio test-level test-meter test-cuts test-rxstat test-late test-servo test-sg test-net test-fuzz test-tunnel test-status test-gain test-mute test-settle test-outputs test-tables test-mode test-rxphase test-top test-top-no-net test-aes3 test-aes-lines test-mac test-rxq test-ports test-cpu test-rom test-rvc test-build loop-time fw clean
