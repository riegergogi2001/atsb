# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# SD16 as a unit of a PTPv1 audio network: tests, simulations and the processor program. `make help` lists the commands.
# Each part brings its own tests/<part>.mk.txt or sim/<part>.mk.txt, which adds its targets to TESTS. Lines that begin with ## are the help.
# Several people build at the same time: B=build/<name> gives each one an own folder.
# BOX=sd8: everything for an SD8 instead (fw/box.h, tests/box.py), in a folder of its own. BOX=s32: the tests on the computer with the numbers of an S32; its program and gateware are built
# in boxes/behringer-s32/s32flex-plus/aoip, which calls the tests here.
BOX ?= sd16
ifeq ($(filter $(BOX),sd16 sd8 s32),)
$(error BOX is sd16, sd8 or s32)
endif
export BOX
B ?= build$(if $(filter sd8 s32,$(BOX)),/$(BOX))
PYTHON ?= python3
SD16 := base/sd16
S32 := ../../behringer-s32/s32flex-plus/aoip
# Host programs: always with the sanitizers. FWINC finds our headers first, then those of the sd16 target; for an S32 its own before both.
BOX_FLAGS := $(if $(filter sd8,$(BOX)),-DBOX_SD8)$(if $(filter s32,$(BOX)),-DBOX_S32 -I$(S32)/fw -Wno-type-limits)
SHADOW := $(if $(filter s32,$(BOX)),$(S32)/fw,fw)/shadow.h
FWINC := -Ifw -I$(SD16)/fw -Itests
HOSTCC = cc -std=c11 -D_DEFAULT_SOURCE -g -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all $(BOX_FLAGS) $(FWINC) -include $(SHADOW)
# What the gateware is told of the box, as ise/stage.py does for the unit. The C programs: BOX_FLAGS.
BOX_RTL := $(if $(filter sd8,$(BOX)),-DCHAIN=72 -DAES_PINS_OFF -DINPUTS=8)$(if $(filter s32,$(BOX)),-DBOX_S32)
TESTS :=

## BOX=sd8              behind any of these: for an SD8 instead of an SD16
## BOX=s32              behind a test on the computer: with the numbers of an S32
## make test            every test below
## make fw              the processor program, with its size
## make size FILES=...  bytes of single files of fw/ for the processor
all: test

include $(sort $(wildcard tests/*.mk.txt sim/*.mk.txt))

test: $(TESTS)

help:
	@sed -n 's/^## //p' $(MAKEFILE_LIST)

fw:
	$(MAKE) -C fw B=../$(B)/fw

size:
	$(MAKE) -s -C fw B=../$(B)/fw size $(if $(FILES),FILES="$(FILES)")

clean:
	rm -rf $(B)

.PHONY: all test help fw size clean $(TESTS)
