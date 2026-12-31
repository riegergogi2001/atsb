# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# The gateware of the SD16 for the other boxes with a Xilinx XC3S1400A, whose original controller stays in. The SD8 and SD16 revision A do not come from here. ISE runs on another
# computer: `make stage` fills the folder that it needs, toolchains/xilinx-ise sends it there. Nothing here writes to a box.
#   BOX=dl16|s16|dl32|s32a a box with settings in boards/<box>.mk.txt. BOARD there: the box whose board it has, if that is another one; <board>.v, .ucf and .pads.txt are explained in on_board.py
#   KIND=aoip|soundgrid
BOX ?= dl16
KIND ?= aoip
BOARD := $(BOX)
BOARD_FILE = $(BOARD).v
# What the board allows comes before the description of the box, which looks at it.
-include boards/$(BOX).mk.txt
include ../lineup/box.mk.txt
BOARDS := $(filter $(LINEUP_BOXES),$(patsubst boards/%.mk.txt,%,$(wildcard boards/*.mk.txt)))
ifeq ($(filter $(BOX),$(BOARDS)),)
$(error no Xilinx board for $(BOX) yet, only for $(BOARDS))
endif
ifeq ($(filter $(KIND),aoip soundgrid),)
$(error KIND is aoip or soundgrid)
endif
B ?= build/$(BOX)-a-$(KIND)
AOIP := ../../behringer-sd16/aoip
FIRMWARE := ../../behringer-sd16/$(KIND)
# Another list for each kind, as in ../lattice/Makefile
OF_KIND := $(if $(filter soundgrid,$(KIND)),_SOUNDGRID)
PROGRAM = $(MAKE) -s -C $(FIRMWARE)/fw BOX=$(BOX) BOARD_FWDEFS="$(BOARD_FWDEFS)"

## make stage BOX=dl16 KIND=aoip     program and gateware in build/<box>-a-<kind>/ise, for ISE 14.7
stage:
	@mkdir -p $(B)/fw
	$(PROGRAM) B=$(abspath $(B)/fw)
	BOARD="$(BOARD)" BOARD_DEFINES="$(BOARD_DEFINES)" BOARD_FWDEFS="$(strip $(BOARD_FWDEFS))" BOARD_FILE="$(BOARD_FILE)" \
	  BOX_V="$(BOX_V)" BOX_RTL_MORE="$(BOX_RTL_MORE$(OF_KIND))" BOX_RTL_WITHOUT="$(BOX_RTL_WITHOUT$(OF_KIND))" python3 $(if $(filter aoip,$(KIND)),$(AOIP)/ise/stage.py,on_board.py $(BOX)) $(B)/fw $(B)/ise
	python3 test_on_board.py $(BOARD) $(KIND) $(B)/ise
	cd $(B)/ise && iverilog -g2005 -Wall -Wno-timescale -i -t null -s board $$(sed -n 's/.*"\(.*\)"/\1/p' top.prj)

## make test-board KIND=aoip         the pads of the board as it is built, with its program: levels from the first moment, the lines that are passed on, the locks
# The sources are those in the folder for ISE, settings and all. Only the waits of the program are shorter.
# BOARD_RTL: the sources of another FPGA in place of that folder (../lattice/Makefile), with the settings of its board.
BOARD_RTL :=
IN_STAGE = $$(sed -n 's|.*"\(.*\)"|$(B)/ise/\1|p' $(B)/ise/top.prj) $(if $(filter SPARTAN_PADS,$(BOARD_DEFINES)),sim/spartan_model.v)
OF_OTHER = $(BOX_V) $(foreach d,$(BOARD_DEFINES),"-D$(d)") -I$(AOIP)/rtl/eth boards/$(BOARD_FILE) $(BOARD_RTL)
test-board: $(if $(BOARD_RTL),,stage)
	@mkdir -p $(B)/board
	$(PROGRAM) B=$(abspath $(B)/board) FWDEFS="-DMCU_TIMEOUT_MS=6 -DSEL_STABLE_MS=1 -DNET_SECOND_MS=2"
	iverilog -g2005 -DSIM -I$(B)/ise -Isim -s $(BOARD)_tb -o $(B)/board/tb.vvp $(if $(BOARD_RTL),$(OF_OTHER),$(IN_STAGE)) sim/$(BOARD)_tb.v
	cd $(B)/board && vvp -n tb.vvp | tee tb.log && grep -q '^OK' tb.log

## make test-box KIND=aoip TESTS="test-top"     the tests of the whole box of the firmware, through the pads of this board (../bench). BOX_B=<folder>: one of its own for each part
##                                   that runs beside others. SIMULATOR=verilator: much faster. ARGS='TOP_SCENARIOS="ionic"': more for the Makefile of the firmware
TESTS ?= $(if $(filter aoip,$(KIND)),test-top test-system,test-top)
BOX_B ?= $(B)/box
SIM_RTL := $(if $(filter aoip,$(KIND)),TOP_RTL,RTL)
# From the folder of the firmware, as its Makefile wants it. The arguments: its tests; the settings of the program; those of the gateware.
WHOLE_BOX = $(MAKE) -C $(FIRMWARE) $(1) BOX=$(BOX) BOARD_FWDEFS="$(strip $(2))" B=../../shared/xilinx/$(BOX_B) BOARD_FILE=$(abspath boards/$(BOARD_FILE)) \
	  BOARD_DEFINES="$(addprefix -D,$(3))" $(if $(filter 0,$(call box,DIGITAL)),AES_PINS=0) \
	  $(SIM_RTL)="$$($(MAKE) -s -C $(FIRMWARE) -f Makefile -f $(abspath ../lattice/sim/print_rtl.mk.txt) print-rtl BOX=$(BOX) BOARD_FWDEFS="$(strip $(2))" OWN=) $(abspath sim/spartan_model.v)" $(ARGS)
OPEN_LOCKS := OUTPUTS_OFF $(if $(filter aoip,$(KIND)),DAC_SINGLE)         # as in ../lattice/Makefile
# The locks are open (messages, outputs, rates): these tests play with gain, 48 V and sound.
test-box:
	$(call WHOLE_BOX,$(TESTS),$(BOX_FEW_BLOCK_RAMS),$(filter-out $(OPEN_LOCKS),$(BOARD_DEFINES)))

## make test-box-locked KIND=aoip    the whole box as the image has it, with every setting of the board: audio both ways at 48 kHz, gain and 48 V asked for, which arrive only where nothing locks them
# In a folder of its own: make does not see that the program has other settings.
test-box-locked: BOX_B := $(BOX_B)-locked
test-box-locked:
	$(call WHOLE_BOX,$(if $(filter aoip,$(KIND)),test-locked,test-top),$(BOARD_FWDEFS),$(BOARD_DEFINES) AS_BUILT) $(if $(filter soundgrid,$(KIND)),TOP_SCENARIOS="$(LOCKED_SCENARIOS)")

clean:
	rm -rf build

help:
	@sed -n 's/^## //p' $(MAKEFILE_LIST)

.PHONY: stage test-board test-box test-box-locked clean help
