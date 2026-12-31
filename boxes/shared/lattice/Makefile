# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Gateware for the boxes with a Lattice LFE5U-25F, whose original controller stays in. Yosys, nextpnr and Trellis; nothing here writes to a box.
#   BOX=sd16|sd8|...   revision B of the box. Its channels and names: ../lineup/<box>.h. Its board: boards/<box>.mk.txt, which says
#     BOARD           boards/$(BOARD).v with the module `board`, .lpf.txt with its balls, and .original.txt with the balls that the original image uses
#     BOARD_V         optional: the file of the module `board`, where another FPGA has the same one
#     BOARD_MAIN      optional: boards/$(BOARD_MAIN).lpf.txt, balls that this board has in common with others
#     BOARD_FWDEFS    what the program must not offer or do on this board: BOX_RATES, BOX_PREAMPS_OFF (box.h of each firmware); boards/lattice_board.mk.txt adds what holds for all of them
#     BOARD_LEVELS    balls that must stand at a fixed level, whatever happens: an image without them is refused
#     BOARD_DEFINES   optional: more definitions for the gateware, MCU_PLL=... (head of top.v), without -D
#     BOARD_RTL       optional: sources that only this board needs. BOARD_WITHOUT: names of shared sources that they replace
#     BOARD_KINDS     optional: the kinds of firmware that exist for it, if not both
#   KIND=aoip|soundgrid
#     first-test      or the test image without audio, for the boards that ../first-test/boards has: network, page, PLL and the bus of the controller. Module `board` and BOARD_LEVELS come from
#                     there; the balls, the network chips, and what the box is, from here. Its tests: make -C ../first-test test
#   UNIT=n             1 to 255: the number of this unit among those of one network (rtl/xilinx_parts.v, DNA_PORT). Each needs an image of its own
BOX ?= sd16
include ../lineup/box.mk.txt
BOARDS := $(filter $(LINEUP_BOXES),$(patsubst boards/%.mk.txt,%,$(wildcard boards/*.mk.txt)))
ifeq ($(filter $(BOX),$(BOARDS)),)
$(error no Lattice board for $(BOX) yet, only for $(BOARDS))
endif
KIND ?= aoip
ifeq ($(filter $(KIND),aoip soundgrid first-test),)
$(error KIND is aoip, soundgrid or first-test)
endif
UNIT ?= 1
ifneq ($(words $(UNIT)) $(words $(filter $(UNIT),$(shell seq 1 255))),1 1)
$(error UNIT is 1 to 255)
endif
include boards/$(BOX).mk.txt
BOARD_KINDS ?= aoip soundgrid
FIRST := ../first-test
FIRST_KIND := $(if $(wildcard $(FIRST)/boards/$(BOARD).v),first-test)
ifeq ($(filter $(KIND),$(BOARD_KINDS) $(FIRST_KIND)),)
$(error no $(KIND) for $(BOX) yet, only $(BOARD_KINDS) $(FIRST_KIND))
endif
NO_AUDIO := $(filter first-test,$(KIND))
ifneq ($(NO_AUDIO),)
include $(FIRST)/without_audio.mk.txt $(FIRST)/boards/$(BOARD).mk.txt
BOARD_V := $(FIRST)/boards/$(BOARD).v
endif
BOARD_V ?= boards/$(BOARD).v
export BOARD_FWDEFS
OF_UNIT := $(if $(filter-out 1,$(UNIT)),-unit$(UNIT))
B ?= build/$(BOX)-b-$(KIND)$(OF_UNIT)
SEED ?= 1
AOIP := ../../behringer-sd16/aoip
# The gateware of the test image is that of AoIP with NO_AUDIO.
SOURCES := $(if $(NO_AUDIO),aoip,$(KIND))
SRC := ../../behringer-sd16/$(SOURCES)
IMAGE := $(B)/$(call box,FOLDER)-b-$(KIND)$(OF_UNIT).bit
LPF := $(patsubst %,boards/%.lpf.txt,$(BOARD_MAIN)) boards/$(BOARD).lpf.txt
# None of these boards has the digital outputs: they would leave through the ULTRANET sockets, which nobody has measured.
# The test image has no stereo converters either: of the box it takes only what the controller wants to read.
DEFINES := -DAES_PINS_OFF $(if $(NO_AUDIO),-DNO_AUDIO $(filter -DBUS_VERSION=%,$(BOX_V)),$(filter-out -DAES_PINS_OFF,$(BOX_V))) -DUNIT=$(UNIT) $(addprefix -D,$(BOARD_DEFINES))
# What a box adds and leaves out is another list for each kind (../lineup/box.mk.txt).
OF_KIND := $(if $(filter soundgrid,$(KIND)),_SOUNDGRID)
# Every source of the SD16 but those that rtl/ or the board replaces. Those of AoIP lie in two folders, and its own win.
OWN := $(if $(filter aoip,$(SOURCES)),rmii_in.v eth_txq.v,rmii_in.v)
NAMES := $(filter-out $(OWN) $(BOARD_WITHOUT) $(BOX_RTL_WITHOUT$(OF_KIND)) $(NO_AUDIO_WITHOUT),$(patsubst "%",%,$(filter "%",$(shell cat $(SRC)/ise/top.prj))))
FOLDERS := $(SRC)/rtl $(if $(filter aoip,$(SOURCES)),$(AOIP)/base/sd16/rtl)
find_one = $(firstword $(foreach f,$(FOLDERS),$(shell find $(f) -name $(1))))
RTL := $(abspath rtl/xilinx_parts.v $(addprefix rtl/,$(OWN)) $(BOARD_V) $(BOARD_RTL) $(if $(NO_AUDIO),,$(BOX_RTL_MORE$(OF_KIND))) $(foreach n,$(NAMES),$(call find_one,$(n))))
# A box without a chain of preamps at the FPGA keeps the length of the SD16, which its board locks.
CHAIN := $(if $(filter-out 0,$(BOX_CHAIN)),chparam -set CHAIN $(BOX_CHAIN) board;)
# B lies in this folder: the Makefile of the program takes it from its own place.
FW := $(if $(NO_AUDIO),$(MAKE) -C $(FIRST)/fw BOX=$(BOX)-b B=../../lattice/$(B)/fw,$(if $(filter aoip,$(KIND)),$(MAKE) -C $(AOIP) fw BOX=$(BOX) B=../../shared/lattice/$(B),$(MAKE) -C $(SRC)/fw BOX=$(BOX) B=../../../shared/lattice/$(B)/fw))

## make image BOX=sd16 KIND=aoip   program, gateware and image, checked: build/<box>-b-<kind>/<box>-b-<kind>.bit. KIND=first-test: the test image without audio, for SD8, SD16 and DL8
image: $(B)/checked.txt
	@grep -hE 'Max frequency for clock|TRELLIS_COMB:|TRELLIS_FF:|DP16KD:' $(B)/route.log | tail -8
	@cat $<

# Asked every time: the program is made of many files, and its own Makefile knows them. The gateware is built again only when the memories have changed.
$(B)/fw.sum: FORCE
	@mkdir -p $(B)
	$(FW)
	@cat $(B)/fw/fw*.hex | cksum | cmp -s - $@ || cat $(B)/fw/fw*.hex | cksum > $@
FORCE:

# What is written into the text of an image before it is packed: whose it is, and the 3.3 V of the bank of the crystal and of the PLL clock (J20, J19), which all originals have and which the tools
# leave out because the bank has no output. A tile that is not in the text is put behind it; one that is there without the setting gets it. check/image_check.py wants all seven banks.
BANK_2 := .tile MIB_R1C72:BANKREF2A
MARKED = NR == 1 { print; print "\n.comment ATSB $(call box,FOLDER) revision B $(KIND) unit $(UNIT)"; next } \
	/^\./ { inside = $$0 == "$(BANK_2)"; if (inside) { print; print "enum: BANK.VCCIO 3V3"; set = 1; next } } \
	inside && /BANK.VCCIO/ { next } \
	{ print } \
	END { if (!set) print "\n$(BANK_2)\nenum: BANK.VCCIO 3V3" }

# yosys sets every port of a block RAM to READBEFOREWRITE, and the guide of the chip (FPGA-TN-02204, A.4) has that mode for 9, 18 and 36 bits only. The memories of a box with 32 inputs have ports of
# 4 bits: those keep their output during a write (NORMAL, for every width). Nothing in the gateware reads there what it writes in the same cycle; make -C netlist compare would show it.
NARROW_RAM := $(foreach p,A B,$(foreach w,1 2 4,setparam -set WRITEMODE_$p \"NORMAL\" t:DP16KD r:DATA_WIDTH_$p=$w %i;))

# The named image of an earlier build goes out of the way first: only a checked one has the name of its box.
$(B)/top.bit: $(RTL) $(LPF) $(wildcard boards/$(BOARD).*) $(filter boards/% ../xilinx/% $(FIRST)/%,$(MAKEFILE_LIST)) $(if $(NO_AUDIO),$(wildcard $(FIRST)/boards/*.v)) $(LINEUP)/$(BOX).h $(LINEUP)/box.mk.txt $(B)/fw.sum Makefile
	@test ! -e $(IMAGE) || mv -f $(IMAGE) $(B)/previous.bit
	cp $(B)/fw/fw*.hex $(B)/
	cat $(LPF) > $(B)/board.lpf
	cd $(B) && yosys -q -l yosys.log -p "read_verilog -DSYNTHESIS $(DEFINES) -I$(abspath $(AOIP)/rtl/eth) $(if $(NO_AUDIO),-I$(abspath $(FIRST)/boards)) $(RTL); $(CHAIN) synth_ecp5 -top board; $(NARROW_RAM) write_json top.json; stat"
	cd $(B) && nextpnr-ecp5 --25k --package CABGA381 --speed 8 --freq 100 --seed $(SEED) --router router2 --json top.json --lpf board.lpf \
	  --textcfg top.config --report timing.json > route.log 2>&1
	awk '$(MARKED)' $(B)/top.config > $(B)/marked.config
	ecppack --compress $(B)/marked.config $@

$(B)/checked.txt: $(B)/top.bit $(wildcard check/*.py)
	python3 -B check/image_check.py $(B)/top.bit $(B)/top.json $(B)/board.lpf boards/$(BOARD).original.txt $(BOARD_LEVELS) > $(B)/check.log || { cat $(B)/check.log; exit 1; }
	python3 -B check/whose_image.py $(B)/top.bit $(BOX) $(KIND) $(UNIT) >> $(B)/check.log || { cat $(B)/check.log; exit 1; }
	cp $(B)/top.bit $(IMAGE)
	mv -f $(B)/check.log $@

# More tests of parts, each a target of that file named in PARTS_TESTS. Before the rule of `test`, which wants their names when it is read.
-include sim/parts_test.mk.txt

## make test               the parts of rtl/ that replace one of the SD16, each against that one; the lines to stereo converters; the check of the images
##                         and the models and tools of netlist/, which compare a finished image with its sources, some minutes
test: test-rmii_in test-eth_txq test-stereo_out test-check $(PARTS_TESTS) test-netlist
test-netlist:
	$(MAKE) -C netlist test
test-stereo_out:
	@mkdir -p build/test
	@set -e; for v in "4 44100" "4 48000" "4 48000 -DSTEREO_ORDER=75643120" "8 48000" "4 88200" "8 96000"; do set -- $$v; \
	  iverilog -g2005 -DLINES=$$1 -DFS=$$2 $$3 -o build/test/stereo_out ../audio/stereo_out_tb.v ../audio/stereo_out.v; \
	  vvp -n build/test/stereo_out > build/test/stereo_out.txt; grep -v finish build/test/stereo_out.txt; grep -q '^OK' build/test/stereo_out.txt; done
test-check:
	python3 -B check/test_image_check.py
	python3 -B check/test_whose_image.py
	python3 -B check/test_boards.py
	python3 -B $(FIRST)/boards/test_boards.py
test-%:
	@mkdir -p build/test
	sed 's/^module $* /module $*_old /' $(AOIP)/base/sd16/rtl/eth/$*.v > build/test/$*_old.v
	iverilog -g2005 -DSIM -I$(AOIP)/rtl/eth -o build/test/$* sim/$*_tb.v sim/ecp5_model.v rtl/$*.v build/test/$*_old.v && vvp build/test/$* > build/test/$*.txt; tail -n 3 build/test/$*.txt
	@grep -q '^OK' build/test/$*.txt

## make test-box KIND=soundgrid   the whole box with the program inside, as the SD16 is tested, with the parts of rtl/ in place of its own. BOX_TESTS="test-top test-system";
##                         SoundGrid has test-top, with TOP_SCENARIOS="ionic ...". TEST_B=build/test/<name>: another folder for each part that runs beside others.
##                         With all rates and the preamps, which the board locks (BOARD_FWDEFS): that is test-box-locked. Through the pads of the board (../bench), but for the SD8, SD16 and DL8
## make test-box-locked KIND=soundgrid   the whole box as the image has it, with every setting of the board, through its pads: audio both ways at 48 kHz; gain, 48 V and (AoIP) 96 kHz asked for,
##                         and nothing of it happens that the board locks
##                         SIMULATOR=verilator: some 15 times faster
BOX_TESTS ?= test-top $(if $(filter aoip,$(KIND)),test-system)
# A folder of its own for the box as built: make does not see that the program has other settings.
TEST_B ?= build/test/$(BOX)-$(KIND)$(if $(AS_BUILT),-locked)
SIMULATOR ?= iverilog
SIM_RTL := $(if $(filter aoip,$(KIND)),TOP_RTL,RTL)
# What test-box leaves out of BOARD_DEFINES. The bench of AoIP plays at every rate on both kinds of output board; that of SoundGrid knows the lines that are silent above 48 kHz.
OPEN_LOCKS := OUTPUTS_OFF $(if $(filter aoip,$(KIND)),DAC_SINGLE)
# The boards of the SD8, SD16 and DL8 (BOARD_MAIN) have no ball that is known to be a master clock above 48 kHz. What plays with such a rate has `top` alone there; AS_BUILT=1, from test-box-locked, goes through the board.
THROUGH_BOARD = $(if $(AS_BUILT)$(if $(BOARD_MAIN),,1),BOARD_FILE=$(abspath $(BOARD_V)) \
	  BOARD_DEFINES="$(addprefix -D,$(if $(AS_BUILT),$(BOARD_DEFINES) AS_BUILT,$(filter-out $(OPEN_LOCKS),$(BOARD_DEFINES))))" $(if $(filter 0,$(call box,DIGITAL)),AES_PINS=0))
test-box:
	$(if $(NO_AUDIO),$(error the test image has a bench of its own: make -C ../first-test test BOX=$(BOX)-b))
	$(MAKE) -C $(SRC) $(BOX_TESTS) BOX=$(BOX) SIMULATOR=$(SIMULATOR) BOARD_FWDEFS="$(BOX_LOCKS)" B=../../shared/lattice/$(TEST_B) $(THROUGH_BOARD) $(SIM_RTL)="$(REPLACED)"
# The sources of a firmware for its own bench of the whole box, with the parts of rtl/ in place of those that they replace.
REPLACED = $(shell MAKEFLAGS= $(MAKE) -s -C $(SRC) -f Makefile -f $(abspath sim/print_rtl.mk.txt) print-rtl BOX=$(BOX) OWN="$(OWN)" BOARD_WITHOUT="$(BOARD_WITHOUT)") $(abspath sim/ecp5_model.v $(addprefix rtl/,$(OWN)) $(BOARD_RTL))

test-box-locked:
	$(MAKE) test-box AS_BUILT=1 BOX_LOCKS="$(BOARD_FWDEFS)" $(if $(filter aoip,$(KIND)),BOX_TESTS=test-locked,TOP_SCENARIOS="$(LOCKED_SCENARIOS)" AES_PINS=0)

## make test-board         BOX=dl16, KIND=aoip|soundgrid: the pads of the board as it is built, with its locks and its program, from the sources of the image; ../xilinx has the bench, for both revisions
test-board:
	$(if $(NO_AUDIO),$(error the test image has a bench of its own: make -C ../first-test test BOX=$(BOX)-b))
	$(MAKE) -C ../xilinx BOX=$(BOX) KIND=$(KIND) B=../lattice/$(TEST_B) BOARD_DEFINES="$(BOARD_DEFINES)" test-board \
	  BOARD_RTL="$(filter-out %/xilinx_parts.v $(abspath $(BOARD_V)),$(RTL)) $(abspath sim/ecp5_model.v)"

clean:
	rm -rf build

help:
	@sed -n 's/^## //p' $(MAKEFILE_LIST)

# For ../lineup/Makefile: the kinds that this box has.
kinds:
	@echo $(BOARD_KINDS)

# For ../first-test/Makefile: a variable of this one as it is for BOX and KIND.
say-%:
	$(info $($*))@:

.DELETE_ON_ERROR:
.PHONY: image kinds test test-box test-box-locked test-board test-stereo_out test-check test-netlist clean help FORCE
