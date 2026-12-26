# ATSB. `make help` lists the commands. A firmware is always named with BOX and FIRMWARE.
PYTHON ?= python3
BOX ?=
FIRMWARE ?=
IMAGES ?=
# ATSB-VSC.pkg with its .json beside it, for a Mac build with the Install button of ATSB VSC.
MAC_PACKAGE ?=

help:
	@echo "make test                                             make check, test-build and test-flasher; no hardware, no Xilinx tool"
	@echo "make test-flasher                                     the program with simulated boxes; the first run downloads its packages"
	@echo "make test-build                                       SD16 program and build scripts; needs a RISC-V GCC 16 (CROSS=<prefix>)"
	@echo "make test-mac-aoip                                    the AoIP program for the Mac, on loopback; needs Rust and a Mac"
	@echo "make check                                            publication rules, documentation links, authors named"
	@echo "make firmware-test BOX=behringer-sd16 FIRMWARE=soundgrid   all tests of one firmware, an hour or more"
	@echo "make firmware-program BOX=... FIRMWARE=...            embedded processor program only, no Xilinx tool"
	@echo "make firmware BOX=... FIRMWARE=...                    FPGA image through the ISE computer (toolchains/xilinx-ise)"
	@echo "make flasher IMAGES=<folder>                          ATSB Flasher for this computer with the firmware images of the folder;"
	@echo "                                                      without IMAGES, a program that contains none (Windows: flasher/README.md)"
	@echo "make clean                                            remove build outputs"

# The SD8 has no sources of its own for SoundGrid: its Makefile hands on to those of the SD16.
# -- firmware -------------------------------------------------------------------------------------
SOURCES = $(or $(wildcard boxes/$(BOX)/$(FIRMWARE)/Makefile),$(error set BOX and FIRMWARE to one of: $(patsubst boxes/%/Makefile,%,$(wildcard boxes/*/*/Makefile))))

firmware:
	@: $(SOURCES)
	BOX=$(BOX) FIRMWARE=$(FIRMWARE) sh toolchains/xilinx-ise/build_remote.sh

# The Makefile of a firmware knows its box by the short name, sd16 or sd8: without this it would get the long one of here.
SHORT = BOX=$(BOX:behringer-%=%)
firmware-program:
	$(MAKE) -C $(dir $(SOURCES)) fw $(SHORT)

firmware-test:
	$(MAKE) -C $(dir $(SOURCES)) test $(SHORT)

# -- tests ----------------------------------------------------------------------------------------
test: check test-build test-flasher

check:
	$(PYTHON) scripts/test_check_publication.py
	$(PYTHON) scripts/check_publication.py
	$(PYTHON) scripts/check_links.py
	$(PYTHON) scripts/check_notices.py

# What the remote build sends, with a false ISE computer.
test-build:
	sh toolchains/xilinx-ise/test_build_remote.sh

# Uses FLASHER_PYTHON, or creates flasher/.venv with the pinned packages.
FLASHER_PYTHON ?= $(CURDIR)/flasher/.venv/bin/python
$(CURDIR)/flasher/.venv/bin/python:
	$(PYTHON) -m venv flasher/.venv
	$@ -m pip install --disable-pip-version-check -q -r flasher/scripts/requirements-build.txt

test-flasher: $(FLASHER_PYTHON)
	cd flasher && QT_QPA_PLATFORM=$${QT_QPA_PLATFORM:-offscreen} PYTHONPATH=src $(FLASHER_PYTHON) -m pytest -q --numprocesses auto

# The firmware's own answers, built from its sources, are what ours are compared with.
AOIP = boxes/behringer-sd16/aoip
MAC_AOIP_FW = $(CURDIR)/mac-aoip/target/fw
test-mac-aoip:
	cd mac-aoip && cargo test --lib && cargo build --example answers --bin atsb-aoip
	$(MAKE) -C $(AOIP) B=$(MAC_AOIP_FW) $(MAC_AOIP_FW)/txctl/control_server
	$(PYTHON) mac-aoip/tests/against_firmware.py $(MAC_AOIP_FW)/txctl/control_server mac-aoip/target/debug/examples/answers
	$(PYTHON) mac-aoip/tests/whole_program.py mac-aoip/target/debug/atsb-aoip
	$(PYTHON) mac-aoip/tests/service.py mac-aoip/target/debug/atsb-aoip

# -- program --------------------------------------------------------------------------------------
staging: $(FLASHER_PYTHON)
	$(FLASHER_PYTHON) flasher/scripts/prepare_resources.py $(if $(IMAGES),--images "$(IMAGES)",--without-images)$(if $(MAC_PACKAGE), --mac-package "$(MAC_PACKAGE)")

flasher: staging
	cd flasher && PYTHON=$(PYTHON) ./scripts/build_macos.sh

clean:
	rm -rf build flasher/build flasher/dist
	for f in boxes/*/*/Makefile; do $(MAKE) -C $$(dirname $$f) clean || exit 1; done

.PHONY: help firmware firmware-program firmware-test test check test-build test-flasher staging flasher clean
