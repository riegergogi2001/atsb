# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Copyright (c) 2026 xiaoyu and the S32Flex+ contributors
# The images of the Behringer S32 in three versions from one set of sources. Nothing here writes to a box. `make help` lists the commands.
#   soundgrid   the SoundGrid program and gateware alone
#   aoip        the AoIP program and gateware alone
#   combined    both, and the loader that chooses at power-on: MUTE ALL held is AoIP
VERSION ?= combined
ifeq ($(filter $(VERSION),soundgrid aoip combined),)
$(error VERSION is soundgrid, aoip or combined)
endif
PYTHON ?= python3
CROSS ?= arm-none-eabi-
KEY ?= tools/s32_mcu_xorkey.bin
# 0: AoIP without port B, the way back if port B does not work on a box.
PORT_B ?= 1
OUT := build/$(VERSION)$(if $(filter 0,$(PORT_B)),-port-a)
HAS_SG := $(filter soundgrid combined,$(VERSION))
HAS_AOIP := $(filter aoip combined,$(VERSION))
BOTH := $(filter combined,$(VERSION))
# Places of the programs: mcu/s32-boot/src/layout.rs, and SLOT in aoip/fw/Makefile.
SG_BASE := $(if $(BOTH),0x08009000,0x08002000)
SG_SIZE := $(if $(BOTH),0x14000,0x3E000)
AOIP_BASE := $(if $(BOTH),0x0801D000,0x08002000)
SLOT := $(if $(BOTH),shared,alone)
AOIP_BIT := aoip/build/gateware$(if $(filter 0,$(PORT_B)),-a)/top.bit
REPO := ../../..
export CARGO_TARGET_DIR := $(abspath build/cargo)
CARGO := cargo build --locked --target thumbv7m-none-eabi --release
ELF := $(CARGO_TARGET_DIR)/thumbv7m-none-eabi/release

## make images VERSION=soundgrid|aoip|combined      gateware and raw programs in build/<version>, with SHA-256 and licences. PORT_B=0: AoIP without port B, build/<version>-port-a
images:
	rm -rf $(OUT) && mkdir -p $(OUT)
	{ echo "commit $$(git rev-parse HEAD)"; echo "changes $$(git status --porcelain | grep -q . && echo yes || echo no)"; \
	  echo "version $(VERSION)"; echo "port-b $(PORT_B)"; } > $(OUT)/BUILD
ifneq ($(HAS_SG),)
	$(PYTHON) fpga/run.py synth
	cp fpga/build/top.bit $(OUT)/soundgrid.bit
	cd mcu && S32_SLOT_BASE=$(SG_BASE) S32_SLOT_SIZE=$(SG_SIZE) $(CARGO) -p s32-fw
	$(CROSS)objcopy -O binary $(ELF)/s32-fw $(OUT)/soundgrid-program.bin
	cp LICENSE $(OUT)/LICENSE-SOUNDGRID-GPL-3.0.txt
endif
ifneq ($(HAS_AOIP),)
	$(MAKE) -C aoip synth PORT_B=$(PORT_B)
	$(MAKE) -C aoip fw SLOT=$(SLOT)
	cp $(AOIP_BIT) $(OUT)/aoip.bit
	cp aoip/build/fw$(if $(BOTH),-shared)/fw.bin $(OUT)/aoip-program.bin
	cp aoip/LICENSE.txt $(OUT)/LICENSE-AOIP.txt
	cp aoip/LICENSES/MIT-RadioFoundry.txt $(REPO)/LICENSES/Apache-2.0.txt $(REPO)/LICENSES/Inferno-FPGA-NOTICE.txt $(OUT)/
endif
ifneq ($(BOTH),)
	cd mcu && S32_SG_BIT=$(abspath $(OUT)/soundgrid.bit) S32_AOIP_BIT=$(abspath $(OUT)/aoip.bit) $(CARGO) -p s32-loader
	$(CROSS)objcopy -O binary $(ELF)/s32-loader $(OUT)/loader.bin
endif
	cp $(REPO)/THIRD_PARTY_NOTICES.md $(OUT)/
	cd $(OUT) && shasum -a 256 *.bi[nt] | tee SHA256SUMS
	cd $(OUT) && shasum -a 256 *.bi[nt] >> BUILD

## make pack VERSION=... KEY=<key>                  the programs of build/<version> packed for the bootloader, *.packed.bin. The key is not in this repository
# BUILD: the commit and the files of one `make images`. PACKED: the packed programs of one `make pack`, and the BUILD they were made from.
# Only for the tools of this folder. flasher/scripts/pack_s32.py reads BUILD and the raw files.
pack:
	cd $(OUT) && rm -f PACKED *.packed.bin && grep "  " BUILD | shasum -a 256 -c -
	$(if $(HAS_SG),$(PYTHON) tools/mcu_image.py pack $(OUT)/soundgrid-program.bin $(KEY) $(OUT)/soundgrid-program.packed.bin --base $(SG_BASE))
	$(if $(HAS_AOIP),$(PYTHON) tools/mcu_image.py pack $(OUT)/aoip-program.bin $(KEY) $(OUT)/aoip-program.packed.bin --base $(AOIP_BASE))
	$(if $(BOTH),$(PYTHON) tools/mcu_image.py pack $(OUT)/loader.bin $(KEY) $(OUT)/loader.packed.bin)
	cd $(OUT) && shasum -a 256 *.bi[nt] > SHA256SUMS && shasum -a 256 BUILD *.packed.bin | tee PACKED

## make test                                        SoundGrid and loader: gateware simulation, programs, installer. AoIP: `make -C aoip help`
test:
	$(PYTHON) fpga/run.py sim
	cd mcu && cargo test --locked -p s32-core -p s32-boot
	$(PYTHON) tools/test_multiboot_install.py

clean:
	rm -rf build fpga/build aoip/build

help:
	@sed -n 's/^## //p' $(MAKEFILE_LIST)

.PHONY: images pack test clean help
