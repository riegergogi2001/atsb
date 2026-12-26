# Copyright (c) 2026 S32 AoIP port contributors
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Program of the GD32F303 (Cortex-M3) of the S32. The network program is that of the SD16, compiled where it lies (AOIP, SD16); this folder has the main loop and what touches the board.
# Nothing here writes to a box.
CROSS ?= arm-none-eabi-
PYTHON ?= python3
B ?= ../build/fw$(if $(filter shared,$(SLOT)),-shared)
AOIP := ../../../../behringer-sd16/aoip/fw
SD16 := ../../../../behringer-sd16/aoip/base/sd16/fw
PAGE := ../../../../behringer-sd16/aoip/base/web
# Every file of it but the main loop and the LEDs, which are ours, and of the sd16 target what its Makefile names, without the page beside the program.
SHARED := $(filter-out $(AOIP)/main.c $(AOIP)/led.c,$(wildcard $(AOIP)/*.c)) \
          $(addprefix $(SD16)/,util.c crc32.c mode.c rxphase.c outputs.c settle.c peaks.c sg_gain.c sg_mute.c \
                               net.c net_arp.c net_dhcp.c net_linklocal.c net_tcp.c web.c web_api.c web_number.c)
SRC := s32_startup.S $(wildcard *.c) $(SHARED)
# -Wno-type-limits: web.c compares with PAGE_BESIDE, which is 0 here.
CFLAGS := -mcpu=cortex-m3 -mthumb -Os -ffreestanding -fno-builtin -ffunction-sections -fdata-sections -std=c11 -Wall -Wextra -Werror -Wno-type-limits -g \
          -DBOX_S32 -DFW_STAMPED -I. -I$(AOIP) -I$(SD16) -I$(B) -include shadow.h
LIBGCC = $(shell $(CROSS)gcc -mcpu=cortex-m3 -mthumb -print-libgcc-file-name)
PLACE = -Wl,--defsym=SLOT_BASE=$(SLOT_BASE),--defsym=SLOT_BYTES=$(ROM_BYTES)
LDFLAGS = -nostdlib -static $(PLACE) -Wl,-T,s32.ld -Wl,--gc-sections -Wl,-Map,$(B)/fw.map
# Where the program lies: `alone` has all blocks from 4 to 0x7F; `shared` is the slot behind the SoundGrid program, blocks 58 to 126 (AOIP_MCU_BASE and _SIZE in
# ../../mcu/s32-boot/src/layout.rs).
SLOT ?= alone
SLOT_BASE := $(if $(filter shared,$(SLOT)),0x0801D000,0x08002000)
ROM_BYTES := $(if $(filter shared,$(SLOT)),141312,253952)
RAM_BYTES := 49152
STACK_BYTES := 4096
# Packing needs a key that is not in this repository.
MCU_PACK ?= ../../tools/mcu_image.py
MCU_KEY  ?= key.bin

fw: $(B)/fw.bin
	@$(CROSS)size $(B)/fw.elf | awk 'NR == 2 { flash = $$1 + $$2; ram = $$2 + $$3; \
	  printf "flash %d of %d bytes, %d free; RAM %d, %d free above the %d of the stack\n", flash, $(ROM_BYTES), $(ROM_BYTES) - flash, ram, $(RAM_BYTES) - $(STACK_BYTES) - ram, $(STACK_BYTES) }'
	@echo "raw image: $(B)/fw.bin; packed: make fw-pack MCU_KEY=<key>"

fw-pack: $(B)/fw_mcubin.bin

$(B)/web_page.h: $(PAGE)/pack_page.py ../../../../behringer-sd16/web/deflate.py $(AOIP)/web/aoip.txt $(PAGE)/page.txt $(PAGE)/style.txt $(PAGE)/script.txt web.txt Makefile
	@mkdir -p $(B)
	$(PYTHON) $< --box S32 --also web.txt $(AOIP)/web/aoip.txt $@ $(B)/web_page.bin 0

# Which sources this is, for version.h. Looked at every time, written only when it changes.
$(B)/build.h: FORCE
	@sh $(AOIP)/stamp.sh $@ boxes/behringer-s32/s32flex-plus/aoip
FORCE:

$(B)/fw.elf: $(SRC) $(wildcard *.h $(AOIP)/*.h $(SD16)/*.h) s32.ld Makefile $(B)/web_page.h $(B)/build.h
	$(CROSS)gcc $(CFLAGS) $(LDFLAGS) -o $@ $(SRC) $(LIBGCC)

$(B)/fw.bin: $(B)/fw.elf
	$(CROSS)objcopy -O binary $< $@

$(B)/fw_mcubin.bin: $(B)/fw.bin $(MCU_PACK) $(MCU_KEY)
	$(PYTHON) $(MCU_PACK) pack $(B)/fw.bin $(MCU_KEY) $@ --tag "S32 " --base $(SLOT_BASE) --plain $(B)/fw_plain.bin

# ---- tests on the computer, with the sanitizers
HB ?= ../build/fw-host
HOSTCC := cc -std=c11 -D_DEFAULT_SOURCE -g -O1 -Wall -Wextra -Werror -Wno-type-limits -fsanitize=address,undefined -fno-sanitize-recover=all \
          -DBOX_S32 -I. -I$(AOIP) -I$(SD16) -I$(HB) -include shadow.h
$(HB)/test_%: tests/test_%.c s32_%.c $(wildcard *.h)
	@mkdir -p $(HB)
	$(HOSTCC) -o $@ $< s32_$*.c

ifneq ($(HB),$(B))
$(HB)/web_page.h: $(B)/web_page.h
	@mkdir -p $(HB)
	cp $< $@
endif
# The whole program but the three files that touch the processor. Its main() gets another name, as the test has one.
WHOLE := s32_clocks.c s32_console.c s32_conv.c s32_front.c s32_led.c $(SHARED)
$(HB)/test_start: tests/test_start.c s32_main.c $(WHOLE) $(wildcard *.h $(AOIP)/*.h $(SD16)/*.h) $(HB)/web_page.h
	@mkdir -p $(HB)
	$(HOSTCC) -Dmain=s32_main -c -o $(HB)/s32_main.o s32_main.c
	$(HOSTCC) -o $@ $< $(HB)/s32_main.o $(WHOLE)

# The program as a library for the tests that play a network around it (tests/unit.c), beside its image.
unit: $(B)/fw.bin $(HB)/web_page.h
	cc -std=c11 -D_DEFAULT_SOURCE -O2 -Wall -Wextra -Wno-type-limits -DFW_STAMPED -DBOX_S32 -I. -I$(AOIP) -I$(SD16) -I$(B) -include shadow.h -shared -fPIC -Dmain=s32_main \
	  -o $(B)/unit.lib tests/unit.c s32_main.c $(WHOLE)

OWN_TESTS := hal front led mac preamp conv start
test: $(addprefix $(HB)/test_,$(OWN_TESTS))
	@set -e; for t in $^; do $$t; done

# A crash on an emulated Cortex-M3, which has less RAM and begins at the start of the flash.
FAULT_SRC := s32_startup.S s32_vectors.c s32_fault.c s32_board.c s32_preamp.c s32_conv.c s32_mac.c $(SD16)/util.c
test-fault: $(FAULT_SRC) tests/crash.c tests/test_fault.py s32.ld
	@mkdir -p $(HB)
	sed -e 's/LENGTH = 48K/LENGTH = 8K/' s32.ld > $(HB)/crash.ld
	$(CROSS)gcc $(CFLAGS) -nostdlib -static -Wl,--defsym=SLOT_BASE=0x08000000,--defsym=SLOT_BYTES=65536 -Wl,-T,$(HB)/crash.ld -Wl,--gc-sections -o $(HB)/crash.elf $(FAULT_SRC) tests/crash.c $(LIBGCC)
	$(PYTHON) tests/test_fault.py $(HB)/crash.elf

.DELETE_ON_ERROR:
.PHONY: fw fw-pack test test-fault unit FORCE
